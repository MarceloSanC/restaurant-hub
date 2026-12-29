"""Rotas da nota de compra (Stage 9.4), num router próprio, montado ao lado do de `router.py`.

O caminho da tela: `POST …/invoices/preview` mostra a nota e o que falta decidir; `PUT
…/supplier-items` liga o item a um insumo, e `PUT …/supplier-items/not-stock` marca o que não é
estoque; as duas escolhas ficam para a próxima nota; `POST …/invoices` dá entrada na nota inteira.
O arquivo é enviado de novo na entrada: nada fica guardado entre um pedido e outro (ADR 9.4.0001
§1).
"""

from typing import Annotated, Any, Final

from fastapi import APIRouter, Depends, status

from restaurant_hub.features.inventory.adapters.inbound.http.dependencies import (
    CurrentActor,
    InventoryAccessGuard,
    not_wired,
    validate_identifier,
)
from restaurant_hub.features.inventory.adapters.inbound.http.invoice_schemas import (
    InvoicePreviewResponse,
    LinkSupplierItemRequest,
    ListedInvoiceResponse,
    NotStockResponse,
    ReceivedInvoiceResponse,
    ReverseInvoiceRequest,
    SetNotStockRequest,
    SupplierItemLinkResponse,
    invoice_content,
)
from restaurant_hub.features.inventory.adapters.inbound.http.schemas import to_factor
from restaurant_hub.features.inventory.application.dtos.invoice_commands import (
    LinkSupplierItemCommand,
    ReceiveInvoiceCommand,
    ReverseInvoiceCommand,
    SetNotStockCommand,
)
from restaurant_hub.features.inventory.application.dtos.invoice_queries import (
    ListInvoicesQuery,
    PreviewInvoiceQuery,
)
from restaurant_hub.features.inventory.application.ports.out.access_guard import (
    PERMISSION_MANAGE_STOCK,
)
from restaurant_hub.features.inventory.application.use_cases.link_supplier_item import (
    LinkSupplierItemUseCase,
)
from restaurant_hub.features.inventory.application.use_cases.list_invoices import (
    ListInvoicesUseCase,
)
from restaurant_hub.features.inventory.application.use_cases.preview_invoice import (
    PreviewInvoiceUseCase,
)
from restaurant_hub.features.inventory.application.use_cases.receive_invoice import (
    ReceiveInvoiceUseCase,
)
from restaurant_hub.features.inventory.application.use_cases.reverse_invoice import (
    ReverseInvoiceUseCase,
)
from restaurant_hub.features.inventory.application.use_cases.set_not_stock import (
    SetNotStockUseCase,
)
from restaurant_hub.features.inventory.domain.value_objects.identifiers import IngredientId, UnitId
from restaurant_hub.features.inventory.domain.value_objects.invoice_origin import InvoiceId

router = APIRouter()

_UNIT: Final = "unidade"
_INGREDIENT: Final = "insumo"
_INVOICE: Final = "nota"

# O corpo é lido como fluxo, e o FastAPI não teria como descrevê-lo sozinho.
_XML_BODY: Final[dict[str, Any]] = {
    "requestBody": {
        "required": True,
        "content": {"application/xml": {"schema": {"type": "string", "format": "binary"}}},
    }
}

InvoiceContent = Annotated[bytes, Depends(invoice_content)]


def _get_link_supplier_item() -> LinkSupplierItemUseCase:
    not_wired("inventory_link_supplier_item")


def _get_list_invoices() -> ListInvoicesUseCase:
    not_wired("inventory_list_invoices")


def _get_preview_invoice() -> PreviewInvoiceUseCase:
    not_wired("inventory_preview_invoice")


def _get_receive_invoice() -> ReceiveInvoiceUseCase:
    not_wired("inventory_receive_invoice")


def _get_reverse_invoice() -> ReverseInvoiceUseCase:
    not_wired("inventory_reverse_invoice")


def _get_set_not_stock() -> SetNotStockUseCase:
    not_wired("inventory_set_not_stock")


@router.post(
    "/units/{unit_id}/invoices/preview",
    response_model=InvoicePreviewResponse,
    openapi_extra=_XML_BODY,
)
def preview_invoice(
    unit_id: str,
    actor: CurrentActor,
    guard: InventoryAccessGuard,
    content: InvoiceContent,
    use_case: Annotated[PreviewInvoiceUseCase, Depends(_get_preview_invoice)],
) -> InvoicePreviewResponse:
    """Lê o XML da NF-e e mostra o que entraria e o que falta ligar; não grava nada."""
    unit = validate_identifier(unit_id, entity=_UNIT)
    scope = guard.authorize(actor, PERMISSION_MANAGE_STOCK, unit_id=unit)
    result = use_case.execute(
        PreviewInvoiceQuery(
            actor=actor, tenant_id=scope.tenant_id, unit_id=UnitId(unit), content=content
        )
    )
    return InvoicePreviewResponse.from_result(result)


