"""Mapa exceção → status HTTP do BC pos (ADR 3.9.0001), com as faixas dos outros BCs.

404: o recurso endereçado não existe. 413: o arquivo passa do tamanho aceito. 422: o pedido viola
uma regra por si só. **O PDV** (Stage 10.2, ADR 10.3.0002 §7): 409 quando alguém precisa corrigir a
ligação, 502 quando a resposta dele é torta, 503 quando esperar resolve; nunca 401 nem 403, que o
cliente leria como recusa do login dele. **401 e 403 não aparecem**: são de identity, com corpo
constante (L-PG1).

O corpo é o de scheduling (ADR 4.5.0002): `{"detail", "type": "pos_error", "code"}`. A recusa de
arquivo acrescenta `problems` (linha, coluna e motivo de cada defeito, até 50) e `problem_count`.
"""

import re
from dataclasses import asdict
from typing import Any, Final

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from restaurant_hub.features.pos.application.errors import (
    CredentialEncryptionNotConfiguredError,
    CredentialUnreadableError,
    InvalidSyncPeriodError,
    PosApplicationError,
    PosConnectionMissingError,
    SalesDayNotFoundError,
    SalesFeedBusyError,
    SalesFeedCredentialsRefusedError,
    SalesFeedError,
    SalesFeedShopNotFoundError,
    SalesFeedUnavailableError,
    SalesFeedUnexpectedAnswerError,
    SalesFileRejectedError,
    SalesFileTooLargeError,
    ShopAlreadyLinkedError,
    UnitNotLinkedError,
)
from restaurant_hub.features.pos.domain.exceptions.errors import (
    InvalidIdentifierError,
    InvalidPosCredentialsError,
    InvalidSalesDayError,
    InvalidSaleValueError,
    PosError,
)

type PosFailure = PosError | PosApplicationError

HTTP_NOT_FOUND: Final = 404
HTTP_CONFLICT: Final = 409
HTTP_CONTENT_TOO_LARGE: Final = 413
HTTP_UNPROCESSABLE: Final = 422
HTTP_BAD_GATEWAY: Final = 502
HTTP_UNAVAILABLE: Final = 503

POS_ERROR_TYPE: Final = "pos_error"

POS_ERROR_STATUS: Final[dict[type[PosFailure], int]] = {
    SalesDayNotFoundError: HTTP_NOT_FOUND,
    SalesFileTooLargeError: HTTP_CONTENT_TOO_LARGE,
    SalesFileRejectedError: HTTP_UNPROCESSABLE,
    InvalidIdentifierError: HTTP_UNPROCESSABLE,
    # Entradas por totalidade: a leitura do arquivo converte as duas em `SalesFileRejectedError`.
    InvalidSaleValueError: HTTP_UNPROCESSABLE,
    InvalidSalesDayError: HTTP_UNPROCESSABLE,
    # O PDV (Stage 10.2). A raiz da família só responde por um erro novo ainda não classificado.
    InvalidPosCredentialsError: HTTP_UNPROCESSABLE,
    SalesFeedError: HTTP_BAD_GATEWAY,
    SalesFeedCredentialsRefusedError: HTTP_CONFLICT,
    SalesFeedShopNotFoundError: HTTP_CONFLICT,
    SalesFeedBusyError: HTTP_UNAVAILABLE,
    SalesFeedUnavailableError: HTTP_UNAVAILABLE,
    SalesFeedUnexpectedAnswerError: HTTP_BAD_GATEWAY,
    # A ligação com o PDV (Stage 10.3).
    InvalidSyncPeriodError: HTTP_UNPROCESSABLE,
    PosConnectionMissingError: HTTP_CONFLICT,
    UnitNotLinkedError: HTTP_CONFLICT,
    ShopAlreadyLinkedError: HTTP_CONFLICT,
    CredentialUnreadableError: HTTP_CONFLICT,
    CredentialEncryptionNotConfiguredError: HTTP_UNAVAILABLE,
}

_CAMEL_BOUNDARY: Final = re.compile(r"(?<!^)(?=[A-Z])")


def resolve_status(exc: PosFailure) -> int:
    """Status da exceção, pelo `__mro__`; a totalidade do mapa é cobrada por teste."""
    for exc_type in type(exc).__mro__:
        status = POS_ERROR_STATUS.get(exc_type)
        if status is not None:
            return status
    return HTTP_UNPROCESSABLE


def error_code(exc: BaseException) -> str:
    """O nome da classe em snake_case, sem o sufixo `Error`."""
    return _CAMEL_BOUNDARY.sub("_", type(exc).__name__.removesuffix("Error")).lower()


def error_body(exc: PosFailure) -> dict[str, Any]:
    """O corpo da recusa."""
    body: dict[str, Any] = {
        "detail": str(exc),
        "type": POS_ERROR_TYPE,
        "code": error_code(exc),
    }
    if isinstance(exc, SalesFileRejectedError):
        body["problems"] = [asdict(problem) for problem in exc.problems]
        body["problem_count"] = exc.problem_count
    return body


def register_pos_error_handlers(app: FastAPI) -> None:
    """Registra o handler único do BC sobre as duas raízes."""

    @app.exception_handler(PosApplicationError)
    @app.exception_handler(PosError)
    async def pos_error_handler(request: Request, exc: PosFailure) -> JSONResponse:
        return JSONResponse(status_code=resolve_status(exc), content=error_body(exc))
