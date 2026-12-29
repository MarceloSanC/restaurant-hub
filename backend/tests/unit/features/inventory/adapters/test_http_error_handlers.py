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
    IngredientInUseError,
    IngredientNotFoundError,
    InventoryApplicationError,
)
from restaurant_hub.features.inventory.domain.exceptions.errors import InventoryError

pytestmark = pytest.mark.unit

_FAIXAS = {
    404: {"ingredient_not_found", "stock_entry_not_found", "invoice_not_found"},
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
    ("erro", "status", "code"),
    [
        (IngredientNotFoundError("i1"), 404, "ingredient_not_found"),
        (IngredientInUseError("i1"), 409, "ingredient_in_use"),
    ],
)
def test_o_corpo_leva_detalhe_tipo_e_code(erro: Exception, status: int, code: str) -> None:
    app = FastAPI()
    register_inventory_error_handlers(app)

    @app.get("/x")
    def rota() -> None:
        raise erro

    resposta = TestClient(app).get("/x")

    assert resposta.status_code == status
    assert resposta.json() == {"detail": str(erro), "type": "inventory_error", "code": code}
