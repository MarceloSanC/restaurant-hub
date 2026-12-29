"""Domínio ↔ linha das tabelas de inventory; a reidratação passa pelos construtores."""

from collections.abc import Sequence
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import Row

from restaurant_hub.features.inventory.domain.entities.ingredient import Ingredient
from restaurant_hub.features.inventory.domain.entities.received_invoice import ReceivedInvoice
from restaurant_hub.features.inventory.domain.entities.sales_depletion import (
    SalesDayAddress,
    SalesDepletion,
)
from restaurant_hub.features.inventory.domain.entities.stock_entry import (
    EntryKind,
    EntryStamp,
    StockEntry,
)
from restaurant_hub.features.inventory.domain.entities.supplier_item_link import (
    NotStockItem,
    SupplierItemDecision,
    SupplierItemLink,
)
from restaurant_hub.features.inventory.domain.value_objects.conversion_factor import (
    ConversionFactor,
)
from restaurant_hub.features.inventory.domain.value_objects.identifiers import (
    IngredientId,
    TenantId,
    UnitId,
)
from restaurant_hub.features.inventory.domain.value_objects.invoice import (
    AccessKey,
    InvoiceItem,
    Supplier,
    SupplierItem,
)
from restaurant_hub.features.inventory.domain.value_objects.invoice_origin import (
    InvoiceId,
    InvoiceOrigin,
)
from restaurant_hub.features.inventory.domain.value_objects.measure import Measure
from restaurant_hub.features.inventory.domain.value_objects.sales_day_origin import SalesDayOrigin
from restaurant_hub.features.inventory.domain.value_objects.stock_address import StockAddress


def ingredient_to_row(ingredient: Ingredient) -> dict[str, Any]:
    """`Ingredient` → colunas de `ingredients`."""
    return {
        "id": ingredient.id,
        "tenant_id": ingredient.tenant_id,
        "name": ingredient.name,
        "measure": ingredient.measure.value,
    }


def row_to_ingredient(row: Row[Any]) -> Ingredient:
    """Linha de `ingredients` → `Ingredient`."""
    return Ingredient(
        id=IngredientId(row.id),
        tenant_id=TenantId(row.tenant_id),
        name=row.name,
        measure=Measure(row.measure),
    )


def entry_to_row(entry: StockEntry) -> dict[str, Any]:
    """`StockEntry` → colunas de `stock_entries`."""
    return {
        "tenant_id": entry.address.tenant_id,
        "unit_id": entry.address.unit_id,
        "ingredient_id": entry.address.ingredient_id,
        "number": entry.number,
        "kind": entry.kind.value,
        "delta": entry.delta,
        "balance_after": entry.balance_after,
        "recorded_by": entry.stamp.recorded_by,
        "recorded_at": entry.stamp.recorded_at,
        "note": entry.stamp.note,
        "reverses": entry.reverses,
        "invoice_id": None if entry.invoice is None else entry.invoice.invoice_id,
        "invoice_item": None if entry.invoice is None else entry.invoice.item_number,
        "sales_day": None if entry.sales is None else entry.sales.day,
        "sales_revision": None if entry.sales is None else entry.sales.revision,
        "request_key": entry.request_key,
    }


def row_to_entry(row: Row[Any]) -> StockEntry:
    """Linha de `stock_entries` → `StockEntry`, com o instante em UTC."""
    return StockEntry(
        address=StockAddress(
            TenantId(row.tenant_id), UnitId(row.unit_id), IngredientId(row.ingredient_id)
        ),
        number=row.number,
        kind=EntryKind(row.kind),
        delta=row.delta,
        balance_after=row.balance_after,
        stamp=EntryStamp(row.recorded_by, _utc(row.recorded_at), row.note),
        reverses=row.reverses,
        invoice=None
        if row.invoice_id is None
        else InvoiceOrigin(InvoiceId(row.invoice_id), row.invoice_item),
        sales=None if row.sales_day is None else SalesDayOrigin(row.sales_day, row.sales_revision),
        request_key=row.request_key,
    )


def _utc(instant: datetime) -> datetime:
    """O psycopg devolve `timestamptz` no fuso da sessão."""
    return instant.astimezone(UTC)


# --- nota de compra (Stage 9.4) --------------------------------------------------------------


def decision_to_row(decision: SupplierItemDecision) -> dict[str, Any]:
    """`SupplierItemDecision` → colunas de `supplier_item_links`; a marca não tem insumo."""
    link = decision if isinstance(decision, SupplierItemLink) else None
    return {
        "tenant_id": decision.tenant_id,
        "unit_id": decision.unit_id,
        "supplier_tax_id": decision.supplier_item.supplier_tax_id,
        "item_code": decision.supplier_item.code,
        "item_unit": decision.supplier_item.unit,
        "ingredient_id": None if link is None else link.ingredient_id,
        "factor": None if link is None else link.factor.value,
    }


