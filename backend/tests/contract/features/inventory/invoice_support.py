"""Dados comuns das leis da nota de compra e da ligação de item."""

from dataclasses import replace
from datetime import UTC, datetime
from decimal import Decimal

from restaurant_hub.features.inventory.application.ports.out.invoice_repository import (
    InvoiceRepository,
)
from restaurant_hub.features.inventory.domain.entities.received_invoice import (
    InvoiceLine,
    ReceivedInvoice,
)
from restaurant_hub.features.inventory.domain.entities.stock_entry import EntryStamp
from restaurant_hub.features.inventory.domain.entities.supplier_item_link import (
    NotStockItem,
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
from restaurant_hub.features.inventory.domain.value_objects.invoice_origin import InvoiceId
from tests.contract.features.inventory.support import STAMP, T1, U1, kg
from tests.fakes.features.inventory.nfe_builder import SUPPLIER, access_key

REVERSAL = EntryStamp("bia", datetime(2026, 12, 29, 8, 0, 0, 7, tzinfo=UTC), "unidade errada")


def invoice(
    id_: str, number: int = 1, *, tenant: TenantId = T1, unit: UnitId = U1
) -> ReceivedInvoice:
    """`number` é o da nota: ids diferentes com o mesmo `number` são a mesma nota."""
    return ReceivedInvoice(
        id=InvoiceId(id_),
        tenant_id=tenant,
        unit_id=unit,
        access_key=AccessKey(access_key(number)),
        supplier=Supplier(SUPPLIER, "Hortifruti Fictício Ltda"),
        issued_at=datetime(2026, 12, 27, 11, 30, tzinfo=UTC),
        received=replace(STAMP, note=None),
    )


def lines(*items: tuple[str, str]) -> tuple[InvoiceLine, ...]:
    return tuple(
        InvoiceLine(number, IngredientId(ingredient_id), kg(quantity))
        for number, (ingredient_id, quantity) in enumerate(items, start=1)
    )


def enter(repository: InvoiceRepository, nota: ReceivedInvoice, *items: tuple[str, str]) -> None:
    entram = lines(*items)
    repository.receive(
        nota,
        frozenset(line.ingredient_id for line in entram),
        lambda positions: nota.enter(entram, positions),
    )


def undo(repository: InvoiceRepository, nota: ReceivedInvoice) -> ReceivedInvoice:
    return repository.reverse(
        nota.tenant_id,
        nota.unit_id,
        nota.id,
        lambda gravada, histories, positions: gravada.reverse(histories, positions, REVERSAL),
    )


def link(  # noqa: PLR0913 — a ligação é o que os testes variam
    code: str = "TOM-01",
    ingredient_id: str = "i1",
    factor: str = "20",
    *,
    supplier: str = SUPPLIER,
    unit: UnitId = U1,
    tenant: TenantId = T1,
) -> SupplierItemLink:
    return SupplierItemLink(
        tenant,
        unit,
        SupplierItem(supplier, code, "CX"),
        IngredientId(ingredient_id),
        ConversionFactor(Decimal(factor)),
    )


def mark(
    code: str = "TOM-01",
    *,
    supplier: str = SUPPLIER,
    unit: UnitId = U1,
    tenant: TenantId = T1,
) -> NotStockItem:
    """A marca "não é estoque" do mesmo item que `link` liga."""
    return NotStockItem(tenant, unit, SupplierItem(supplier, code, "CX"))


def freight(number: int, quantity: str = "1.0000", total: str = "35.00") -> InvoiceItem:
    """Um item da nota que não é estoque."""
    return InvoiceItem(
        number,
        SupplierItem(SUPPLIER, f"FRETE-{number}", "UN"),
        "FRETE ENTREGA",
        Decimal(quantity),
        Decimal(total),
    )
