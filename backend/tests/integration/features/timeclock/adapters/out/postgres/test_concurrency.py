"""Gravações simultâneas no Postgres real: a mesma fonte e o mesmo vínculo (L-RR3 e L-LR1)."""

from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest
from sqlalchemy import Engine, select, text

from restaurant_hub.features.timeclock.adapters.out.postgres.clock_person_link_repository import (
    PostgresClockPersonLinkRepository,
)
from restaurant_hub.features.timeclock.adapters.out.postgres.tables import clock_sources
from restaurant_hub.features.timeclock.adapters.out.postgres.time_record_repository import (
    PostgresTimeRecordRepository,
)
from restaurant_hub.features.timeclock.application.errors import ClockPersonAlreadyLinkedError
from restaurant_hub.features.timeclock.domain.entities.clock_person_link import ClockPersonLink
from restaurant_hub.features.timeclock.domain.value_objects.identifiers import (
    EmployeeId,
    PersonRef,
)
from tests.contract.features.timeclock.repositories.support import T1, U1, after, batch, source

pytestmark = pytest.mark.integration

_WRITERS = 6


def _together[T](action: Callable[[int], T]) -> list[T]:
    barrier = Barrier(_WRITERS)

    def run(number: int) -> T:
        barrier.wait(timeout=30)
        return action(number)

    with ThreadPoolExecutor(_WRITERS) as pool:
        return list(pool.map(run, range(_WRITERS)))


def test_importacoes_simultaneas_da_mesma_fonte_somam_sem_duplicar(banco_limpo: Engine) -> None:
    """Todas trazem 1..10 e cada uma, um número só dela: nada se perde e nada falha."""
    records = PostgresTimeRecordRepository(banco_limpo)
    common = [(number, number, "ref-a") for number in range(1, 11)]

    outcomes = _together(
        lambda n: records.import_records(
            batch(source(last=11 + n), *common, (11 + n, 60 + n, "ref-b"))
        )
    )

    assert sum(outcome.imported for outcome in outcomes) == len(common) + _WRITERS
    assert {outcome.conflicts for outcome in outcomes} == {0}
    assert len(records.list_punches(T1, U1, after(0), after(100))) == len(common) + _WRITERS
    assert records.list_sources(T1, U1) == (source(last=10 + _WRITERS),)


def test_a_importacao_espera_a_linha_travada_da_fonte(banco_limpo: Engine) -> None:
    """Sem o lock, a segunda leria "nada guardado" e bateria na PK em vez de contar zero."""
    records = PostgresTimeRecordRepository(banco_limpo)
    records.import_records(batch(source(last=1), (1, 0, "ref-a")))

    with ThreadPoolExecutor(1) as pool:
        with banco_limpo.begin() as holder:
            holder.execute(select(clock_sources).with_for_update())
            pending = pool.submit(
                records.import_records, batch(source(last=2), (1, 0, "ref-a"), (2, 1, "ref-a"))
            )
            waiting = text(
                "SELECT count(*) FROM pg_stat_activity WHERE wait_event_type = 'Lock' "
                "AND datname = current_database()"
            )
            with banco_limpo.connect() as watcher:
                for _ in range(200):
                    if watcher.execute(waiting).scalar_one():
                        break
                    watcher.execute(text("SELECT pg_sleep(0.05)"))
                else:
                    pytest.fail("a importação não esperou o lock da fonte")
            assert not pending.done()
        outcome = pending.result(timeout=30)

    assert (outcome.imported, outcome.conflicts) == (1, 0)


def test_vinculos_simultaneos_da_mesma_pessoa_so_um_vence(banco_limpo: Engine) -> None:
    links = PostgresClockPersonLinkRepository(banco_limpo)

    def link(number: int) -> bool:
        try:
            links.add(ClockPersonLink(T1, U1, PersonRef("ref-a"), EmployeeId(f"e{number}")))
        except ClockPersonAlreadyLinkedError:
            return False
        return True

    assert sorted(_together(link)) == [False] * (_WRITERS - 1) + [True]
    assert len(links.list_links(T1, U1)) == 1


def test_o_mesmo_par_gravado_ao_mesmo_tempo_nao_falha(banco_limpo: Engine) -> None:
    links = PostgresClockPersonLinkRepository(banco_limpo)
    pair = ClockPersonLink(T1, U1, PersonRef("ref-a"), EmployeeId("ana"))

    _together(lambda _: links.add(pair))

    assert links.list_links(T1, U1) == (pair,)
