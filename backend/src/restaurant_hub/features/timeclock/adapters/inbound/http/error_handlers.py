"""Mapa exceção → status HTTP do BC timeclock (ADR 3.9.0001), com as faixas de staff.

404: o recurso endereçado não existe. 409: conflito com o que está gravado. 422: o pedido
viola uma regra por si só. **401 e 403 não aparecem**: são de identity, com corpo constante
(L-TG1).

**502 e 503 são do relógio** (ADR 7.5.0001): o pedido está certo e quem falhou foi o serviço do
fabricante. 503 quando ele não respondeu, e tentar mais tarde pode bastar; 502 quando respondeu
e a resposta não serve, inclusive a recusa da credencial, que só quem opera o servidor corrige.

O corpo é o de scheduling (ADR 4.5.0002): `{"detail", "type": "timeclock_error", "code"}`, em
que `code` é o nome da classe em snake_case sem `Error`, e é por ele que o cliente decide.
"""

import re
from typing import Final

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from restaurant_hub.features.timeclock.application.errors import (
    ClockPersonAlreadyLinkedError,
    ClockPersonLinkNotFoundError,
    ClockPersonNotFoundError,
    ClockSourceUnitMismatchError,
    EmployeeAlreadyLinkedError,
    InvalidAttendanceRequestError,
    LinkedEmployeeNotFoundError,
    TimeclockApplicationError,
    TimeRecordSourceCredentialsRefusedError,
    TimeRecordSourceError,
    TimeRecordSourceNotConfiguredError,
    TimeRecordSourceUnavailableError,
    TimeRecordSourceUnexpectedAnswerError,
    UnitTimezoneUnavailableError,
)
from restaurant_hub.features.timeclock.domain.exceptions.errors import (
    InvalidDayCutoffError,
    InvalidIdentifierError,
    InvalidPlannedShiftError,
    InvalidReconciliationInputError,
    InvalidTimeRecordError,
    InvalidToleranceConfigError,
    TimeclockError,
)

type TimeclockFailure = TimeclockError | TimeclockApplicationError

HTTP_NOT_FOUND: Final = 404
HTTP_CONFLICT: Final = 409
HTTP_UNPROCESSABLE: Final = 422
HTTP_BAD_GATEWAY: Final = 502
HTTP_SERVICE_UNAVAILABLE: Final = 503

TIMECLOCK_ERROR_TYPE: Final = "timeclock_error"

TIMECLOCK_ERROR_STATUS: Final[dict[type[TimeclockFailure], int]] = {
    TimeRecordSourceNotConfiguredError: HTTP_NOT_FOUND,
    ClockPersonNotFoundError: HTTP_NOT_FOUND,
    LinkedEmployeeNotFoundError: HTTP_NOT_FOUND,
    ClockPersonLinkNotFoundError: HTTP_NOT_FOUND,
    ClockPersonAlreadyLinkedError: HTTP_CONFLICT,
    EmployeeAlreadyLinkedError: HTTP_CONFLICT,
    ClockSourceUnitMismatchError: HTTP_CONFLICT,
    # O cadastro da unidade não serve para a conta; nada no pedido muda isso.
    UnitTimezoneUnavailableError: HTTP_CONFLICT,
    InvalidIdentifierError: HTTP_UNPROCESSABLE,
    InvalidAttendanceRequestError: HTTP_UNPROCESSABLE,
    InvalidToleranceConfigError: HTTP_UNPROCESSABLE,
    # Entradas por totalidade: quem monta estes valores é o servidor, não o cliente.
    InvalidTimeRecordError: HTTP_UNPROCESSABLE,
    InvalidPlannedShiftError: HTTP_UNPROCESSABLE,
    InvalidDayCutoffError: HTTP_UNPROCESSABLE,
    InvalidReconciliationInputError: HTTP_UNPROCESSABLE,
    # O relógio.
    TimeRecordSourceUnavailableError: HTTP_SERVICE_UNAVAILABLE,
    TimeRecordSourceCredentialsRefusedError: HTTP_BAD_GATEWAY,
    TimeRecordSourceUnexpectedAnswerError: HTTP_BAD_GATEWAY,
    TimeRecordSourceError: HTTP_BAD_GATEWAY,
}

_CAMEL_BOUNDARY: Final = re.compile(r"(?<!^)(?=[A-Z])")


def resolve_status(exc: TimeclockFailure) -> int:
    """Status da exceção, pelo `__mro__`; a totalidade do mapa é cobrada por teste."""
    for exc_type in type(exc).__mro__:
        status = TIMECLOCK_ERROR_STATUS.get(exc_type)
        if status is not None:
            return status
    return HTTP_UNPROCESSABLE


def error_code(exc: BaseException) -> str:
    """O nome da classe em snake_case, sem o sufixo `Error`."""
    return _CAMEL_BOUNDARY.sub("_", type(exc).__name__.removesuffix("Error")).lower()


def register_timeclock_error_handlers(app: FastAPI) -> None:
    """Registra o handler único do BC sobre as duas raízes."""

    @app.exception_handler(TimeclockApplicationError)
    @app.exception_handler(TimeclockError)
    async def timeclock_error_handler(request: Request, exc: TimeclockFailure) -> JSONResponse:
        return JSONResponse(
            status_code=resolve_status(exc),
            content={
                "detail": str(exc),
                "type": TIMECLOCK_ERROR_TYPE,
                "code": error_code(exc),
            },
        )
