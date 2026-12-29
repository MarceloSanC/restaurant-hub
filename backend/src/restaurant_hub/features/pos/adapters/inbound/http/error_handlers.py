"""Mapa exceção → status HTTP do BC pos (ADR 3.9.0001), com as faixas dos outros BCs.

404: o recurso endereçado não existe. 413: o arquivo passa do tamanho aceito. 422: o pedido viola
uma regra por si só. **401 e 403 não aparecem**: são de identity, com corpo constante (L-PG1).

O corpo é o de scheduling (ADR 4.5.0002): `{"detail", "type": "pos_error", "code"}`. A recusa de
arquivo acrescenta `problems` (linha, coluna e motivo de cada defeito, até 50) e `problem_count`.
"""

import re
from dataclasses import asdict
from typing import Any, Final

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from restaurant_hub.features.pos.application.errors import (
    PosApplicationError,
    SalesDayNotFoundError,
    SalesFileRejectedError,
    SalesFileTooLargeError,
)
from restaurant_hub.features.pos.domain.exceptions.errors import (
    InvalidIdentifierError,
    InvalidSalesDayError,
    InvalidSaleValueError,
    PosError,
)

type PosFailure = PosError | PosApplicationError

HTTP_NOT_FOUND: Final = 404
HTTP_CONTENT_TOO_LARGE: Final = 413
HTTP_UNPROCESSABLE: Final = 422

POS_ERROR_TYPE: Final = "pos_error"

POS_ERROR_STATUS: Final[dict[type[PosFailure], int]] = {
    SalesDayNotFoundError: HTTP_NOT_FOUND,
    SalesFileTooLargeError: HTTP_CONTENT_TOO_LARGE,
    SalesFileRejectedError: HTTP_UNPROCESSABLE,
    InvalidIdentifierError: HTTP_UNPROCESSABLE,
    # Entradas por totalidade: a leitura do arquivo converte as duas em `SalesFileRejectedError`.
    InvalidSaleValueError: HTTP_UNPROCESSABLE,
    InvalidSalesDayError: HTTP_UNPROCESSABLE,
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
