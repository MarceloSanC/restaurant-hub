"""Results da nota de compra (Stage 9.4)."""

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal

from restaurant_hub.features.inventory.application.dtos.results import IngredientResult
from restaurant_hub.features.inventory.domain.entities.received_invoice import ReceivedInvoice
from restaurant_hub.features.inventory.domain.value_objects.invoice import InvoiceItem


@dataclass(frozen=True)
class SupplierItemLinkResult:
    """A ligação gravada."""

    supplier_tax_id: str
    item_code: str
    item_unit: str
    ingredient: IngredientResult
    factor: Decimal


@dataclass(frozen=True)
class NotStockResult:
    """A escolha gravada para o item; sem a marca, vale a ligação dele, se houver."""

    supplier_tax_id: str
    item_code: str
    item_unit: str
    not_stock: bool


@dataclass(frozen=True)
class InvoiceItemPreviewResult:
    """Um item da nota e o que ele faria no estoque.

    Attributes:
        item_number: a posição na nota.
        sold_quantity: quanto veio, na unidade de venda.
        total: o valor bruto do item, em reais.
        ingredient: o insumo ligado; `None` sem ligação.
        factor: o fator da ligação; `None` sem ligação.
        quantity: o que entraria, na medida do insumo; `None` quando o item está pendente ou não é
            estoque.
        pending: falta a ligação, ou a que existe não converte esta quantidade.
        not_stock: alguém marcou o item como não sendo estoque; ele não lança nem pede decisão.
    """

    item_number: int
    item_code: str
    description: str
    item_unit: str
    sold_quantity: Decimal
    total: Decimal
    ingredient: IngredientResult | None
    factor: Decimal | None
    quantity: Decimal | None
    pending: bool
    not_stock: bool


@dataclass(frozen=True)
class InvoicePreviewResult:
    """A nota lida, sem nada gravado.

    Attributes:
        already_received: a nota já está no estoque do restaurante.
    """

    access_key: str
    series: int
    number: int
    supplier_tax_id: str
    supplier_name: str
    issued_at: datetime
    already_received: bool
    items: tuple[InvoiceItemPreviewResult, ...]


@dataclass(frozen=True)
class NotStockItemResult:
    """Um item que a nota trouxe e que não lançou no livro, como ela o escreveu."""

    item_number: int
    item_code: str
    description: str
    item_unit: str
    sold_quantity: Decimal
    total: Decimal


@dataclass(frozen=True)
class ReceivedInvoiceResult:
    """Uma nota que entrou no estoque da unidade.

    Attributes:
        reversed_by: quem estornou, ou `None`.
        reversed_at: quando foi estornada, ou `None`.
        not_stock_items: os itens marcados como não sendo estoque quando a nota entrou.
        received_by_name: o nome de quem recebeu, só na lista (ADR 0.0.0039); `None` sem nome.
        reversed_by_name: o de quem estornou, idem.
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
    not_stock_items: tuple[NotStockItemResult, ...]
    received_by_name: str | None = None
    reversed_by_name: str | None = None


def to_received_invoice_result(invoice: ReceivedInvoice) -> ReceivedInvoiceResult:
    """`ReceivedInvoice` → result."""
    reversal = invoice.reversal
    return ReceivedInvoiceResult(
        invoice_id=invoice.id,
        access_key=invoice.access_key.value,
        series=invoice.access_key.series,
        number=invoice.access_key.number,
        supplier_tax_id=invoice.supplier.tax_id,
        supplier_name=invoice.supplier.name,
        issued_at=invoice.issued_at,
        received_by=invoice.received.recorded_by,
        received_at=invoice.received.recorded_at,
        reversed_by=None if reversal is None else reversal.recorded_by,
        reversed_at=None if reversal is None else reversal.recorded_at,
        not_stock_items=tuple(_to_not_stock_item_result(i) for i in invoice.not_stock_items),
    )


def _to_not_stock_item_result(item: InvoiceItem) -> NotStockItemResult:
    return NotStockItemResult(
        item_number=item.number,
        item_code=item.supplier_item.code,
        description=item.description,
        item_unit=item.supplier_item.unit,
        sold_quantity=item.quantity,
        total=item.total,
    )
