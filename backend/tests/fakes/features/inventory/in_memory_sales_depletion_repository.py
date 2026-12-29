"""Fake in-memory de `SalesDepletionRepository`; obedece L-SX1 a L-SX6 (suíte de contrato).

Escreve no mesmo `ledger` do fake de `StockEntryRepository`, e lê a posição e a história por ele.
"""

from restaurant_hub.features.inventory.application.errors import IngredientNotFoundError
from restaurant_hub.features.inventory.application.ports.out.sales_depletion_repository import (
    DecideDepletion,
    SalesDepletionRepository,
)
from restaurant_hub.features.inventory.domain.entities.sales_depletion import (
    DayLedger,
    DayLedgers,
    DepletedDay,
    SalesDayAddress,
    SalesDepletion,
)
from restaurant_hub.features.inventory.domain.entities.stock_entry import EntryKind
from restaurant_hub.features.inventory.domain.value_objects.identifiers import IngredientId
from restaurant_hub.features.inventory.domain.value_objects.stock_address import StockAddress
from tests.fakes.features.inventory.in_memory_ingredient_repository import (
    InMemoryIngredientRepository,
)
from tests.fakes.features.inventory.in_memory_stock_entry_repository import (
    InMemoryStockEntryRepository,
)


class InMemorySalesDepletionRepository:
    """Os dias baixados em memória, sobre o livro e o cadastro dos outros fakes."""

    def __init__(
        self, ingredients: InMemoryIngredientRepository, entries: InMemoryStockEntryRepository
    ) -> None:
        self._ingredients = ingredients
        self._entries = entries
        self.days: dict[SalesDayAddress, SalesDepletion] = {}

    def replace_day(
        self,
        address: SalesDayAddress,
        ingredient_ids: frozenset[IngredientId],
        decide: DecideDepletion,
    ) -> DepletedDay:
        for ingredient_id in sorted(ingredient_ids):
            if self._ingredients.find_by_id(address.tenant_id, ingredient_id) is None:
                raise IngredientNotFoundError(ingredient_id)
        depleted = decide(*self.find_day(address, ingredient_ids))
        for entry in depleted.entries:
            self._ingredients.ledger.setdefault(entry.address, []).append(entry)
        self.days[address] = depleted.depletion
        if depleted.entries:
            self._entries.on_recorded(tuple(depleted.entries))
        return depleted

    def find_day(
        self, address: SalesDayAddress, ingredient_ids: frozenset[IngredientId]
    ) -> tuple[SalesDepletion | None, DayLedgers]:
        already = {
            book.ingredient_id
            for book, entries in self._ingredients.ledger.items()
            if (book.tenant_id, book.unit_id) == (address.tenant_id, address.unit_id)
            and any(e.sales is not None and e.sales.day == address.day for e in entries)
        }
        return self.days.get(address), {
            ingredient_id: self._ledger(address, ingredient_id)
            for ingredient_id in ingredient_ids | already
        }

    def _ledger(self, address: SalesDayAddress, ingredient_id: IngredientId) -> DayLedger:
        book = StockAddress(address.tenant_id, address.unit_id, ingredient_id)
        entries = self._ingredients.ledger.get(book, [])
        of_day = [e.number for e in entries if e.sales is not None and e.sales.day == address.day]
        counts = [e.stamp.recorded_at for e in entries if e.kind is EntryKind.COUNT]
        return DayLedger(
            position=self._entries.position(book),
            depletion=self._entries.history(book, max(of_day)) if of_day else None,
            last_counted_at=max(counts, default=None),
        )


_registry = InMemoryIngredientRepository()
_conforms: SalesDepletionRepository = InMemorySalesDepletionRepository(
    _registry, InMemoryStockEntryRepository(_registry)
)