def row_to_decision(row: Row[Any]) -> SupplierItemDecision:
    """Linha de `supplier_item_links` → a ligação, ou a marca quando não há insumo."""
    tenant_id, unit_id = TenantId(row.tenant_id), UnitId(row.unit_id)
    supplier_item = SupplierItem(row.supplier_tax_id, row.item_code, row.item_unit)
    if row.ingredient_id is None:
        return NotStockItem(tenant_id, unit_id, supplier_item)
    return SupplierItemLink(
        tenant_id=tenant_id,
        unit_id=unit_id,
        supplier_item=supplier_item,
        ingredient_id=IngredientId(row.ingredient_id),
        factor=ConversionFactor(row.factor),
    )


def not_stock_items_to_rows(invoice: ReceivedInvoice) -> list[dict[str, Any]]:
    """Os itens da nota que não são estoque → linhas de `invoice_not_stock_items`."""
    return [
        {
            "tenant_id": invoice.tenant_id,
            "unit_id": invoice.unit_id,
            "invoice_id": invoice.id,
            "item_number": item.number,
            "item_code": item.supplier_item.code,
            "item_unit": item.supplier_item.unit,
            "description": item.description,
            "sold_quantity": item.quantity,
            "total": item.total,
        }
        for item in invoice.not_stock_items
    ]


def _row_to_not_stock_item(row: Row[Any], supplier_tax_id: str) -> InvoiceItem:
    return InvoiceItem(
        number=row.item_number,
        supplier_item=SupplierItem(supplier_tax_id, row.item_code, row.item_unit),
        description=row.description,
        quantity=row.sold_quantity,
        total=row.total,
    )


def invoice_to_row(invoice: ReceivedInvoice) -> dict[str, Any]:
    """`ReceivedInvoice` → colunas de `invoices`."""
    reversal = invoice.reversal
    return {
        "id": invoice.id,
        "tenant_id": invoice.tenant_id,
        "unit_id": invoice.unit_id,
        "access_key": invoice.access_key.value,
        "supplier_tax_id": invoice.supplier.tax_id,
        "supplier_name": invoice.supplier.name,
        "issued_at": invoice.issued_at,
        "received_by": invoice.received.recorded_by,
        "received_at": invoice.received.recorded_at,
        "reversed_by": None if reversal is None else reversal.recorded_by,
        "reversed_at": None if reversal is None else reversal.recorded_at,
    }


def row_to_invoice(row: Row[Any], not_stock_rows: Sequence[Row[Any]]) -> ReceivedInvoice:
    """Linha de `invoices`, com as de `invoice_not_stock_items` dela → `ReceivedInvoice`.

    A observação do estorno fica nos lançamentos.
    """
    return ReceivedInvoice(
        id=InvoiceId(row.id),
        tenant_id=TenantId(row.tenant_id),
        unit_id=UnitId(row.unit_id),
        access_key=AccessKey(row.access_key),
        supplier=Supplier(row.supplier_tax_id, row.supplier_name),
        issued_at=_utc(row.issued_at),
        received=EntryStamp(row.received_by, _utc(row.received_at)),
        reversal=None
        if row.reversed_at is None
        else EntryStamp(row.reversed_by, _utc(row.reversed_at)),
        not_stock_items=tuple(
            _row_to_not_stock_item(item, row.supplier_tax_id) for item in not_stock_rows
        ),
    )


# Stage 9.6 — baixa pela venda do dia.


def depletion_to_row(depletion: SalesDepletion) -> dict[str, Any]:
    """`SalesDepletion` → colunas de `sales_depletions`."""
    return {
        "tenant_id": depletion.address.tenant_id,
        "unit_id": depletion.address.unit_id,
        "day": depletion.address.day,
        "revision": depletion.revision,
        "first_depleted_at": depletion.first_at,
        "depleted_by": depletion.stamp.recorded_by,
        "depleted_at": depletion.stamp.recorded_at,
    }


def row_to_depletion(row: Row[Any]) -> SalesDepletion:
    """Linha de `sales_depletions` → `SalesDepletion`."""
    return SalesDepletion(
        address=SalesDayAddress(TenantId(row.tenant_id), UnitId(row.unit_id), row.day),
        revision=row.revision,
        first_at=_utc(row.first_depleted_at),
        stamp=EntryStamp(row.depleted_by, _utc(row.depleted_at)),
    )
