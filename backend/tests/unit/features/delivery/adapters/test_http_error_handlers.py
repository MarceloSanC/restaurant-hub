"""O mapa exceção → status de delivery, transcrito, e o corpo da recusa."""

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from restaurant_hub.features.delivery.adapters.inbound.http.error_handlers import (
    DELIVERY_ERROR_STATUS,
    error_code,
    register_delivery_error_handlers,
    resolve_status,
)
from restaurant_hub.features.delivery.application.errors import (
    DeliveryApplicationError,
    DeliveryNotFoundError,
)
from restaurant_hub.features.delivery.domain.exceptions.errors import (
    DeliveryError,
    InactiveCourierError,
)

pytestmark = pytest.mark.unit

_FAIXAS = {
    404: {"courier_not_found", "delivery_not_found"},
    409: {
        "courier_version_conflict",
        "delivery_version_conflict",
        "invalid_delivery_transition",
        "delivery_already_finished",
        "inactive_courier",
        "unit_timezone_unavailable",
    },
    422: {
        "invalid_identifier",
        "invalid_courier_name",
        "invalid_phone",
        "invalid_customer",
        "invalid_amount_due",
        "invalid_delivery_note",
        "invalid_delivery_day",
        "invalid_delivery_record",
    },
}


def test_a_faixa_e_o_code_de_cada_erro() -> None:
    lidas: dict[int, set[str]] = {}
    for tipo, status in DELIVERY_ERROR_STATUS.items():
        lidas.setdefault(status, set()).add(error_code(tipo.__new__(tipo)))

    assert lidas == _FAIXAS


def test_a_subclasse_herda_a_faixa_e_a_raiz_nunca_e_500() -> None:
    class Especial(InactiveCourierError):
        pass

    assert resolve_status(Especial("c1")) == 409  # noqa: PLR2004
    assert resolve_status(DeliveryError("x")) == 422  # noqa: PLR2004
    assert resolve_status(DeliveryApplicationError("x")) == 422  # noqa: PLR2004


@pytest.mark.parametrize(
    ("erro", "status", "code"),
    [
        (DeliveryNotFoundError("d1"), 404, "delivery_not_found"),
        (InactiveCourierError("c1"), 409, "inactive_courier"),
    ],
)
def test_o_corpo_leva_detalhe_tipo_e_code(erro: Exception, status: int, code: str) -> None:
    app = FastAPI()
    register_delivery_error_handlers(app)

    @app.get("/x")
    def rota() -> None:
        raise erro

    resposta = TestClient(app).get("/x")

    assert resposta.status_code == status
    assert resposta.json() == {"detail": str(erro), "type": "delivery_error", "code": code}
