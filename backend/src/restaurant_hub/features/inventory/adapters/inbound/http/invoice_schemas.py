"""Schemas da nota de compra e a leitura do corpo da requisição — BC inventory (Stage 9.4).

O arquivo da nota é o **corpo inteiro** da requisição, e não um formulário: é um arquivo só, e
assim o limite de tamanho vale enquanto ele chega, sem arquivo temporário nem dependência nova.
Quantidade, fator e valor viajam como texto (`schemas.py`).
"""

from datetime import datetime

from fastapi import Request
from pydantic import BaseModel

from restaurant_hub.features.inventory.adapters.inbound.http.dependencies import CurrentActor
from restaurant_hub.features.inventory.adapters.inbound.http.schemas import (
    IngredientResponse,
    StrictRequest,
)
from restaurant_hub.features.inventory.application.dtos.invoice_results import (
    InvoiceItemPreviewResult,
    InvoicePreviewResult,
    ReceivedInvoiceResult,
    SupplierItemLinkResult,
)
from restaurant_hub.features.inventory.application.errors import InvoiceTooLargeError
from restaurant_hub.features.inventory.application.ports.out.invoice_reader import (
    MAX_INVOICE_BYTES,
)


async def invoice_content(request: Request, _actor: CurrentActor) -> bytes:
    """O corpo da requisição, lido só até o limite e só de quem se autenticou.

    Raises:
        InvoiceTooLargeError: o corpo passa de `MAX_INVOICE_BYTES` (413); o resto não é lido.
    """
    content = bytearray()
    async for chunk in request.stream():
        content += chunk
        if len(content) > MAX_INVOICE_BYTES:
            raise InvoiceTooLargeError(MAX_INVOICE_BYTES)
    return bytes(content)


class LinkSupplierItemRequest(StrictRequest):
    """Ligação de um item da nota a um insumo; os três primeiros vêm da prévia, sem mudança."""

    supplier_tax_id: str
    item_code: str
    item_unit: str
    ingredient_id: str
    factor: str


class ReverseInvoiceRequest(StrictRequest):
    """Estorno da nota inteira."""

    note: str | None = None


class SupplierItemLinkResponse(BaseModel):
    """A ligação gravada."""

    supplier_tax_id: str
    item_code: str
    item_unit: str
    ingredient: IngredientResponse
    factor: str

    @classmethod
    def from_result(cls, result: SupplierItemLinkResult) -> "SupplierItemLinkResponse":
        """Result → resposta."""
        return cls(
            supplier_tax_id=result.supplier_tax_id,
            item_code=result.item_code,
            item_unit=result.item_unit,
            ingredient=IngredientResponse.from_result(result.ingredient),
            factor=str(result.factor),
        )


class InvoiceItemPreviewResponse(BaseModel):
    """Um item da nota; `pending` diz que falta ligá-lo, ou ligá-lo com um fator que sirva."""

    item_number: int
    item_code: str
    description: str
    item_unit: str
    sold_quantity: str
    total: str
    ingredient: IngredientResponse | None
    factor: str | None
    quantity: str | None
    pending: bool

    @classmethod
    def from_result(cls, result: InvoiceItemPreviewResult) -> "InvoiceItemPreviewResponse":
        """Result → resposta."""
        ingredient = result.ingredient
        return cls(
            item_number=result.item_number,
            item_code=result.item_code,
            description=result.description,
            item_unit=result.item_unit,
            sold_quantity=str(result.sold_quantity),
            total=str(result.total),
            ingredient=None if ingredient is None else IngredientResponse.from_result(ingredient),
            factor=None if result.factor is None else str(result.factor),
            quantity=None if result.quantity is None else str(result.quantity),
            pending=result.pending,
        )


class InvoicePreviewResponse(BaseModel):
    """A nota lida, sem nada gravado."""

    access_key: str
    series: int
    number: int
    supplier_tax_id: str
    supplier_name: str
    issued_at: datetime
    already_received: bool
    items: list[InvoiceItemPreviewResponse]

    @classmethod
    def from_result(cls, result: InvoicePreviewResult) -> "InvoicePreviewResponse":
        """Result → resposta."""
        return cls(
            access_key=result.access_key,
            series=result.series,
            number=result.number,
            supplier_tax_id=result.supplier_tax_id,
            supplier_name=result.supplier_name,
            issued_at=result.issued_at,
            already_received=result.already_received,
            items=[InvoiceItemPreviewResponse.from_result(item) for item in result.items],
        )


class ReceivedInvoiceResponse(BaseModel):
    """Uma nota no estoque da unidade; estornada, traz quem estornou e quando."""

    invoice_id: str
    access_key: str
    series: int
    number: int
    supplier_tax_id: str
    supplier_name: str
    issued_at: datetime
    received_by: str
    received_at: datetime
    reversed_by: str | None
    reversed_at: datetime | None

    @classmethod
    def from_result(cls, result: ReceivedInvoiceResult) -> "ReceivedInvoiceResponse":
        """Result → resposta."""
        return cls(
            invoice_id=result.invoice_id,
            access_key=result.access_key,
            series=result.series,
            number=result.number,
            supplier_tax_id=result.supplier_tax_id,
            supplier_name=result.supplier_name,
            issued_at=result.issued_at,
            received_by=result.received_by,
            received_at=result.received_at,
            reversed_by=result.reversed_by,
            reversed_at=result.reversed_at,
        )


class ListedInvoiceResponse(ReceivedInvoiceResponse):
    """Uma nota da lista; os nomes são nulos quando a conta não tem nome."""

    received_by_name: str | None = None
    reversed_by_name: str | None = None

    @classmethod
    def from_result(cls, result: ReceivedInvoiceResult) -> "ListedInvoiceResponse":
        """Result → resposta."""
        invoice = ReceivedInvoiceResponse.from_result(result)
        return cls(
            **invoice.model_dump(),
            received_by_name=result.received_by_name,
            reversed_by_name=result.reversed_by_name,
        )
