"""Mapa exceção → status HTTP do BC hub (ADR 3.9.0001).

Só 422: o pedido está errado por si só. **401 e 403 não aparecem**: são de identity, com corpo
constante (L-HG1). O que falha num vizinho sai pelo mapa dele.

O corpo é `{"detail", "type": "hub_error", "code"}`, em que `code` é o nome da classe em
snake_case sem `Error`, e é por ele que o cliente decide (ADR 4.5.0002).
"""

import re
from typing import Final

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from restaurant_hub.features.hub.domain.exceptions.errors import (
    HubError,
    InvalidHubPeriodError,
    InvalidIdentifierError,
)

HTTP_UNPROCESSABLE: Final = 422

HUB_ERROR_TYPE: Final = "hub_error"

HUB_ERROR_STATUS: Final[dict[type[HubError], int]] = {
    InvalidHubPeriodError: HTTP_UNPROCESSABLE,
    InvalidIdentifierError: HTTP_UNPROCESSABLE,
}

_CAMEL_BOUNDARY: Final = re.compile(r"(?<!^)(?=[A-Z])")


def resolve_status(exc: HubError) -> int:
    """Status da exceção, pelo `__mro__`; a totalidade do mapa é cobrada por teste."""
    for exc_type in type(exc).__mro__:
        status = HUB_ERROR_STATUS.get(exc_type)
        if status is not None:
            return status
    return HTTP_UNPROCESSABLE


def error_code(exc: BaseException) -> str:
    """O nome da classe em snake_case, sem o sufixo `Error`."""
    return _CAMEL_BOUNDARY.sub("_", type(exc).__name__.removesuffix("Error")).lower()


def register_hub_error_handlers(app: FastAPI) -> None:
    """Registra o handler único do BC sobre a raiz dele."""

    @app.exception_handler(HubError)
    async def hub_error_handler(request: Request, exc: HubError) -> JSONResponse:
        return JSONResponse(
            status_code=resolve_status(exc),
            content={
                "detail": str(exc),
                "type": HUB_ERROR_TYPE,
                "code": error_code(exc),
            },
        )
