"""O schema de ordering no catálogo do Postgres, e as garantias do banco sem o adapter."""

from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

import pytest
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from sqlalchemy import Connection, Engine, Table, text
from sqlalchemy.exc import IntegrityError

from restaurant_hub.features.ordering.adapters.out.postgres.integrity_errors import violates
from restaurant_hub.features.ordering.adapters.out.postgres.tables import (
    dining_tables,
    order_items,
    ordering_metadata,
    orders,
    table_services,
)

pytestmark = pytest.mark.integration

_QUANDO = datetime(2026, 12, 28, tzinfo=UTC)
_UNIDADE: dict[str, Any] = {"tenant_id": "t1", "unit_id": "u1"}
_MESA = {**_UNIDADE, "id": "m1", "name": "12", "code": "a" * 22, "active": True}
_ABERTO = {
    **_UNIDADE,
    "id": "s1",
    "table_id": "m1",
    "opened_by": "ana",
    "opened_at": _QUANDO,
    "closed_by": None,
    "closed_at": None,
}
_PEDIDO = {
    **_UNIDADE,
    "id": "o1",
    "service_id": "s1",
    "table_id": "m1",
    "author_kind": "attendant",
    "author_id": "ana",
    "placed_at": _QUANDO,
    "status": "received",
    "status_changed_by": None,
    "status_changed_at": None,
    "version": 1,
}
_MUDADO = {
    **_PEDIDO,
    "status": "preparing",
    "status_changed_by": "caio",
    "status_changed_at": _QUANDO,
    "version": 2,
}
_ITEM: dict[str, Any] = {
    "order_id": "o1",
    "position": 1,
    "product_id": "p1",
    "name": "Moqueca",
    "unit_price": Decimal("89.90"),
    "quantity": 1,
    "note": None,
}


def _nomes(conexao: Connection, consulta: str) -> dict[str, str]:
    tabelas = list(ordering_metadata.tables)
    linhas = conexao.execute(text(consulta), {"tabelas": tabelas})
    return {linha[0]: linha[1] for linha in linhas}


_CONSTRAINTS = (
    "SELECT conname, pg_get_constraintdef(c.oid) FROM pg_constraint c "
    "JOIN pg_class t ON t.oid = conrelid "
    "WHERE contype <> 'n' AND t.relnamespace = current_schema()::regnamespace "
    "AND t.relname = ANY(:tabelas)"
)
_INDICES = (
    "SELECT indexname, replace(indexdef, current_schema() || '.', '') FROM pg_indexes "
    "WHERE schemaname = current_schema() AND tablename = ANY(:tabelas)"
)


def test_a_migration_criou_as_colunas_de_tables_py(engine: Engine) -> None:
    with engine.connect() as conexao:
        contexto = MigrationContext.configure(
            conexao,
            opts={
                "compare_type": True,
                "include_object": lambda _objeto, nome, tipo, _refletido, _outro: (
                    tipo != "table" or nome in ordering_metadata.tables
                ),
            },
        )
        assert compare_metadata(contexto, ordering_metadata) == []


def test_as_constraints_e_os_indices_do_banco_sao_os_de_tables_py(banco_limpo: Engine) -> None:
    """Recriados do texto de `tables.py` num schema à parte, têm a mesma definição no catálogo."""
    with banco_limpo.connect() as conexao:
        do_banco = [_nomes(conexao, consulta) for consulta in (_CONSTRAINTS, _INDICES)]
        conexao.execute(text("CREATE SCHEMA espelho"))
        conexao.execute(text("SET LOCAL search_path TO espelho"))
        ordering_metadata.create_all(conexao)
        declarados = [_nomes(conexao, consulta) for consulta in (_CONSTRAINTS, _INDICES)]
        conexao.rollback()

    assert do_banco == declarados
    assert all(do_banco)


def _grava(conexao: Connection, *linhas: tuple[Table, dict[str, Any]]) -> None:
    for tabela, linha in linhas:
        conexao.execute(tabela.insert().values(linha))


def test_o_envio_repetido_no_atendimento_e_recusado_pelo_banco(banco_limpo: Engine) -> None:
    enviado = {**_PEDIDO, "request_key": "k1"}
    with banco_limpo.connect() as conexao:
        _grava(conexao, (dining_tables, _MESA), (table_services, _ABERTO), (orders, enviado))
        with pytest.raises(IntegrityError) as erro:
            _grava(conexao, (orders, {**enviado, "id": "o2"}))

    assert violates(erro.value, "uq_orders_service_request"), str(erro.value)


