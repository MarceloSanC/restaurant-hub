"""Mapa exceção → status HTTP do BC inventory (ADR 3.9.0001), com as faixas de staff.

404: o recurso endereçado não existe. 409: conflito com o que está gravado. 413: o arquivo da
nota é grande demais. 422: o pedido viola uma regra por si só. **401 e 403 não aparecem**: são de
identity, com corpo constante (L-IG1).

O corpo é o de scheduling (ADR 4.5.0002): `{"detail", "type": "inventory_error", "code"}`, em
que `code` é o nome da classe em snake_case sem `Error`, e é por ele que o cliente decide.
Três recusas levam também o que as explica (`refusal_state`): duas da ficha técnica, e a da nota que
não dá entrada, com o motivo em `reason`.
"""

import re
from typing import Final

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from restaurant_hub.features.inventory.application.errors import (
    DuplicateIngredientNameError,
    EntryRequestReusedError,
    IngredientInRecipeError,
    IngredientInUseError,
    IngredientNotFoundError,
    InvalidStockRequestError,
    InventoryApplicationError,
    InvoiceAlreadyReceivedError,
    InvoiceItemsPendingError,
    InvoiceNotAcceptedError,
    InvoiceNotFoundError,
    InvoiceTooLargeError,
    ProductNotFoundError,
    RecipeVersionConflictError,
    SalesDayNotImportedError,
    StockEntryNotFoundError,
    UnitTimezoneUnavailableError,
    UnreadableInvoiceError,
)
from restaurant_hub.features.inventory.domain.exceptions.errors import (
    DuplicateRecipeIngredientError,
    EntryAlreadyReversedError,
    EntryBelongsToInvoiceError,
    EntryBelongsToSalesDayError,
    EntryNotReversibleError,
    EntryPrecedesCountError,
    InvalidConversionFactorError,
    InvalidEntryNoteError,
    InvalidIdentifierError,
    InvalidIngredientNameError,
    InvalidInvoiceError,
    InvalidQuantityError,
    InvalidRecipeVersionError,
    InvalidStockEntryError,
    InventoryError,
    InvoiceAlreadyReversedError,
    InvoicePrecedesCountError,
)

type InventoryFailure = InventoryError | InventoryApplicationError

HTTP_NOT_FOUND: Final = 404
HTTP_CONFLICT: Final = 409
HTTP_CONTENT_TOO_LARGE: Final = 413
HTTP_UNPROCESSABLE: Final = 422

INVENTORY_ERROR_TYPE: Final = "inventory_error"

INVENTORY_ERROR_STATUS: Final[dict[type[InventoryFailure], int]] = {
    IngredientNotFoundError: HTTP_NOT_FOUND,
    StockEntryNotFoundError: HTTP_NOT_FOUND,
    DuplicateIngredientNameError: HTTP_CONFLICT,
    IngredientInUseError: HTTP_CONFLICT,
    EntryNotReversibleError: HTTP_CONFLICT,
    EntryAlreadyReversedError: HTTP_CONFLICT,
    EntryPrecedesCountError: HTTP_CONFLICT,
    InvalidIdentifierError: HTTP_UNPROCESSABLE,
    InvalidIngredientNameError: HTTP_UNPROCESSABLE,
    InvalidQuantityError: HTTP_UNPROCESSABLE,
    InvalidEntryNoteError: HTTP_UNPROCESSABLE,
    InvalidStockRequestError: HTTP_UNPROCESSABLE,
    # Entrada por totalidade: o lançamento é montado pelo domínio, não pelo cliente.
    InvalidStockEntryError: HTTP_UNPROCESSABLE,
    # Nota de compra (Stages 9.3 e 9.4).
    InvoiceTooLargeError: HTTP_CONTENT_TOO_LARGE,
    UnreadableInvoiceError: HTTP_UNPROCESSABLE,
    InvoiceNotAcceptedError: HTTP_UNPROCESSABLE,
    InvalidInvoiceError: HTTP_UNPROCESSABLE,
    InvalidConversionFactorError: HTTP_UNPROCESSABLE,
    InvoiceNotFoundError: HTTP_NOT_FOUND,
    InvoiceAlreadyReceivedError: HTTP_CONFLICT,
    InvoiceItemsPendingError: HTTP_CONFLICT,
    EntryBelongsToInvoiceError: HTTP_CONFLICT,
    InvoiceAlreadyReversedError: HTTP_CONFLICT,
    InvoicePrecedesCountError: HTTP_CONFLICT,
    # Stage 9.5 — ficha técnica.
    ProductNotFoundError: HTTP_NOT_FOUND,
    RecipeVersionConflictError: HTTP_CONFLICT,
    IngredientInRecipeError: HTTP_CONFLICT,
    DuplicateRecipeIngredientError: HTTP_UNPROCESSABLE,
    # Entrada por totalidade: a versão esperada negativa já para no schema.
    InvalidRecipeVersionError: HTTP_UNPROCESSABLE,
    # Stage 9.6 — baixa pela venda do dia.
    SalesDayNotImportedError: HTTP_NOT_FOUND,
    UnitTimezoneUnavailableError: HTTP_CONFLICT,
    EntryBelongsToSalesDayError: HTTP_CONFLICT,
    # Issue #426 — a chave do envio.
    EntryRequestReusedError: HTTP_CONFLICT,
}

_CAMEL_BOUNDARY: Final = re.compile(r"(?<!^)(?=[A-Z])")


def resolve_status(exc: InventoryFailure) -> int:
    """Status da exceção, pelo `__mro__`; a totalidade do mapa é cobrada por teste."""
    for exc_type in type(exc).__mro__:
        status = INVENTORY_ERROR_STATUS.get(exc_type)
        if status is not None:
            return status
    return HTTP_UNPROCESSABLE


def error_code(exc: BaseException) -> str:
    """O nome da classe em snake_case, sem o sufixo `Error`."""
    return _CAMEL_BOUNDARY.sub("_", type(exc).__name__.removesuffix("Error")).lower()


def refusal_state(exc: InventoryFailure) -> dict[str, object]:
    """O que o cliente precisa para sair da recusa, além do `code` (ADRs 9.3.0001 e 9.5.0001)."""
    if isinstance(exc, InvoiceNotAcceptedError):
        return {"reason": exc.reason.value}
    if isinstance(exc, RecipeVersionConflictError):
        return {"expected_version": exc.expected_version, "current_version": exc.current_version}
    if isinstance(exc, IngredientInRecipeError):
        return {
            "products": [
                {"product_id": p.product_id, "name": p.name, "active": p.active}
                for p in exc.products
            ]
        }
    return {}


def register_inventory_error_handlers(app: FastAPI) -> None:
    """Registra o handler único do BC sobre as duas raízes."""

    @app.exception_handler(InventoryApplicationError)
    @app.exception_handler(InventoryError)
    async def inventory_error_handler(request: Request, exc: InventoryFailure) -> JSONResponse:
        return JSONResponse(
            status_code=resolve_status(exc),
            content={
                "detail": str(exc),
                "type": INVENTORY_ERROR_TYPE,
                "code": error_code(exc),
                **refusal_state(exc),
            },
        )
