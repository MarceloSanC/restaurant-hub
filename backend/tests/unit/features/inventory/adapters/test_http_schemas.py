"""Quantidade em texto, corpos estritos e o contrato das respostas."""

from datetime import UTC, datetime
from decimal import Decimal

import pytest
from pydantic import ValidationError

from restaurant_hub.features.inventory.adapters.inbound.http.schemas import (
    CreateIngredientRequest,
    RecordCountRequest,
    RecordMovementRequest,
    ReverseEntryRequest,
    StockEntryResponse,
    StockItemResponse,
    to_quantity,
)
from restaurant_hub.features.inventory.application.dtos.results import (
    IngredientResult,
    StockEntryResult,
    StockItemResult,
)
from restaurant_hub.features.inventory.domain.exceptions.errors import InvalidQuantityError
from restaurant_hub.features.inventory.domain.value_objects.measure import Measure

pytestmark = pytest.mark.unit


@pytest.mark.parametrize("raw", ["12.5", "0", "-3", "0.001", "5.000"])
def test_texto_decimal_vira_o_valor_exato(raw: str) -> None:
    assert str(to_quantity(raw)) == raw


@pytest.mark.parametrize(
    "raw",
    [
        *("", " 1", "1 ", "1\n", "1,5", "1_000", "1e3", "+1", ".5", "5.", "NaN", "Infinity"),
        "\u0661",  # dígito de outro alfabeto (árabe-índico)
        "9" * 21,
        "0." + "1" * 21,
    ],
)
def test_o_que_o_decimal_aceitaria_a_mais_e_recusado(raw: str) -> None:
    with pytest.raises(InvalidQuantityError):
        to_quantity(raw)


@pytest.mark.parametrize(
    ("model", "body"),
    [
        (RecordMovementRequest, {"quantity": 1.5}),
        (RecordMovementRequest, {"quantity": "1", "unit_id": "u2"}),
        (RecordCountRequest, {"quantity": "1"}),
        (RecordCountRequest, {"counted_quantity": 3}),
        (ReverseEntryRequest, {"entry_number": 0}),
        (ReverseEntryRequest, {"entry_number": 2**31}),
        (CreateIngredientRequest, {"name": "x", "measure": "lb"}),
        (CreateIngredientRequest, {"name": "x", "measure": "kg", "tenant_id": "t2"}),
    ],
)
def test_corpo_fora_do_contrato_e_recusado(
    model: type[RecordMovementRequest], body: dict[str, object]
) -> None:
    with pytest.raises(ValidationError):
        model.model_validate(body)


def test_as_respostas_levam_a_quantidade_como_texto_na_escala() -> None:
    item = StockItemResult(
        IngredientResult("i1", "Tomate", Measure.KILOGRAM), Decimal("-2.000"), negative=True
    )
    entry = StockEntryResult(
        number=3,
        kind="reversal",
        delta=Decimal("1.500"),
        balance_after=Decimal("-2.000"),
        negative=True,
        recorded_by="ana",
        recorded_at=datetime(2026, 12, 28, 9, tzinfo=UTC),
        note="erro",
        reverses=2,
        invoice_id="n1",
        sales_day=None,
    )

    assert StockItemResponse.from_result(item).model_dump(mode="json") == {
        "ingredient_id": "i1",
        "name": "Tomate",
        "measure": "kg",
        "balance": "-2.000",
        "negative": True,
    }
    assert StockEntryResponse.from_result(entry).model_dump(mode="json") == {
        "number": 3,
        "kind": "reversal",
        "delta": "1.500",
        "balance_after": "-2.000",
        "negative": True,
        "recorded_by": "ana",
        "recorded_at": "2026-12-28T09:00:00Z",
        "note": "erro",
        "reverses": 2,
        "invoice_id": "n1",
        "sales_day": None,
    }
