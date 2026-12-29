"""O que só o Postgres prova dos repositórios de catalog: corrida e schema.

As leis do port estão em `tests/contract/features/catalog/`. Aqui: duas edições simultâneas da
mesma versão (do cadastro e do cardápio), dois cadastros simultâneos do mesmo código, e o banco
igual a `tables.py`.
"""

import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal

import pytest
from sqlalchemy import Engine, inspect, text

from restaurant_hub.features.catalog.adapters.out.postgres.menu_repository import (
    PostgresMenuRepository,
)
from restaurant_hub.features.catalog.adapters.out.postgres.product_repository import (
    PostgresProductRepository,
)
from restaurant_hub.features.catalog.adapters.out.postgres.tables import metadata
from restaurant_hub.features.catalog.application.errors import (
    MenuItemVersionConflictError,
    PosCodeAlreadyUsedError,
    ProductVersionConflictError,
)
from restaurant_hub.features.catalog.domain.entities.menu_item import MenuItem
from restaurant_hub.features.catalog.domain.entities.product import Product
from restaurant_hub.features.catalog.domain.value_objects.identifiers import (
    ProductId,
    TenantId,
    UnitId,
)
from restaurant_hub.features.catalog.domain.value_objects.pos_code import PosCode
from restaurant_hub.features.catalog.domain.value_objects.price import Price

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


def _com_transacao_aberta(engine: Engine, sql: str, acao: Callable[[], object]) -> Exception | None:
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


def _importa(repositorio: PostgresProductRepository, prefixo: str) -> frozenset[ProductId]:
    novos = [
        Product(ProductId(f"{prefixo}{n}"), _T1, f"Produto {n}", None, PosCode(str(n)))
        for n in range(200)
    ]
    # Cada importação percorre os códigos num sentido.
    return repositorio.import_products(_T1, novos if prefixo == "a" else novos[::-1], [])


def test_duas_importacoes_ao_mesmo_tempo_nao_duplicam_nem_se_travam(banco_limpo: Engine) -> None:
    repositorio = PostgresProductRepository(banco_limpo)
    with ThreadPoolExecutor(2) as pool:
        primeira, segunda = pool.map(lambda p: _importa(repositorio, p), ("a", "b"))
    assert sorted(map(len, (primeira, segunda))) == [0, 200]


def test_uma_importacao_espera_a_outra_do_mesmo_restaurante(banco_limpo: Engine) -> None:
    """Duas listas em ordens diferentes, gravadas ao mesmo tempo, se travariam em impasse."""
    repositorio = PostgresProductRepository(banco_limpo)
    erro = _com_transacao_aberta(
        banco_limpo,
        "SELECT pg_advisory_xact_lock("
        "hashtextextended('catalog.pos_import' || chr(31) || 't1', 0))",
        lambda: _importa(repositorio, "a"),
    )
    assert erro is None


def test_o_codigo_cadastrado_no_meio_da_importacao_fica_com_quem_chegou_antes(
    banco_limpo: Engine,
) -> None:
    repositorio = PostgresProductRepository(banco_limpo)
    antigo = Product(ProductId("p1"), _T1, "Moqueca")
    repositorio.add(antigo)
    ligado = antigo.edit(name="Moqueca", group=None, pos_code=PosCode("001"), active=True)
    novos = [
        Product(ProductId(f"n{codigo}"), _T1, "Novo", None, PosCode(codigo))
        for codigo in ("002", "003")
    ]
    escritos: list[frozenset[ProductId]] = []

    erro = _com_transacao_aberta(
        banco_limpo,
        "INSERT INTO products (id, tenant_id, name, pos_code, active, version) "
        "VALUES ('x1', 't1', 'Outro', '001', true, 1), ('x2', 't1', 'Outro', '002', true, 1)",
        lambda: escritos.append(repositorio.import_products(_T1, novos, [ligado])),
    )

    assert erro is None
    assert escritos == [{"n003"}]


