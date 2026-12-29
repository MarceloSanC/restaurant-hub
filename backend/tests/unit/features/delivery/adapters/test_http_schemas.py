"""Dinheiro em texto, corpos estritos e a versão obrigatória nas mudanças."""

from typing import Any

import pytest
from pydantic import BaseModel, ValidationError

from restaurant_hub.features.delivery.adapters.inbound.http.schemas import (
    CancelRunRequest,
    CompleteDeliveryRequest,
    CreateCourierRequest,
    CreateDeliveryRequest,
    CreateRunRequest,
    DepartRunRequest,
    DispatchDeliveryRequest,
    FailDeliveryRequest,
    FailStopRequest,
    UpdateCourierRequest,
    UpdateDeliveryRequest,
    UpdateRunRequest,
    to_amount,
)
from restaurant_hub.features.delivery.domain.exceptions.errors import InvalidAmountDueError

pytestmark = pytest.mark.unit

_DELIVERY = {"customer_name": "Ana", "address": "Rua B, 2", "amount_due": "10"}
_COURIER = {"name": "João", "phone": "11 97777-6666"}


@pytest.mark.parametrize("raw", ["45.90", "0", "-3", "0.001"])
def test_texto_decimal_vira_o_valor_exato(raw: str) -> None:
    assert str(to_amount(raw)) == raw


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
    with pytest.raises(InvalidAmountDueError):
        to_amount(raw)


def test_telefone_e_observacao_sao_opcionais() -> None:
    details = CreateDeliveryRequest.model_validate(_DELIVERY).to_details()

    assert (details.customer_phone, details.note) == (None, None)


@pytest.mark.parametrize(
    ("model", "body"),
    [
        (CreateDeliveryRequest, {**_DELIVERY, "amount_due": 10.5}),
        (CreateDeliveryRequest, {**_DELIVERY, "unit_id": "u2"}),
        (CreateDeliveryRequest, {**_DELIVERY, "customer_name": None}),
        (UpdateDeliveryRequest, _DELIVERY),
        (CreateCourierRequest, {**_COURIER, "tenant_id": "t2"}),
        (UpdateCourierRequest, {**_COURIER, "expected_version": 1}),
        (UpdateCourierRequest, {**_COURIER, "active": "no", "expected_version": 1}),
        (DispatchDeliveryRequest, {"expected_version": 1}),
        (FailDeliveryRequest, {"reason": "rain", "expected_version": 1}),
        (FailDeliveryRequest, {"expected_version": 1}),
        (CreateRunRequest, {"courier_id": "c1"}),
        (CreateRunRequest, {"courier_id": "c1", "stops": "d1"}),
        (CreateRunRequest, {"courier_id": "c1", "stops": [{"delivery_id": "d1"}]}),
        (CreateRunRequest, {"courier_id": "c1", "stops": [], "unit_id": "u2"}),
        (UpdateRunRequest, {"courier_id": "c1", "stops": []}),
        (DepartRunRequest, {}),
        (CancelRunRequest, {}),
        (FailStopRequest, {}),
        (FailStopRequest, {"reason": "rain"}),
    ],
)
def test_corpo_fora_do_contrato_e_recusado(model: type[BaseModel], body: dict[str, Any]) -> None:
    with pytest.raises(ValidationError):
        model.model_validate(body)


@pytest.mark.parametrize("version", [None, 0, -1, "1", 1.0, True, 2**31])
def test_a_versao_esperada_e_um_inteiro_que_a_coluna_guarda(version: object) -> None:
    with pytest.raises(ValidationError):
        CompleteDeliveryRequest.model_validate({"expected_version": version})
