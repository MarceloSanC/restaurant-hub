"""O mapa exceção → status de inventory, transcrito, e o corpo da recusa."""

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from restaurant_hub.features.inventory.adapters.inbound.http.error_handlers import (
    INVENTORY_ERROR_STATUS,
    error_code,
    register_inventory_error_handlers,
    resolve_status,
)
from restaurant_hub.features.inventory.application.errors import (
    IngredientInRecipeError,
    IngredientInUseError,
    IngredientNotFoundError,
    InventoryApplicationError,
    InvoiceNotAcceptedError,
    InvoiceRefusal,
    RecipeVersionConflictError,
)
from restaurant_hub.features.inventory.application.ports.out.product_read_port import ProductRecord
from restaurant_hub.features.inventory.domain.exceptions.errors import InventoryError
from restaurant_hub.features.inventory.domain.value_objects.identifiers import ProductId

pytestmark = pytest.mark.unit

_P1 = ProductId("p1")

_FAIXAS = {
    404: {
        "ingredient_not_found",
        "stock_entry_not_found",
        "invoice_not_found",
        "product_not_found",
        "sales_day_not_imported",
    },
    409: {
        "duplicate_ingredient_name",
        "ingredient_in_use",
        "entry_not_reversible",
        "entry_already_reversed",
        "entry_precedes_count",
        "entry_belongs_to_invoice",
        "invoice_already_received",
        "invoice_items_pending",
        "invoice_already_reversed",
        "invoice_precedes_count",
        "recipe_version_conflict",
        "ingredient_in_recipe",
        "entry_belongs_to_sales_day",
        "unit_timezone_unavailable",
        "entry_request_reused",
    },
    413: {"invoice_too_large"},
    422: {
        "invalid_identifier",
        "invalid_ingredient_name",
        "invalid_quantity",
        "invalid_entry_note",
        "invalid_stock_request",
        "invalid_stock_entry",
        "unreadable_invoice",
        "invoice_not_accepted",
        "invalid_invoice",
        "invalid_conversion_factor",
        "duplicate_recipe_ingredient",
        "invalid_recipe_version",
    },
}


def test_a_faixa_e_o_code_de_cada_erro() -> None:
    lidas: dict[int, set[str]] = {}
    for tipo, status in INVENTORY_ERROR_STATUS.items():
        lidas.setdefault(status, set()).add(error_code(tipo.__new__(tipo)))

    assert lidas == _FAIXAS


def test_a_subclasse_herda_a_faixa_e_a_raiz_nunca_e_500() -> None:
    class Especial(IngredientInUseError):
        pass

    assert resolve_status(Especial("i1")) == 409  # noqa: PLR2004
    assert resolve_status(InventoryError("x")) == 422  # noqa: PLR2004
    assert resolve_status(InventoryApplicationError("x")) == 422  # noqa: PLR2004


@pytest.mark.parametrize(
    ("erro", "status", "code", "estado"),
    [
        (IngredientNotFoundError("i1"), 404, "ingredient_not_found", {}),
        (IngredientInUseError("i1"), 409, "ingredient_in_use", {}),
        (
            InvoiceNotAcceptedError(InvoiceRefusal.CANCELED, "cancelada"),
            422,
            "invoice_not_accepted",
            {"reason": "canceled"},
        ),
        (
            RecipeVersionConflictError(1, 3),
            409,
            "recipe_version_conflict",
            {"expected_version": 1, "current_version": 3},
        ),
        (
            IngredientInRecipeError(
                "i1", frozenset({_P1}), (ProductRecord(_P1, "Moqueca", active=False),)
            ),
            409,
            "ingredient_in_recipe",
            {"products": [{"product_id": "p1", "name": "Moqueca", "active": False}]},
        ),
    ],
)
def test_o_corpo_leva_detalhe_tipo_code_e_estado(
    erro: Exception, status: int, code: str, estado: dict[str, object]
) -> None:
    app = FastAPI()
    register_inventory_error_handlers(app)

    @app.get("/x")
    def rota() -> None:
        raise erro

    resposta = TestClient(app).get("/x")

    assert resposta.status_code == status
    assert resposta.json() == {
        "detail": str(erro),
        "type": "inventory_error",
        "code": code,
        **estado,
    }
