"""O que só o Postgres prova de `PostgresProductRepository`: corrida e schema.

As leis do port estão em `tests/contract/features/catalog/`. Aqui: duas edições simultâneas da
mesma versão, dois cadastros simultâneos do mesmo código, e o banco igual a `tables.py`.
"""

import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor

import pytest
from sqlalchemy import Engine, inspect, text

from restaurant_hub.features.catalog.adapters.out.postgres.product_repository import (
    PostgresProductRepository,
)
from restaurant_hub.features.catalog.adapters.out.postgres.tables import products
from restaurant_hub.features.catalog.application.errors import (
    PosCodeAlreadyUsedError,
    ProductVersionConflictError,
)
from restaurant_hub.features.catalog.domain.entities.product import Product
from restaurant_hub.features.catalog.domain.value_objects.identifiers import ProductId, TenantId
from restaurant_hub.features.catalog.domain.value_objects.pos_code import PosCode

pytestmark = pytest.mark.integration

_T1 = TenantId("t1")
_ESPERA_MAXIMA = 10.0


def _espera_o_bloqueio(engine: Engine) -> None:
    """Volta quando alguma transação deste banco está esperando lock."""
    limite = time.monotonic() + _ESPERA_MAXIMA
    consulta = text(
        "SELECT count(*) FROM pg_stat_activity "
        "WHERE datname = current_database() AND wait_event_type = 'Lock'"
    )
    while time.monotonic() < limite:
        with engine.connect() as conexao:
            if conexao.execute(consulta).scalar_one():
                return
        time.sleep(0.02)
    pytest.fail("a segunda transação não chegou a esperar a primeira")


def _com_transacao_aberta(engine: Engine, sql: str, acao: Callable[[], None]) -> Exception | None:
    """Roda `sql` sem comitar, dispara `acao` até ela bloquear, comita e devolve o erro dela."""
    with ThreadPoolExecutor(max_workers=1) as executor:
        with engine.begin() as primeira:
            primeira.execute(text(sql))
            segunda = executor.submit(acao)
            _espera_o_bloqueio(engine)
        erro = segunda.exception(timeout=_ESPERA_MAXIMA)
    assert erro is None or isinstance(erro, Exception)
    return erro


def test_de_duas_edicoes_da_mesma_versao_so_a_primeira_vale(banco_limpo: Engine) -> None:
    repositorio = PostgresProductRepository(banco_limpo)
    lido = Product(ProductId("p1"), _T1, "Moqueca")
    repositorio.add(lido)
    segunda = lido.edit(name="Da segunda", group=None, pos_code=None, active=True)

    erro = _com_transacao_aberta(
        banco_limpo,
        "UPDATE products SET name = 'Da primeira', version = 2 WHERE id = 'p1'",
        lambda: repositorio.update(segunda),
    )

    assert isinstance(erro, ProductVersionConflictError)
    assert (erro.expected_version, erro.current_version) == (1, 2)
    gravado = repositorio.find_by_id(_T1, lido.id)
    assert gravado is not None
    assert (gravado.name, gravado.version) == ("Da primeira", 2)


def test_de_dois_cadastros_do_mesmo_codigo_so_o_primeiro_vale(banco_limpo: Engine) -> None:
    repositorio = PostgresProductRepository(banco_limpo)

    erro = _com_transacao_aberta(
        banco_limpo,
        "INSERT INTO products (id, tenant_id, name, pos_code, active, version) "
        "VALUES ('p1', 't1', 'Primeiro', '001', true, 1)",
        lambda: repositorio.add(Product(ProductId("p2"), _T1, "Segundo", None, PosCode("001"))),
    )

    assert isinstance(erro, PosCodeAlreadyUsedError)
    achados = repositorio.list_by_pos_codes(_T1, frozenset({PosCode("001")}))
    assert [p.id for p in achados] == ["p1"]


def test_a_migration_cria_o_que_tables_descreve(engine: Engine) -> None:
    banco = inspect(engine)
    assert {(c["name"], c["nullable"], str(c["type"])) for c in banco.get_columns("products")} == {
        (c.name, c.nullable, c.type.compile(engine.dialect)) for c in products.columns
    }
    assert all(c["default"] is None for c in banco.get_columns("products"))
    nomes = {
        banco.get_pk_constraint("products")["name"],
        *(u["name"] for u in banco.get_unique_constraints("products")),
        *(c["name"] for c in banco.get_check_constraints("products")),
    }
    assert nomes == {str(c.name) for c in products.constraints}
    assert banco.get_foreign_keys("products") == []
