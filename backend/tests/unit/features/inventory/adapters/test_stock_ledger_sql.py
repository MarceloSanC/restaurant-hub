"""O lock do livro: a chave separa endereços, e separa inventory dos outros locks."""

import pytest
from sqlalchemy import Select
from sqlalchemy.dialects import postgresql

from restaurant_hub.features.inventory.adapters.out.postgres.stock_entry_repository import (
    ledger_lock_statement,
)
from restaurant_hub.features.inventory.domain.value_objects.identifiers import (
    IngredientId,
    TenantId,
    UnitId,
)
from restaurant_hub.features.inventory.domain.value_objects.stock_address import StockAddress

pytestmark = pytest.mark.unit


def _compiled(tenant: str, unit: str, ingredient: str) -> tuple[str, object]:
    address = StockAddress(TenantId(tenant), UnitId(unit), IngredientId(ingredient))
    lock = ledger_lock_statement(address)
    assert isinstance(lock, Select)
    statement = lock.compile(dialect=postgresql.dialect())  # type: ignore[no-untyped-call]
    return str(statement), statement.params["hashtextextended_1"]


def test_a_chave_e_do_endereco_inteiro() -> None:
    sql, key = _compiled("t1", "u1", "i1")

    assert "pg_advisory_xact_lock(hashtextextended(" in sql
    assert key == "stock\x1ft1\x1fu1\x1fi1"
    assert len({_compiled(*parts)[1] for parts in (("a", "bc", "d"), ("ab", "c", "d"))}) == 2  # noqa: PLR2004
