"""Schemas da nota de compra e a leitura do corpo da requisição — BC inventory (Stage 9.4).

O arquivo da nota é o **corpo inteiro** da requisição, e não um formulário: é um arquivo só, e
assim o limite de tamanho vale enquanto ele chega, sem arquivo temporário nem dependência nova.
Quantidade, fator e valor viajam como texto (`schemas.py`).
"""

from datetime import datetime
from typing import Annotated

from fastapi import Request
from pydantic import BaseModel, Field, StrictBool

from restaurant_hub.features.inventory.adapters.inbound.http.dependencies import CurrentActor
from restaurant_hub.features.inventory.adapters.inbound.http.schemas import (
    IngredientResponse,
    StrictRequest,
)
from restaurant_hub.features.inventory.application.dtos.invoice_results import (
    InvoiceItemPreviewResult,
    InvoicePreviewResult,
    NotStockItemResult,
    NotStockResult,
    ReceivedInvoiceResult,
    SupplierItemLinkResult,
)
from restaurant_hub.features.inventory.application.errors import InvoiceTooLargeError
from restaurant_hub.features.inventory.application.ports.out.invoice_reader import (
    MAX_INVOICE_BYTES,
)
from restaurant_hub.shared.application.input_limits import MAX_ID_LENGTH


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
    ingredient_id: Annotated[str, Field(max_length=MAX_ID_LENGTH)]
    factor: str


class SetNotStockRequest(StrictRequest):
    """Marcar o item como "não é estoque" ou desfazer; os três primeiros vêm da prévia."""

    supplier_tax_id: str
    item_code: str
    item_unit: str
    not_stock: StrictBool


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


class NotStockResponse(BaseModel):
    """A escolha gravada; sem a marca, vale a ligação do item, se houver."""

    supplier_tax_id: str
    item_code: str
    item_unit: str
    not_stock: bool

    @classmethod
    def from_result(cls, result: NotStockResult) -> "NotStockResponse":
        """Result → resposta."""
        return cls(
            supplier_tax_id=result.supplier_tax_id,
            item_code=result.item_code,
            item_unit=result.item_unit,
            not_stock=result.not_stock,
        )


class InvoiceItemPreviewResponse(BaseModel):
    """Um item da nota; `pending` diz que falta ligá-lo, ou ligá-lo com um fator que sirva.

    Com `not_stock`, alguém marcou que ele não é estoque: não lança e não está pendente.
    """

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
    not_stock: bool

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
            not_stock=result.not_stock,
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


class NotStockItemResponse(BaseModel):
    """Um item que a nota trouxe e que não lançou no estoque."""

    item_number: int
    item_code: str
    description: str
    item_unit: str
    sold_quantity: str
    total: str

    @classmethod
    def from_result(cls, result: NotStockItemResult) -> "NotStockItemResponse":
        """Result → resposta."""
        return cls(
            item_number=result.item_number,
            item_code=result.item_code,
            description=result.description,
            item_unit=result.item_unit,
            sold_quantity=str(result.sold_quantity),
            total=str(result.total),
        )


class ReceivedInvoiceResponse(BaseModel):
    """Uma nota no estoque da unidade; estornada, traz quem estornou e quando.

    `not_stock_items` são os que estavam marcados como não sendo estoque quando ela entrou.
    """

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
    not_stock_items: list[NotStockItemResponse]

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
            not_stock_items=[
                NotStockItemResponse.from_result(item) for item in result.not_stock_items
            ],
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
