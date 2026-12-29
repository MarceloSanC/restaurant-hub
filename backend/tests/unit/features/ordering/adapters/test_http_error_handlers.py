"""O mapa exceção → status de ordering, transcrito, e o corpo da recusa."""

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from restaurant_hub.features.ordering.adapters.inbound.http.error_handlers import (
    ORDERING_ERROR_STATUS,
    error_code,
    register_ordering_error_handlers,
    resolve_status,
)
from restaurant_hub.features.ordering.application.errors import (
    DiningTableNotFoundError,
    OrderingApplicationError,
    TableAlreadyOpenError,
    TooManyRequestsError,
)
from restaurant_hub.features.ordering.domain.exceptions.errors import OrderingError

pytestmark = pytest.mark.unit

_FAIXAS = {
    404: {
        "dining_table_not_found",
        "table_service_not_found",
        "order_not_found",
        "table_not_available",
        "till_submission_not_found",
    },
    409: {
        "table_ordering_paused",
        "duplicate_table_name",
        "table_already_open",
        "order_version_conflict",
        "inactive_table",
        "table_occupied",
        "table_service_closed",
        "pending_orders",
        "invalid_status_transition",
        "product_not_on_menu",
        "product_sold_out",
        "order_request_reused",
        "till_submission_conflict",
        "till_task_changed",
        "till_hold_refused",
        "till_resend_refused",
    },
    422: {
        "invalid_identifier",
        "invalid_table_name",
        "invalid_table_code",
        "invalid_till_submission",
        "invalid_table_service",
        "invalid_price",
        "invalid_order_item",
        "invalid_order",
    },
    429: {"too_many_requests"},
}


def test_a_faixa_e_o_code_de_cada_erro() -> None:
    lidas: dict[int, set[str]] = {}
    for tipo, status in ORDERING_ERROR_STATUS.items():
        lidas.setdefault(status, set()).add(error_code(tipo.__new__(tipo)))

    assert lidas == _FAIXAS


def test_a_subclasse_herda_a_faixa_e_a_raiz_nunca_e_500() -> None:
    class Especial(TableAlreadyOpenError):
        pass

    assert resolve_status(Especial("m1")) == 409  # noqa: PLR2004
    assert resolve_status(OrderingError("x")) == 422  # noqa: PLR2004
    assert resolve_status(OrderingApplicationError("x")) == 422  # noqa: PLR2004


@pytest.mark.parametrize(
    ("erro", "status", "code"),
    [
        (DiningTableNotFoundError("m1"), 404, "dining_table_not_found"),
        (TableAlreadyOpenError("m1"), 409, "table_already_open"),
        (TooManyRequestsError(7), 429, "too_many_requests"),
    ],
)
def test_o_corpo_leva_detalhe_tipo_e_code(erro: Exception, status: int, code: str) -> None:
    app = FastAPI()
    register_ordering_error_handlers(app)

    @app.get("/x")
    def rota() -> None:
        raise erro

    resposta = TestClient(app).get("/x")

    assert resposta.status_code == status
    assert resposta.json() == {"detail": str(erro), "type": "ordering_error", "code": code}
    assert resposta.headers["cache-control"] == "no-store"
    assert resposta.headers.get("retry-after") == ("7" if status == 429 else None)  # noqa: PLR2004
