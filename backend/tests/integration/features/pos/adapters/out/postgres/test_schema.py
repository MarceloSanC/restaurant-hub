"""O schema de pos: a migration e as tabelas dizem o mesmo, e o banco recusa a linha torta."""

from typing import Any

import pytest
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from sqlalchemy import Engine, inspect, text
from sqlalchemy.exc import IntegrityError

from restaurant_hub.features.pos.adapters.out.postgres.tables import pos_metadata

pytestmark = pytest.mark.integration

_TABLES = {"sales_days", "sales_day_products", "pos_credentials", "pos_shop_links"}
_DAY = "INSERT INTO sales_days VALUES ('t1', 'u1', '2026-12-01', :source, :imported_by, now())"
_PRODUCT = (
    "INSERT INTO sales_day_products VALUES ('t1', 'u1', :day, :code, 'X', :quantity, :amount)"
)
_OK: dict[str, Any] = {"day": "2026-12-01", "code": "1", "quantity": "0.001", "amount": "0"}


def test_a_migration_e_o_schema_declarado_coincidem(engine: Engine) -> None:
    def mine(name: str | None, type_: str, _: object) -> bool:
        return type_ != "table" or name in _TABLES

    with engine.connect() as connection:
        context = MigrationContext.configure(
            connection, opts={"include_name": mine, "compare_type": True}
        )
        assert compare_metadata(context, pos_metadata) == []
        checks = {
            table: {check["name"] for check in inspect(connection).get_check_constraints(table)}
            for table in _TABLES
        }
    declared = {
        table.name: {c.name for c in table.constraints if str(c.name).startswith("ck_")}
        for table in pos_metadata.sorted_tables
    }
    assert checks == declared


def test_nao_ha_coluna_para_o_cliente_final() -> None:
    """Critério da issue #353: a lista é fechada, e coluna nova passa por aqui."""
    assert {table.name: set(table.c.keys()) for table in pos_metadata.sorted_tables} == {
        "sales_days": {"tenant_id", "unit_id", "day", "source", "imported_by", "imported_at"},
        "sales_day_products": {
            "tenant_id",
            "unit_id",
            "day",
            "product_code",
            "product_name",
            "quantity",
            "amount",
        },
        "pos_credentials": {"tenant_id", "key_id", "sealed", "saved_by", "saved_at"},
        "pos_shop_links": {
            "tenant_id",
            "unit_id",
            "shop_id",
            "shop_name",
            "linked_by",
            "linked_at",
        },
    }


@pytest.mark.parametrize(
    ("source", "imported_by", "constraint"),
    [
        ("sync", None, None),
        ("file", "ana", None),
        ("file", None, "ck_sales_days_file_has_author"),
        ("fax", "ana", "ck_sales_days_source_known"),
    ],
)
def test_a_origem_do_dia(
    banco_limpo: Engine, source: str, imported_by: str | None, constraint: str | None
) -> None:
    row = {"source": source, "imported_by": imported_by}
    if constraint is None:
        with banco_limpo.begin() as connection:
            connection.execute(text(_DAY), row)
        return
    with pytest.raises(IntegrityError, match=constraint), banco_limpo.begin() as connection:
        connection.execute(text(_DAY), row)


@pytest.mark.parametrize(
    ("change", "constraint"),
    [
        ({}, "pk_sales_day_products"),
        ({"code": "2", "day": "2026-12-02"}, "fk_sales_day_products_day"),
        ({"code": "2", "quantity": "0"}, "ck_sales_day_products_quantity_positive"),
        ({"code": "2", "amount": "-0.01"}, "ck_sales_day_products_amount_not_negative"),
    ],
)
def test_o_produto_que_o_banco_recusa(
    banco_limpo: Engine, change: dict[str, str], constraint: str
) -> None:
    with banco_limpo.begin() as connection:
        connection.execute(text(_DAY), {"source": "sync", "imported_by": None})
        connection.execute(text(_PRODUCT), _OK)

    with pytest.raises(IntegrityError, match=constraint), banco_limpo.begin() as connection:
        connection.execute(text(_PRODUCT), _OK | change)