def test_a_edicao_que_entrou_antes_vence_a_importacao(banco_limpo: Engine) -> None:
    repositorio = PostgresProductRepository(banco_limpo)
    antigo = Product(ProductId("p1"), _T1, "Moqueca")
    repositorio.add(antigo)
    ligado = antigo.edit(name="Moqueca", group=None, pos_code=PosCode("001"), active=True)
    escritos: list[frozenset[ProductId]] = []

    erro = _com_transacao_aberta(
        banco_limpo,
        "UPDATE products SET name = 'Editado', version = 2 WHERE id = 'p1'",
        lambda: escritos.append(repositorio.import_products(_T1, [], [ligado])),
    )

    assert (erro, escritos) == (None, [frozenset()])
    gravado = repositorio.find_by_id(_T1, antigo.id)
    assert gravado is not None
    assert (gravado.name, gravado.pos_code, gravado.version) == ("Editado", None, 2)


def test_de_duas_edicoes_do_mesmo_item_de_cardapio_so_a_primeira_vale(banco_limpo: Engine) -> None:
    PostgresProductRepository(banco_limpo).add(Product(ProductId("p1"), _T1, "Moqueca"))
    cardapio = PostgresMenuRepository(banco_limpo)
    lido = MenuItem(ProductId("p1"), _T1, Price(Decimal(10)), version=1)
    cardapio.save(lido)
    segunda = lido.edit(price=Price(Decimal(20)), description=None, position=0, on_menu=True)

    erro = _com_transacao_aberta(
        banco_limpo,
        "UPDATE menu_items SET price = 15, version = 2 WHERE product_id = 'p1'",
        lambda: cardapio.save(segunda),
    )

    assert isinstance(erro, MenuItemVersionConflictError)
    assert (erro.expected_version, erro.current_version) == (1, 2)
    gravado = cardapio.find_item(_T1, ProductId("p1"))
    assert gravado is not None
    assert gravado.price == Price(Decimal(15))


def test_de_duas_primeiras_gravacoes_do_cardapio_so_uma_vale(banco_limpo: Engine) -> None:
    PostgresProductRepository(banco_limpo).add(Product(ProductId("p1"), _T1, "Moqueca"))
    cardapio = PostgresMenuRepository(banco_limpo)

    erro = _com_transacao_aberta(
        banco_limpo,
        "INSERT INTO menu_items (tenant_id, product_id, price, position, on_menu, version) "
        "VALUES ('t1', 'p1', 15, 0, true, 1)",
        lambda: cardapio.save(MenuItem(ProductId("p1"), _T1, Price(Decimal(20)), version=1)),
    )

    assert isinstance(erro, MenuItemVersionConflictError)
    assert (erro.expected_version, erro.current_version) == (0, 1)


def test_de_duas_marcacoes_simultaneas_de_esgotado_nenhuma_falha(banco_limpo: Engine) -> None:
    PostgresProductRepository(banco_limpo).add(Product(ProductId("p1"), _T1, "Moqueca"))
    cardapio = PostgresMenuRepository(banco_limpo)
    erro = _com_transacao_aberta(
        banco_limpo,
        "INSERT INTO sold_out_products (tenant_id, unit_id, product_id) VALUES ('t1', 'u1', 'p1')",
        lambda: cardapio.set_sold_out(_T1, UnitId("u1"), ProductId("p1"), sold_out=True),
    )
    assert erro is None


@pytest.mark.parametrize("nome", sorted(metadata.tables))
def test_a_migration_cria_o_que_tables_descreve(engine: Engine, nome: str) -> None:
    tabela = metadata.tables[nome]
    banco = inspect(engine)
    assert {(c["name"], c["nullable"], str(c["type"])) for c in banco.get_columns(nome)} == {
        (c.name, c.nullable, c.type.compile(engine.dialect)) for c in tabela.columns
    }
    assert all(c["default"] is None for c in banco.get_columns(nome))
    estrangeiras = banco.get_foreign_keys(nome)
    nomes = {
        banco.get_pk_constraint(nome)["name"],
        *(u["name"] for u in banco.get_unique_constraints(nome)),
        *(c["name"] for c in banco.get_check_constraints(nome)),
        *(f["name"] for f in estrangeiras),
    }
    assert nomes == {str(c.name) for c in tabela.constraints}
    # FK só dentro do BC (ADR 3.3.0002), e sempre com o tenant.
    assert all(
        (f["referred_table"], f["constrained_columns"], f["referred_columns"])
        == ("products", ["tenant_id", "product_id"], ["tenant_id", "id"])
        for f in estrangeiras
    )
    assert bool(estrangeiras) is (nome != "products")
