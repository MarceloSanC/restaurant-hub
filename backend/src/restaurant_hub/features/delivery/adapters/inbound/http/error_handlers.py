"""Mapa exceção → status HTTP do BC delivery (ADR 3.9.0001), com as faixas de staff.

404: o recurso endereçado não existe na unidade. 409: conflito com o que está gravado. 422: o
pedido viola uma regra por si só. 429: passou do limite do minuto, com `Retry-After`. 502 e 503:
o PDV não entregou (ADR 12.5.0001). **401 e 403 não aparecem**: são de identity, com corpo
constante (L-DG1).

O corpo é `{"detail", "type": "delivery_error", "code"}`, em que `code` é o nome da classe em
snake_case sem `Error`, e é por ele que o cliente decide (ADR 4.5.0002). Nenhum `detail` leva dado
do cliente da entrega (ADR 12.1.0002).

Toda recusa daqui sai com `no-store`: a URL das rotas sem login é a mesma para toda saída, e um 404
pode ser guardado em cache por conta própria (RFC 9110 §15.1).
"""

import re
from typing import Final

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from restaurant_hub.features.delivery.application.errors import (
    CourierLinkNotAvailableError,
    CourierNotFoundError,
    CourierRequestReusedError,
    CourierVersionConflictError,
    DeliveryApplicationError,
    DeliveryInOpenRunError,
    DeliveryNotFoundError,
    DeliveryRequestReusedError,
    DeliveryVersionConflictError,
    InvalidDeliveryDayError,
    InvalidImportDayError,
    PosKeysNeededError,
    PosShopNeededError,
    PosUnavailableError,
    PosUnexpectedAnswerError,
    RunNotFoundError,
    RunVersionConflictError,
    TooManyRequestsError,
    UnitTimezoneUnavailableError,
)
from restaurant_hub.features.delivery.domain.exceptions.errors import (
    CustomerDataErasedError,
    DeliveryAlreadyFinishedError,
    DeliveryError,
    DeliveryNotInRunError,
    EmptyRunError,
    InactiveCourierError,
    InvalidAmountDueError,
    InvalidCourierNameError,
    InvalidCustomerError,
    InvalidDeliveryNoteError,
    InvalidDeliveryRecordError,
    InvalidDeliveryTransitionError,
    InvalidIdentifierError,
    InvalidPhoneError,
    InvalidRunStatusError,
    InvalidRunStopsError,
    RunAlreadyClosedError,
    StopAlreadySettledError,
)

type DeliveryFailure = DeliveryError | DeliveryApplicationError

HTTP_NOT_FOUND: Final = 404
HTTP_CONFLICT: Final = 409
HTTP_UNPROCESSABLE: Final = 422
HTTP_TOO_MANY_REQUESTS: Final = 429
HTTP_BAD_GATEWAY: Final = 502
HTTP_SERVICE_UNAVAILABLE: Final = 503

DELIVERY_ERROR_TYPE: Final = "delivery_error"

DELIVERY_ERROR_STATUS: Final[dict[type[DeliveryFailure], int]] = {
    CourierNotFoundError: HTTP_NOT_FOUND,
    DeliveryNotFoundError: HTTP_NOT_FOUND,
    CourierVersionConflictError: HTTP_CONFLICT,
    DeliveryVersionConflictError: HTTP_CONFLICT,
    InvalidDeliveryTransitionError: HTTP_CONFLICT,
    DeliveryAlreadyFinishedError: HTTP_CONFLICT,
    InactiveCourierError: HTTP_CONFLICT,
    UnitTimezoneUnavailableError: HTTP_CONFLICT,
    InvalidIdentifierError: HTTP_UNPROCESSABLE,
    InvalidCourierNameError: HTTP_UNPROCESSABLE,
    InvalidPhoneError: HTTP_UNPROCESSABLE,
    InvalidCustomerError: HTTP_UNPROCESSABLE,
    InvalidAmountDueError: HTTP_UNPROCESSABLE,
    InvalidDeliveryNoteError: HTTP_UNPROCESSABLE,
    InvalidDeliveryDayError: HTTP_UNPROCESSABLE,
    # Entrada por totalidade: a entrega é montada pelo domínio, não pelo cliente da API.
    InvalidDeliveryRecordError: HTTP_UNPROCESSABLE,
    # Stage 12.3 — a saída.
    RunNotFoundError: HTTP_NOT_FOUND,
    DeliveryNotInRunError: HTTP_NOT_FOUND,
    RunVersionConflictError: HTTP_CONFLICT,
    DeliveryInOpenRunError: HTTP_CONFLICT,
    InvalidRunStatusError: HTTP_CONFLICT,
    StopAlreadySettledError: HTTP_CONFLICT,
    EmptyRunError: HTTP_CONFLICT,
    CustomerDataErasedError: HTTP_CONFLICT,
    InvalidRunStopsError: HTTP_UNPROCESSABLE,
    # Stage 12.4 — o link do entregador.
    RunAlreadyClosedError: HTTP_CONFLICT,
    CourierLinkNotAvailableError: HTTP_NOT_FOUND,
    TooManyRequestsError: HTTP_TOO_MANY_REQUESTS,
    # Stage 12.5 — o PDV, com as faixas do ADR 10.3.0002 §7.
    InvalidImportDayError: HTTP_UNPROCESSABLE,
    PosKeysNeededError: HTTP_CONFLICT,
    PosShopNeededError: HTTP_CONFLICT,
    PosUnexpectedAnswerError: HTTP_BAD_GATEWAY,
    PosUnavailableError: HTTP_SERVICE_UNAVAILABLE,
    # Issue #437 — a chave do envio.
    CourierRequestReusedError: HTTP_CONFLICT,
    DeliveryRequestReusedError: HTTP_CONFLICT,
}

_CAMEL_BOUNDARY: Final = re.compile(r"(?<!^)(?=[A-Z])")


def resolve_status(exc: DeliveryFailure) -> int:
    """Status da exceção, pelo `__mro__`; a totalidade do mapa é cobrada por teste."""
    for exc_type in type(exc).__mro__:
        status = DELIVERY_ERROR_STATUS.get(exc_type)
        if status is not None:
            return status
    return HTTP_UNPROCESSABLE


def error_code(exc: BaseException) -> str:
    """O nome da classe em snake_case, sem o sufixo `Error`."""
    return _CAMEL_BOUNDARY.sub("_", type(exc).__name__.removesuffix("Error")).lower()


def register_delivery_error_handlers(app: FastAPI) -> None:
    """Registra o handler único do BC sobre as duas raízes."""

    @app.exception_handler(DeliveryApplicationError)
    @app.exception_handler(DeliveryError)
    async def delivery_error_handler(request: Request, exc: DeliveryFailure) -> JSONResponse:
        headers = {"Cache-Control": "no-store"}
        if isinstance(exc, TooManyRequestsError):
            headers["Retry-After"] = str(exc.retry_after)
        return JSONResponse(
            status_code=resolve_status(exc),
            headers=headers,
            content={
                "detail": str(exc),
                "type": DELIVERY_ERROR_TYPE,
                "code": error_code(exc),
            },
        )
