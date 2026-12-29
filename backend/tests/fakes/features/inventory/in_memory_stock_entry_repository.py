"""Fake in-memory de `StockEntryRepository`; obedece L-SE1 a L-SE8 (suíte de contrato)."""

from collections.abc import Callable, Mapping
from decimal import Decimal

from restaurant_hub.features.inventory.application.errors import (
    IngredientNotFoundError,
    StockEntryNotFoundError,
)
from restaurant_hub.features.inventory.application.ports.out.stock_entry_repository import (
    OnRecorded,
    StockEntryRepository,
)
from restaurant_hub.features.inventory.domain.entities.stock_entry import EntryKind, StockEntry
from restaurant_hub.features.inventory.domain.entities.stock_position import (
    EntryHistory,
    StockPosition,
)
from restaurant_hub.features.inventory.domain.value_objects.identifiers import (
    IngredientId,
    TenantId,
    UnitId,
)
from restaurant_hub.features.inventory.domain.value_objects.stock_address import StockAddress
from tests.fakes.features.inventory.in_memory_ingredient_repository import (
    InMemoryIngredientRepository,
)


class InMemoryStockEntryRepository:
    """O livro em memória, sobre o cadastro que diz quais insumos existem."""

    def __init__(
        self,
        ingredients: InMemoryIngredientRepository,
        on_recorded: OnRecorded = lambda _entries: None,
    ) -> None:
        self._ingredients = ingredients
        # O fake da nota de compra avisa pelo mesmo ouvinte (L-SE7).
        self.on_recorded = on_recorded

    def record(
        self, address: StockAddress, decide: Callable[[StockPosition], StockEntry]
    ) -> StockEntry:
        return self._append(address, decide(self.position(address)))

    def record_reversal(
        self,
        address: StockAddress,
        number: int,
        decide: Callable[[StockPosition, EntryHistory], StockEntry],
    ) -> StockEntry:
        history = self.history(address, number)
        return self._append(address, decide(self.position(address), history))

    def list_balances(self, tenant_id: TenantId, unit_id: UnitId) -> Mapping[IngredientId, Decimal]:
        return {
            address.ingredient_id: book[-1].balance_after
            for address, book in self._ingredients.ledger.items()
            if book and (address.tenant_id, address.unit_id) == (tenant_id, unit_id)
        }

    def list_entries(
        self, address: StockAddress, *, before: int | None, limit: int
    ) -> tuple[StockEntry, ...]:
        newest_first = [
            e for e in reversed(self._book(address)) if before is None or e.number < before
        ]
        return tuple(newest_first[:limit])

    def _book(self, address: StockAddress) -> list[StockEntry]:
        return self._ingredients.ledger.get(address, [])

    def history(self, address: StockAddress, number: int) -> EntryHistory:
        """O lançamento e o que veio depois; o fake da nota de compra também o usa."""
        book = self._book(address)
        target = next((e for e in book if e.number == number), None)
        if target is None:
            raise StockEntryNotFoundError(number)
        later = [e for e in book if e.number > number]
        return EntryHistory(
            entry=target,
            reversed=any(e.reverses == number for e in later),
            counted_after=any(e.kind is EntryKind.COUNT for e in later),
        )

    def position(self, address: StockAddress) -> StockPosition:
        book = self._book(address)
        if not book:
            return StockPosition(address)
        return StockPosition(address, book[-1].number, book[-1].balance_after)

    def _append(self, address: StockAddress, entry: StockEntry) -> StockEntry:
        if self._ingredients.find_by_id(address.tenant_id, address.ingredient_id) is None:
            raise IngredientNotFoundError(address.ingredient_id)
        if entry.request_key is not None:
            sent = [e for e in self._book(address) if e.request_key == entry.request_key]
            if sent:
                return sent[0]
        self._ingredients.ledger.setdefault(address, []).append(entry)
        self.on_recorded((entry,))
        return entry


_conforms: StockEntryRepository = InMemoryStockEntryRepository(InMemoryIngredientRepository())
