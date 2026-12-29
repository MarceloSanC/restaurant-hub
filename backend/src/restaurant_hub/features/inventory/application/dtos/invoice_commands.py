"""Commands da nota de compra (Stage 9.4). Todos levam o ator: o use case autoriza de novo."""

from dataclasses import dataclass
from decimal import Decimal

from restaurant_hub.features.inventory.application.ports.out.access_guard import Actor
from restaurant_hub.features.inventory.domain.value_objects.identifiers import (
    IngredientId,
    TenantId,
    UnitId,
)
from restaurant_hub.features.inventory.domain.value_objects.invoice_origin import InvoiceId


@dataclass(frozen=True)
class LinkSupplierItemCommand:
    """Ligar o item de um fornecedor a um insumo, nas notas desta unidade.

    Attributes:
        supplier_tax_id: CNPJ ou CPF do fornecedor, como veio na nota.
        item_code: o código do item no fornecedor.
        item_unit: a unidade de venda, como veio na nota.
        factor: quanto do insumo vem em uma unidade de venda.
    """

    actor: Actor
    tenant_id: TenantId
    unit_id: UnitId
    supplier_tax_id: str
    item_code: str
    item_unit: str
    ingredient_id: IngredientId
    factor: Decimal


@dataclass(frozen=True)
class SetNotStockCommand:
    """Marcar o item de um fornecedor como "não é estoque" nesta unidade, ou desfazer a marca.

    Attributes:
        supplier_tax_id: CNPJ ou CPF do fornecedor, como veio na nota.
        item_code: o código do item no fornecedor.
        item_unit: a unidade de venda, como veio na nota.
        not_stock: `True` marca; `False` desfaz.
    """

    actor: Actor
    tenant_id: TenantId
    unit_id: UnitId
    supplier_tax_id: str
    item_code: str
    item_unit: str
    not_stock: bool


@dataclass(frozen=True)
class ReceiveInvoiceCommand:
    """Dar entrada na nota contida em `content`."""

    actor: Actor
    tenant_id: TenantId
    unit_id: UnitId
    content: bytes


@dataclass(frozen=True)
class ReverseInvoiceCommand:
    """Estornar a nota inteira."""

    actor: Actor
    tenant_id: TenantId
    unit_id: UnitId
    invoice_id: InvoiceId
    note: str | None = None
