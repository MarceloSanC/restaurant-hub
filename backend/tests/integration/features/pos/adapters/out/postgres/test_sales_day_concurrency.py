"""Envios simultâneos do mesmo dia não somam nem se misturam (L-SD4), com threads no Postgres.

Uma transação à parte segura o lock da unidade até os dois envios chegarem a ele, e só então os
solta. Sem o lock, os dois achariam o dia vazio e o segundo cairia na PK em vez de substituir.
"""

import threading
import time
from collections.abc import Callable
from concurrent.futures import Future, ThreadPoolExecutor
from datetime import timedelta

import pytest
from sqlalchemy import Engine, Select, text

from restaurant_hub.features.pos.adapters.out.postgres.sales_day_repository import (
    PostgresSalesDayRepository,
    unit_lock_statement,
)
from restaurant_hub.features.pos.domain.entities.sales_day import SalesDay
from restaurant_hub.features.pos.domain.value_objects.identifiers import TenantId, UnitId
from tests.contract.features.pos.support import D1, D2, D3, NOW, T1, T2, U1, U2, sales_day, sold

pytestmark = pytest.mark.integration

_DEADLINE = 20


def _waiting(engine: Engine) -> int:
    with engine.connect() as connection:
        found = connection.scalar(
            text(
                "SELECT count(*) FROM pg_locks l JOIN pg_database d ON d.oid = l.database "
                "WHERE l.locktype = 'advisory' AND NOT l.granted AND d.datname = current_database()"
            )
        )
    return int(found or 0)


def _released_together[T](engine: Engine, *tasks: Callable[[], T]) -> list[T]:
    """Roda as tarefas com o lock de (T1, U1) preso e o solta quando todas o esperam."""
    with ThreadPoolExecutor(len(tasks)) as pool:
        with engine.begin() as holder:
            holder.execute(unit_lock_statement(T1, U1))
            futures: list[Future[T]] = [pool.submit(task) for task in tasks]
            limit = time.monotonic() + _DEADLINE
            while _waiting(engine) < len(tasks):
                assert time.monotonic() < limit, "as gravações não esperaram pelo lock da unidade"
                assert not any(future.done() for future in futures), "gravou sem esperar"
                time.sleep(0.02)
        return [future.result(timeout=_DEADLINE) for future in futures]


def test_dois_envios_do_mesmo_dia_deixam_um_so(banco_limpo: Engine) -> None:
    sales = PostgresSalesDayRepository(banco_limpo)
    ana = [
        sales_day(D1, sold("1", "1", "10"), sold("2", "1", "20")),
        sales_day(D2, sold("1", "1", "1")),
    ]
    later = NOW + timedelta(seconds=1)
    bia = [
        sales_day(D2, sold("9", "9", "9"), at=later, by="bia"),
        sales_day(D1, sold("1", "5", "50"), sold("3", "1", "30"), at=later, by="bia"),
    ]

    replaced = _released_together(
        banco_limpo,
        lambda: sales.replace_days(T1, U1, ana),
        lambda: sales.replace_days(T1, U1, bia),
    )

    # Quem entrou depois substituiu os dois dias; o resultado inteiro é o dele.
    assert sorted(replaced, key=len) == [frozenset(), frozenset({D1, D2})]
    winner = ana if replaced[0] else bia
    stored: list[SalesDay | None] = [sales.find_day(T1, U1, day.day) for day in winner]
    assert stored == winner


def test_o_lock_e_da_unidade_e_nao_faz_as_outras_esperarem(banco_limpo: Engine) -> None:
    sales = PostgresSalesDayRepository(banco_limpo)

    with banco_limpo.begin() as holder:
        holder.execute(unit_lock_statement(T1, U1))
        with ThreadPoolExecutor(1) as pool:
            for tenant, unit in ((T1, U2), (T2, U1)):
                written = pool.submit(sales.replace_days, tenant, unit, [sales_day(D1, sold("1"))])
                assert written.result(timeout=_DEADLINE) == frozenset()


def test_a_chave_do_lock_nao_colide_por_concatenacao() -> None:
    def key(tenant: str, unit: str) -> str:
        statement = unit_lock_statement(TenantId(tenant), UnitId(unit))
        assert isinstance(statement, Select)
        return str(statement.compile().params)

    assert key("a", "bc") != key("ab", "c")


def test_quem_le_durante_a_substituicao_ve_o_dia_inteiro(banco_limpo: Engine) -> None:
    """L-SD6: as duas versões têm totais e instantes diferentes, e nunca aparecem misturadas."""
    sales = PostgresSalesDayRepository(banco_limpo)
    versions = [
        sales_day(D3, *(sold(f"{n:03}", "1", price) for n in range(50)), at=at)
        for price, at in (("1", NOW), ("2", NOW + timedelta(seconds=1)))
    ]
    sales.replace_days(T1, U1, versions[:1])
    done = threading.Event()

    def write() -> None:
        try:
            for turn in range(20):
                sales.replace_days(T1, U1, [versions[(turn + 1) % 2]])
        finally:
            done.set()

    with ThreadPoolExecutor(1) as pool:
        writer = pool.submit(write)
        reads = 0
        while not done.is_set() or reads == 0:
            assert sales.find_day(T1, U1, D3) in versions
            [total] = sales.list_totals(T1, U1, D3, D3)
            assert (total.imported_at, total.amount) in [
                (v.imported_at, v.amount) for v in versions
            ]
            reads += 1
        writer.result(timeout=_DEADLINE)
