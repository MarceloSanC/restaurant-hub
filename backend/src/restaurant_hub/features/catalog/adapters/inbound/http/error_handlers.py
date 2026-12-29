"""Mapa exceção → status HTTP do BC catalog.

Um handler só, registrado sobre as **duas** raízes do BC (ADR 3.9.0001 §4);
`tests/unit/test_status_map.py` cobra o registro e a totalidade do mapa. As faixas são as de
staff e scheduling: 404 para o recurso do path, 409 para conflito com estado gravado, 422 para
conteúdo inválido; e 502 e 503 para o PDV que não entregou (ADR 10.5.0001). **Sem 401 nem 403**:
são de identity, com corpo constante (L-CG1).

O corpo é `{"detail", "type": "catalog_error", "code", ...}`; `code` é o nome da classe em
snake_case sem `Error`. A recusa de versão traz `expected_version` e `current_version`.
"""

import re
from typing import Final

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from restaurant_hub.features.catalog.application.errors import (
    CatalogApplicationError,
    InvalidPosImportError,
    MenuItemVersionConflictError,
    PosCodeAlreadyUsedError,
    PosNotReadyError,
    PosUnavailableError,
    PosUnexpectedAnswerError,
    ProductAlreadyExistsError,
    ProductNotFoundError,
    ProductVersionConflictError,
)
from restaurant_hub.features.catalog.domain.exceptions.errors import (
    CatalogError,
    InvalidIdentifierError,
    InvalidMenuDescriptionError,
    InvalidMenuItemVersionError,
    InvalidMenuPositionError,
    InvalidPosCodeError,
    InvalidPriceError,
    InvalidProductGroupError,
    InvalidProductNameError,
    InvalidProductVersionError,
)

type CatalogFailure = CatalogError | CatalogApplicationError

HTTP_NOT_FOUND: Final = 404
HTTP_CONFLICT: Final = 409
HTTP_UNPROCESSABLE: Final = 422
HTTP_BAD_GATEWAY: Final = 502
HTTP_SERVICE_UNAVAILABLE: Final = 503

CATALOG_ERROR_TYPE: Final = "catalog_error"

CATALOG_ERROR_STATUS: Final[dict[type[CatalogFailure], int]] = {
    ProductNotFoundError: HTTP_NOT_FOUND,
    ProductVersionConflictError: HTTP_CONFLICT,
    ProductAlreadyExistsError: HTTP_CONFLICT,
    PosCodeAlreadyUsedError: HTTP_CONFLICT,
    MenuItemVersionConflictError: HTTP_CONFLICT,
    # Stage 10.5: o PDV do restaurante, consultado na prévia.
    PosNotReadyError: HTTP_CONFLICT,
    PosUnexpectedAnswerError: HTTP_BAD_GATEWAY,
    PosUnavailableError: HTTP_SERVICE_UNAVAILABLE,
    InvalidPosImportError: HTTP_UNPROCESSABLE,
    InvalidIdentifierError: HTTP_UNPROCESSABLE,
    InvalidProductNameError: HTTP_UNPROCESSABLE,
    InvalidProductGroupError: HTTP_UNPROCESSABLE,
    InvalidPosCodeError: HTTP_UNPROCESSABLE,
    InvalidProductVersionError: HTTP_UNPROCESSABLE,
    InvalidPriceError: HTTP_UNPROCESSABLE,
    InvalidMenuDescriptionError: HTTP_UNPROCESSABLE,
    InvalidMenuPositionError: HTTP_UNPROCESSABLE,
    InvalidMenuItemVersionError: HTTP_UNPROCESSABLE,
}

_CAMEL_BOUNDARY: Final = re.compile(r"(?<!^)(?=[A-Z])")


def resolve_status(exc: CatalogFailure) -> int:
    """Status da exceção, pelo `__mro__` (a totalidade continua exigindo entrada própria)."""
    for exc_type in type(exc).__mro__:
        status = CATALOG_ERROR_STATUS.get(exc_type)
        if status is not None:
            return status
    return HTTP_UNPROCESSABLE


def error_code(exc: BaseException) -> str:
    """O `code` do corpo: o nome da classe em snake_case, sem o sufixo `Error`."""
    return _CAMEL_BOUNDARY.sub("_", type(exc).__name__.removesuffix("Error")).lower()


def build_error_response(exc: CatalogFailure) -> JSONResponse:
    """A resposta do erro de catalog: status do mapa, discriminador, `code` e estado."""
    content: dict[str, object] = {
        "detail": str(exc),
        "type": CATALOG_ERROR_TYPE,
        "code": error_code(exc),
    }
    if isinstance(exc, ProductVersionConflictError | MenuItemVersionConflictError):
        content["expected_version"] = exc.expected_version
        content["current_version"] = exc.current_version
    return JSONResponse(status_code=resolve_status(exc), content=content)


def register_catalog_error_handlers(app: FastAPI) -> None:
    """Registra o handler único do BC sobre as **duas** raízes (ADR 3.9.0001 §4)."""

    @app.exception_handler(CatalogApplicationError)
    @app.exception_handler(CatalogError)
    async def catalog_error_handler(request: Request, exc: CatalogFailure) -> JSONResponse:
        return build_error_response(exc)
