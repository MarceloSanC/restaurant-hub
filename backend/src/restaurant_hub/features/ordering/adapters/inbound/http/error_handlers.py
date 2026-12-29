"""Mapa exceção → status HTTP do BC ordering (ADR 3.9.0001), com as faixas dos outros BCs.

404: o recurso endereçado não existe. 409: conflito com o que está gravado. 422: o pedido viola
uma regra por si só. 429: passou do limite do minuto, com `Retry-After`. **401 e 403 não
aparecem**: são de identity, com corpo constante (L-OG1).

O corpo é o de scheduling (ADR 4.5.0002): `{"detail", "type": "ordering_error", "code"}`, em que
`code` é o nome da classe em snake_case sem `Error`, e é por ele que o cliente decide.

Toda recusa daqui sai com `no-store`: a URL da rota sem login é a mesma para toda mesa, e um 404
pode ser guardado em cache por conta própria (RFC 9110 §15.1).
"""

import re
from typing import Final

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from restaurant_hub.features.ordering.application.errors import (
    DiningTableNotFoundError,
    DuplicateTableNameError,
    OrderingApplicationError,
    OrderNotFoundError,
    OrderRequestReusedError,
    OrderVersionConflictError,
    ProductNotOnMenuError,
    ProductSoldOutError,
    TableAlreadyOpenError,
    TableNotAvailableError,
    TableOrderingPausedError,
    TableServiceNotFoundError,
    TillSubmissionConflictError,
    TillSubmissionNotFoundError,
    TooManyRequestsError,
)
from restaurant_hub.features.ordering.domain.exceptions.errors import (
    InactiveTableError,
    InvalidIdentifierError,
    InvalidOrderError,
    InvalidOrderItemError,
    InvalidPriceError,
    InvalidStatusTransitionError,
    InvalidTableCodeError,
    InvalidTableNameError,
    InvalidTableServiceError,
    InvalidTillSubmissionError,
    OrderingError,
    PendingOrdersError,
    TableOccupiedError,
    TableServiceClosedError,
    TillHoldRefusedError,
    TillResendRefusedError,
    TillTaskChangedError,
)

type OrderingFailure = OrderingError | OrderingApplicationError

HTTP_NOT_FOUND: Final = 404
HTTP_CONFLICT: Final = 409
HTTP_UNPROCESSABLE: Final = 422
HTTP_TOO_MANY_REQUESTS: Final = 429

ORDERING_ERROR_TYPE: Final = "ordering_error"

ORDERING_ERROR_STATUS: Final[dict[type[OrderingFailure], int]] = {
    DiningTableNotFoundError: HTTP_NOT_FOUND,
    TableServiceNotFoundError: HTTP_NOT_FOUND,
    OrderNotFoundError: HTTP_NOT_FOUND,
    DuplicateTableNameError: HTTP_CONFLICT,
    TableAlreadyOpenError: HTTP_CONFLICT,
    OrderVersionConflictError: HTTP_CONFLICT,
    InactiveTableError: HTTP_CONFLICT,
    TableOccupiedError: HTTP_CONFLICT,
    TableServiceClosedError: HTTP_CONFLICT,
    PendingOrdersError: HTTP_CONFLICT,
    InvalidStatusTransitionError: HTTP_CONFLICT,
    InvalidIdentifierError: HTTP_UNPROCESSABLE,
    InvalidTableNameError: HTTP_UNPROCESSABLE,
    InvalidPriceError: HTTP_UNPROCESSABLE,
    InvalidOrderItemError: HTTP_UNPROCESSABLE,
    InvalidOrderError: HTTP_UNPROCESSABLE,
    # Entradas por totalidade: o código é sorteado e o atendimento montado aqui, não pelo cliente.
    InvalidTableCodeError: HTTP_UNPROCESSABLE,
    InvalidTableServiceError: HTTP_UNPROCESSABLE,
    # Stage 11.4 — o cardápio e a rota sem login.
    TableNotAvailableError: HTTP_NOT_FOUND,
    TableOrderingPausedError: HTTP_CONFLICT,
    ProductNotOnMenuError: HTTP_CONFLICT,
    ProductSoldOutError: HTTP_CONFLICT,
    OrderRequestReusedError: HTTP_CONFLICT,
    TooManyRequestsError: HTTP_TOO_MANY_REQUESTS,
    # Stage 11.5 — o envio ao caixa. O inválido entra por totalidade: ele é montado aqui.
    TillSubmissionNotFoundError: HTTP_NOT_FOUND,
    TillSubmissionConflictError: HTTP_CONFLICT,
    TillTaskChangedError: HTTP_CONFLICT,
    TillHoldRefusedError: HTTP_CONFLICT,
    TillResendRefusedError: HTTP_CONFLICT,
    InvalidTillSubmissionError: HTTP_UNPROCESSABLE,
}

_CAMEL_BOUNDARY: Final = re.compile(r"(?<!^)(?=[A-Z])")


def resolve_status(exc: OrderingFailure) -> int:
    """Status da exceção, pelo `__mro__`; a totalidade do mapa é cobrada por teste."""
    for exc_type in type(exc).__mro__:
        status = ORDERING_ERROR_STATUS.get(exc_type)
        if status is not None:
            return status
    return HTTP_UNPROCESSABLE


def error_code(exc: BaseException) -> str:
    """O nome da classe em snake_case, sem o sufixo `Error`."""
    return _CAMEL_BOUNDARY.sub("_", type(exc).__name__.removesuffix("Error")).lower()


def register_ordering_error_handlers(app: FastAPI) -> None:
    """Registra o handler único do BC sobre as duas raízes."""

    @app.exception_handler(OrderingApplicationError)
    @app.exception_handler(OrderingError)
    async def ordering_error_handler(request: Request, exc: OrderingFailure) -> JSONResponse:
        headers = {"Cache-Control": "no-store"}
        if isinstance(exc, TooManyRequestsError):
            headers["Retry-After"] = str(exc.retry_after)
        return JSONResponse(
            status_code=resolve_status(exc),
            headers=headers,
            content={
                "detail": str(exc),
                "type": ORDERING_ERROR_TYPE,
                "code": error_code(exc),
            },
        )
