"""Preço em texto, corpos estritos e o que a borda recusa antes do use case."""

import pytest
from pydantic import BaseModel, ValidationError

from restaurant_hub.features.ordering.adapters.inbound.http.schemas import (
    ChangeOrderStatusRequest,
    CreateTableRequest,
    PlaceOrderRequest,
    UpdateTableRequest,
    to_price,
)
from restaurant_hub.features.ordering.domain.exceptions.errors import InvalidPriceError

pytestmark = pytest.mark.unit

_ITEM: dict[str, object] = {
    "product_id": "p1",
    "name": "Moqueca",
    "unit_price": "89.90",
    "quantity": 1,
}


@pytest.mark.parametrize("raw", ["89.90", "0", "-3", "0.001", "5.00"])
def test_texto_decimal_vira_o_valor_exato(raw: str) -> None:
    assert str(to_price(raw)) == raw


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
    with pytest.raises(InvalidPriceError):
        to_price(raw)


@pytest.mark.parametrize(
    ("model", "body"),
    [
        (CreateTableRequest, {"name": "1", "code": "escolhido"}),
        (CreateTableRequest, {"name": "1", "tenant_id": "t2"}),
        (UpdateTableRequest, {"active": "false"}),
        (UpdateTableRequest, {"code": "escolhido"}),
        (PlaceOrderRequest, {"items": [_ITEM], "author_kind": "table"}),
        (PlaceOrderRequest, {"items": [{**_ITEM, "unit_price": 89.9}]}),
        (PlaceOrderRequest, {"items": [{**_ITEM, "quantity": "1"}]}),
        (PlaceOrderRequest, {"items": [{**_ITEM, "quantity": True}]}),
        (PlaceOrderRequest, {"items": [{**_ITEM, "total": "1.00"}]}),
        (ChangeOrderStatusRequest, {"status": "burnt", "expected_version": 1}),
        (ChangeOrderStatusRequest, {"status": "ready"}),
        (ChangeOrderStatusRequest, {"status": "ready", "expected_version": "1"}),
    ],
)
def test_corpo_fora_do_contrato_e_recusado(model: type[BaseModel], body: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        model.model_validate(body)
