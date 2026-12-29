"""Fake in-memory de `InvoiceRepository`; obedece L-NF1 a L-NF6 (suíte de contrato).

Escreve no mesmo `ledger` do fake de `StockEntryRepository`, e lê a posição e a história por ele.
"""

from restaurant_hub.features.inventory.application.errors import (
    IngredientNotFoundError,
    InvoiceAlreadyReceivedError,
    InvoiceNotFoundError,
)
from restaurant_hub.features.inventory.application.ports.out.invoice_repository import (
    DecideReceipt,
    DecideReversal,
    InvoiceRepository,
)
from restaurant_hub.features.inventory.domain.entities.received_invoice import ReceivedInvoice
from restaurant_hub.features.inventory.domain.entities.stock_entry import StockEntry
from restaurant_hub.features.inventory.domain.value_objects.identifiers import (
    IngredientId,
    TenantId,
    UnitId,
)
from restaurant_hub.features.inventory.domain.value_objects.invoice import AccessKey
from restaurant_hub.features.inventory.domain.value_objects.invoice_origin import InvoiceId
from restaurant_hub.features.inventory.domain.value_objects.stock_address import StockAddress
from tests.fakes.features.inventory.in_memory_ingredient_repository import (
    InMemoryIngredientRepository,
)
from tests.fakes.features.inventory.in_memory_stock_entry_repository import (
    InMemoryStockEntryRepository,
)


class InMemoryInvoiceRepository:
    """As notas em memória, sobre o livro e o cadastro dos outros fakes."""

    def __init__(
        self, ingredients: InMemoryIngredientRepository, entries: InMemoryStockEntryRepository
    ) -> None:
        self._ingredients = ingredients
        self._entries = entries
        self._invoices: dict[InvoiceId, ReceivedInvoice] = {}

    def receive(
        self,
        invoice: ReceivedInvoice,
        ingredient_ids: frozenset[IngredientId],
        decide: DecideReceipt,
    ) -> None:
        if self.find_active(invoice.tenant_id, invoice.access_key) is not None:
            raise InvoiceAlreadyReceivedError(invoice.access_key.value)
        for ingredient_id in sorted(ingredient_ids):
            if self._ingredients.find_by_id(invoice.tenant_id, ingredient_id) is None:
                raise IngredientNotFoundError(ingredient_id)
        decided = decide({i: self._entries.position(_at(invoice, i)) for i in ingredient_ids})
        self._append(decided)
        self._invoices[invoice.id] = invoice
        self._notify(decided)

    def reverse(
        self,
        tenant_id: TenantId,
        unit_id: UnitId,
        invoice_id: InvoiceId,
        decide: DecideReversal,
    ) -> ReceivedInvoice:
        invoice = self._of_unit(tenant_id, unit_id, invoice_id)
        entered = sorted(
            (
                entry
                for book in self._ingredients.ledger.values()
                for entry in book
                if entry.invoice is not None and entry.invoice.invoice_id == invoice_id
            ),
            key=lambda entry: entry.invoice.item_number if entry.invoice else 0,
        )
        reversed_invoice, decided = decide(
            invoice,
            tuple(self._entries.history(e.address, e.number) for e in entered),
            {e.address.ingredient_id: self._entries.position(e.address) for e in entered},
        )
        self._append(decided)
        self._invoices[invoice_id] = reversed_invoice
        self._notify(decided)
        return reversed_invoice

    def find_active(self, tenant_id: TenantId, access_key: AccessKey) -> ReceivedInvoice | None:
        return next(
            (
                invoice
                for invoice in self._invoices.values()
                if (invoice.tenant_id, invoice.access_key) == (tenant_id, access_key)
                and invoice.reversal is None
            ),
            None,
        )

    def list_by_unit(
        self, tenant_id: TenantId, unit_id: UnitId, *, before: InvoiceId | None, limit: int
    ) -> tuple[ReceivedInvoice, ...]:
        newest_first = sorted(
            (
                invoice
                for invoice in self._invoices.values()
                if (invoice.tenant_id, invoice.unit_id) == (tenant_id, unit_id)
            ),
            key=lambda invoice: (invoice.received.recorded_at, invoice.id),
            reverse=True,
        )
        start = 0
        if before is not None:
            start = newest_first.index(self._of_unit(tenant_id, unit_id, before)) + 1
        return tuple(newest_first[start : start + limit])

    def _of_unit(
        self, tenant_id: TenantId, unit_id: UnitId, invoice_id: InvoiceId
    ) -> ReceivedInvoice:
        invoice = self._invoices.get(invoice_id)
        if invoice is None or (invoice.tenant_id, invoice.unit_id) != (tenant_id, unit_id):
            raise InvoiceNotFoundError(invoice_id)
        return invoice

    def _notify(self, entries: tuple[StockEntry, ...]) -> None:
        # Nota só com itens que não são estoque: nada lançado, nada a avisar (L-NF6).
        if entries:
            self._entries.on_recorded(entries)

    def _append(self, entries: tuple[StockEntry, ...]) -> None:
        for entry in entries:
            self._ingredients.ledger.setdefault(entry.address, []).append(entry)


def _at(invoice: ReceivedInvoice, ingredient_id: IngredientId) -> StockAddress:
    return StockAddress(invoice.tenant_id, invoice.unit_id, ingredient_id)


_registry = InMemoryIngredientRepository()
_conforms: InvoiceRepository = InMemoryInvoiceRepository(
    _registry, InMemoryStockEntryRepository(_registry)
)
