"""O mapa exceção → status de pos, transcrito, e o corpo da recusa."""

from datetime import date

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from restaurant_hub.features.pos.adapters.inbound.http.error_handlers import (
    POS_ERROR_STATUS,
    error_code,
    register_pos_error_handlers,
    resolve_status,
)
from restaurant_hub.features.pos.application.errors import (
    FileProblem,
    PosApplicationError,
    SalesDayNotFoundError,
    SalesFileRejectedError,
    SalesFileTooLargeError,
)
from restaurant_hub.features.pos.domain.exceptions.errors import PosError

pytestmark = pytest.mark.unit

_FAIXAS = {
    404: {"sales_day_not_found"},
    409: {
        "sales_feed_credentials_refused",
        "sales_feed_shop_not_found",
        "pos_connection_missing",
        "unit_not_linked",
        "shop_already_linked",
        "credential_unreadable",
    },
    413: {"sales_file_too_large"},
    422: {
        "sales_file_rejected",
        "invalid_identifier",
        "invalid_sale_value",
        "invalid_sales_day",
        "invalid_pos_credentials",
        "invalid_sync_period",
    },
    502: {"sales_feed", "sales_feed_unexpected_answer"},
    503: {
        "sales_feed_busy",
        "sales_feed_unavailable",
        "credential_encryption_not_configured",
    },
}


def test_a_faixa_e_o_code_de_cada_erro() -> None:
    lidas: dict[int, set[str]] = {}
    for tipo, status in POS_ERROR_STATUS.items():
        lidas.setdefault(status, set()).add(error_code(tipo.__new__(tipo)))

    assert lidas == _FAIXAS


def test_a_subclasse_herda_a_faixa_e_a_raiz_nunca_e_500() -> None:
    class Especial(SalesFileTooLargeError):
        pass

    assert resolve_status(Especial(1024)) == 413  # noqa: PLR2004
    assert resolve_status(PosError("x")) == 422  # noqa: PLR2004
    assert resolve_status(PosApplicationError("x")) == 422  # noqa: PLR2004


@pytest.mark.parametrize(
    ("erro", "status", "code", "extra"),
    [
        (SalesDayNotFoundError(date(2026, 12, 1)), 404, "sales_day_not_found", {}),
        (PosError("regra"), 422, "pos", {}),
        (
            SalesFileRejectedError(
                (FileProblem(2, "dia", "não existe"), FileProblem(3, None, "torta")), 9
            ),
            422,
            "sales_file_rejected",
            {
                "problems": [
                    {"line": 2, "column": "dia", "reason": "não existe"},
                    {"line": 3, "column": None, "reason": "torta"},
                ],
                "problem_count": 9,
            },
        ),
    ],
)
def test_o_corpo_leva_detalhe_tipo_code_e_os_defeitos_do_arquivo(
    erro: Exception, status: int, code: str, extra: dict[str, object]
) -> None:
    app = FastAPI()
    register_pos_error_handlers(app)

    @app.get("/x")
    def rota() -> None:
        raise erro

    resposta = TestClient(app).get("/x")

    assert resposta.status_code == status
    assert resposta.json() == {"detail": str(erro), "type": "pos_error", "code": code, **extra}