@router.post(
    "/units/{unit_id}/invoices",
    response_model=ReceivedInvoiceResponse,
    status_code=status.HTTP_201_CREATED,
    openapi_extra=_XML_BODY,
)
def receive_invoice(
    unit_id: str,
    actor: CurrentActor,
    guard: InventoryAccessGuard,
    content: InvoiceContent,
    use_case: Annotated[ReceiveInvoiceUseCase, Depends(_get_receive_invoice)],
) -> ReceivedInvoiceResponse:
    """Dá entrada na nota inteira; com item pendente, ou nota repetida, 409 e nada entra."""
    unit = validate_identifier(unit_id, entity=_UNIT)
    scope = guard.authorize(actor, PERMISSION_MANAGE_STOCK, unit_id=unit)
    result = use_case.execute(
        ReceiveInvoiceCommand(
            actor=actor, tenant_id=scope.tenant_id, unit_id=UnitId(unit), content=content
        )
    )
    return ReceivedInvoiceResponse.from_result(result)


@router.get("/units/{unit_id}/invoices", response_model=list[ListedInvoiceResponse])
def list_invoices(  # noqa: PLR0913 — unidade + página (2) + ator, guard e use case
    unit_id: str,
    actor: CurrentActor,
    guard: InventoryAccessGuard,
    use_case: Annotated[ListInvoicesUseCase, Depends(_get_list_invoices)],
    before: str | None = None,
    limit: int = 50,
) -> list[ListedInvoiceResponse]:
    """As notas da unidade, da mais recente; `before` é a última nota da página anterior."""
    unit = validate_identifier(unit_id, entity=_UNIT)
    cursor = None if before is None else InvoiceId(validate_identifier(before, entity=_INVOICE))
    scope = guard.authorize(actor, PERMISSION_MANAGE_STOCK, unit_id=unit)
    result = use_case.execute(
        ListInvoicesQuery(
            actor=actor,
            tenant_id=scope.tenant_id,
            unit_id=UnitId(unit),
            before=cursor,
            limit=limit,
        )
    )
    return [ListedInvoiceResponse.from_result(invoice) for invoice in result]


@router.post(
    "/units/{unit_id}/invoices/{invoice_id}/reversals",
    response_model=ReceivedInvoiceResponse,
    status_code=status.HTTP_201_CREATED,
)
def reverse_invoice(  # noqa: PLR0913 — endereço (2) + corpo + ator, guard e use case
    unit_id: str,
    invoice_id: str,
    payload: ReverseInvoiceRequest,
    actor: CurrentActor,
    guard: InventoryAccessGuard,
    use_case: Annotated[ReverseInvoiceUseCase, Depends(_get_reverse_invoice)],
) -> ReceivedInvoiceResponse:
    """Estorna a nota inteira; com contagem de um insumo dela depois da entrada, 409."""
    unit = validate_identifier(unit_id, entity=_UNIT)
    invoice = validate_identifier(invoice_id, entity=_INVOICE)
    scope = guard.authorize(actor, PERMISSION_MANAGE_STOCK, unit_id=unit)
    result = use_case.execute(
        ReverseInvoiceCommand(
            actor=actor,
            tenant_id=scope.tenant_id,
            unit_id=UnitId(unit),
            invoice_id=InvoiceId(invoice),
            note=payload.note,
        )
    )
    return ReceivedInvoiceResponse.from_result(result)


@router.put("/units/{unit_id}/supplier-items", response_model=SupplierItemLinkResponse)
def link_supplier_item(
    unit_id: str,
    payload: LinkSupplierItemRequest,
    actor: CurrentActor,
    guard: InventoryAccessGuard,
    use_case: Annotated[LinkSupplierItemUseCase, Depends(_get_link_supplier_item)],
) -> SupplierItemLinkResponse:
    """Liga o item do fornecedor a um insumo; a ligação ou a marca anterior dele é substituída."""
    unit = validate_identifier(unit_id, entity=_UNIT)
    ingredient = validate_identifier(payload.ingredient_id, entity=_INGREDIENT)
    scope = guard.authorize(actor, PERMISSION_MANAGE_STOCK, unit_id=unit)
    result = use_case.execute(
        LinkSupplierItemCommand(
            actor=actor,
            tenant_id=scope.tenant_id,
            unit_id=UnitId(unit),
            supplier_tax_id=payload.supplier_tax_id,
            item_code=payload.item_code,
            item_unit=payload.item_unit,
            ingredient_id=IngredientId(ingredient),
            factor=to_factor(payload.factor),
        )
    )
    return SupplierItemLinkResponse.from_result(result)


@router.put("/units/{unit_id}/supplier-items/not-stock", response_model=NotStockResponse)
def set_not_stock(
    unit_id: str,
    payload: SetNotStockRequest,
    actor: CurrentActor,
    guard: InventoryAccessGuard,
    use_case: Annotated[SetNotStockUseCase, Depends(_get_set_not_stock)],
) -> NotStockResponse:
    """Marca o item do fornecedor como "não é estoque", no lugar da ligação, ou desfaz a marca."""
    unit = validate_identifier(unit_id, entity=_UNIT)
    scope = guard.authorize(actor, PERMISSION_MANAGE_STOCK, unit_id=unit)
    result = use_case.execute(
        SetNotStockCommand(
            actor=actor,
            tenant_id=scope.tenant_id,
            unit_id=UnitId(unit),
            supplier_tax_id=payload.supplier_tax_id,
            item_code=payload.item_code,
            item_unit=payload.item_unit,
            not_stock=payload.not_stock,
        )
    )
    return NotStockResponse.from_result(result)
