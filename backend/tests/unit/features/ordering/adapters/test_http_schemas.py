"""Corpos estritos: o que a borda recusa antes do use case."""

from uuid import uuid4

import pytest
from pydantic import BaseModel, ValidationError

from restaurant_hub.features.ordering.adapters.inbound.http.public_schemas import (
    PlaceCustomerOrderRequest,
)
from restaurant_hub.features.ordering.adapters.inbound.http.schemas import (
    ChangeOrderStatusRequest,
    CreateTableRequest,
    PlaceOrderRequest,
    UpdateTableRequest,
)

pytestmark = pytest.mark.unit

_ITEM: dict[str, object] = {"product_id": "p1", "quantity": 1}
_CUSTOMER_ORDER: dict[str, object] = {
    "visit_id": "s1",
    "request_id": str(uuid4()),
    "items": [_ITEM],
}


@pytest.mark.parametrize(
    ("model", "body"),
    [
        (CreateTableRequest, {"name": "1", "code": "escolhido"}),
        (CreateTableRequest, {"name": "1", "tenant_id": "t2"}),
        (UpdateTableRequest, {"active": "false"}),
        (UpdateTableRequest, {"code": "escolhido"}),
        (PlaceOrderRequest, {"items": [_ITEM], "author_kind": "table"}),
        # O nome e o preço são os do cardápio: mandá-los não é ignorado, é recusado.
        (PlaceOrderRequest, {"items": [{**_ITEM, "unit_price": "0.01"}]}),
        (PlaceOrderRequest, {"items": [{**_ITEM, "name": "Moqueca"}]}),
        (PlaceOrderRequest, {"items": [{**_ITEM, "quantity": "1"}]}),
        (PlaceOrderRequest, {"items": [{**_ITEM, "quantity": True}]}),
        (PlaceOrderRequest, {"items": [{**_ITEM, "total": "1.00"}]}),
        *(
            (PlaceCustomerOrderRequest, {**_CUSTOMER_ORDER, **changed})
            for changed in (
                {"items": [{**_ITEM, "unit_price": "0.01"}]},
                {"items": [{**_ITEM, "name": "Moqueca"}]},
                {"items": [{**_ITEM, "quantity": "1"}]},
                {"items": [_ITEM] * 51},
                {"request_id": "não é uuid"},
                {"visit_id": None},
                {"tenant_id": "t2"},
                {"table_id": "m1"},
                {"author_kind": "attendant"},
            )
        ),
        (ChangeOrderStatusRequest, {"status": "burnt", "expected_version": 1}),
        (ChangeOrderStatusRequest, {"status": "ready"}),
        (ChangeOrderStatusRequest, {"status": "ready", "expected_version": "1"}),
    ],
)
def test_corpo_fora_do_contrato_e_recusado(model: type[BaseModel], body: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        model.model_validate(body)


def test_o_corpo_do_cliente_aceito_e_o_que_os_casos_acima_estragam() -> None:
    body = PlaceCustomerOrderRequest.model_validate(_CUSTOMER_ORDER)

    assert (body.visit_id, str(body.request_id)) == ("s1", _CUSTOMER_ORDER["request_id"])
