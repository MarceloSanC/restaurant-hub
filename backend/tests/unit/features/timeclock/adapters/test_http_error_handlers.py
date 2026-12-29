"""O mapa exceção → status de timeclock, transcrito, e o corpo da recusa."""

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from restaurant_hub.features.timeclock.adapters.inbound.http.error_handlers import (
    TIMECLOCK_ERROR_STATUS,
    error_code,
    register_timeclock_error_handlers,
    resolve_status,
)
from restaurant_hub.features.timeclock.application.errors import (
    ClockPersonNotFoundError,
    TimeclockApplicationError,
    TimeRecordSourceCredentialsRefusedError,
    TimeRecordSourceUnavailableError,
)
from restaurant_hub.features.timeclock.domain.exceptions.errors import (
    InvalidToleranceConfigError,
    TimeclockError,
)

pytestmark = pytest.mark.unit

_FAIXAS = {
    404: {
        "time_record_source_not_configured",
        "clock_person_not_found",
        "linked_employee_not_found",
        "clock_person_link_not_found",
    },
    409: {
        "clock_person_already_linked",
        "employee_already_linked",
        "clock_source_unit_mismatch",
        "unit_timezone_unavailable",
    },
    422: {
        "invalid_identifier",
        "invalid_attendance_request",
        "invalid_tolerance_config",
        "invalid_time_record",
        "invalid_planned_shift",
        "invalid_day_cutoff",
        "invalid_reconciliation_input",
    },
    502: {
        "time_record_source",
        "time_record_source_credentials_refused",
        "time_record_source_unexpected_answer",
    },
    503: {"time_record_source_unavailable"},
}


def test_a_faixa_e_o_code_de_cada_erro() -> None:
    read: dict[int, set[str]] = {}
    for kind, status in TIMECLOCK_ERROR_STATUS.items():
        read.setdefault(status, set()).add(error_code(kind.__new__(kind)))

    assert read == _FAIXAS


def test_a_subclasse_herda_a_faixa_e_a_raiz_nunca_e_500() -> None:
    class Especial(TimeRecordSourceUnavailableError):
        pass

    assert resolve_status(Especial("x")) == 503  # noqa: PLR2004
    assert resolve_status(TimeclockError("x")) == 422  # noqa: PLR2004
    assert resolve_status(TimeclockApplicationError("x")) == 422  # noqa: PLR2004


@pytest.mark.parametrize(
    ("error", "status", "code"),
    [
        (ClockPersonNotFoundError(), 404, "clock_person_not_found"),
        (InvalidToleranceConfigError("x"), 422, "invalid_tolerance_config"),
        (TimeRecordSourceUnavailableError("x"), 503, "time_record_source_unavailable"),
        (
            TimeRecordSourceCredentialsRefusedError("x"),
            502,
            "time_record_source_credentials_refused",
        ),
    ],
)
def test_o_corpo_leva_detalhe_tipo_e_code(error: Exception, status: int, code: str) -> None:
    app = FastAPI()
    register_timeclock_error_handlers(app)

    @app.get("/x")
    def route() -> None:
        raise error

    response = TestClient(app).get("/x")

    assert response.status_code == status
    assert response.json() == {"detail": str(error), "type": "timeclock_error", "code": code}