def test_as_linhas_legais_entram(banco_limpo: Engine) -> None:
    fechado = {**_ABERTO, "closed_by": "bia", "closed_at": _QUANDO}
    with banco_limpo.begin() as conexao:
        _grava(
            conexao,
            (dining_tables, _MESA),
            (dining_tables, {**_MESA, "id": "m2", "unit_id": "u2", "code": "b" * 22}),
            (table_services, fechado),
            (table_services, {**fechado, "id": "s2"}),
            (table_services, {**_ABERTO, "id": "s3"}),
            (orders, _PEDIDO),
            (orders, {**_MUDADO, "id": "o2", "author_kind": "table", "author_id": None}),
            # Sem chave de envio nada colide; com ela, só dentro do atendimento.
            (orders, {**_PEDIDO, "id": "o3"}),
            (orders, {**_PEDIDO, "id": "o4", "request_key": "k1"}),
            (orders, {**_PEDIDO, "id": "o5", "request_key": "k1", "service_id": "s2"}),
            (order_items, {**_ITEM, "unit_price": Decimal(0)}),
            (order_items, {**_ITEM, "position": 2, "unit_price": Decimal("99999.99")}),
        )


@pytest.mark.parametrize(
    ("tabela", "linha", "constraint"),
    [
        (dining_tables, {**_MESA, "id": "m2", "code": "b" * 22}, "uq_dining_tables_unit_name"),
        # O código é único no sistema inteiro: noutro restaurante também colide.
        (dining_tables, {**_MESA, "id": "m2", "tenant_id": "t2"}, "uq_dining_tables_code"),
        (table_services, {**_ABERTO, "id": "s2"}, "uq_table_services_open_table"),
        (table_services, {**_ABERTO, "id": "s2", "unit_id": "u2"}, "fk_table_services_table"),
        (
            table_services,
            {**_ABERTO, "id": "s2", "closed_by": "bia"},
            "ck_table_services_closed_together",
        ),
        (orders, {**_PEDIDO, "table_id": "m2"}, "fk_orders_service"),
        (orders, {**_PEDIDO, "tenant_id": "t2"}, "fk_orders_service"),
        (orders, {**_PEDIDO, "author_id": None}, "ck_orders_author_has_account"),
        (orders, {**_PEDIDO, "author_kind": "table"}, "ck_orders_author_has_account"),
        (
            orders,
            {**_PEDIDO, "author_kind": "robot", "author_id": None},
            "ck_orders_author_known",
        ),
        (orders, {**_MUDADO, "status": "burnt"}, "ck_orders_status_known"),
        (orders, {**_MUDADO, "version": 1}, "ck_orders_version"),
        (orders, {**_PEDIDO, "version": 2}, "ck_orders_version"),
        (
            orders,
            {**_MUDADO, "status_changed_by": None, "status_changed_at": None},
            "ck_orders_status_change",
        ),
        (orders, {**_MUDADO, "status_changed_at": None}, "ck_orders_status_change"),
    ],
)
def test_a_linha_ilegal_e_recusada_pelo_banco(
    banco_limpo: Engine, tabela: Table, linha: dict[str, Any], constraint: str
) -> None:
    with banco_limpo.connect() as conexao:
        _grava(conexao, (dining_tables, _MESA), (table_services, _ABERTO))
        with pytest.raises(IntegrityError) as erro:
            _grava(conexao, (tabela, linha))

    assert violates(erro.value, constraint), str(erro.value)


@pytest.mark.parametrize(
    ("mudanca", "constraint"),
    [
        ({"order_id": "nada"}, "fk_order_items_order"),
        ({"position": 0}, "ck_order_items_position_positive"),
        ({"unit_price": Decimal("-0.01")}, "ck_order_items_price_not_negative"),
        ({"quantity": 0}, "ck_order_items_quantity_positive"),
    ],
)
def test_o_item_ilegal_e_recusado_pelo_banco(
    banco_limpo: Engine, mudanca: dict[str, Any], constraint: str
) -> None:
    with banco_limpo.connect() as conexao:
        _grava(conexao, (dining_tables, _MESA), (table_services, _ABERTO), (orders, _PEDIDO))
        with pytest.raises(IntegrityError) as erro:
            _grava(conexao, (order_items, {**_ITEM, **mudanca}))

    assert violates(erro.value, constraint), str(erro.value)
