"""Use case: o histórico de um insumo na unidade (Stage 9.2)."""

from dataclasses import replace
from typing import Final

from restaurant_hub.features.inventory.application.dtos.queries import ListStockEntriesQuery
from restaurant_hub.features.inventory.application.dtos.results import (
    StockEntryResult,
    to_stock_entry_result,
)
from restaurant_hub.features.inventory.application.errors import InvalidStockRequestError
from restaurant_hub.features.inventory.application.ports.out.access_guard import (
    PERMISSION_MANAGE_STOCK,
    AccessGuard,
)
from restaurant_hub.features.inventory.application.ports.out.author_names import AuthorNames
from restaurant_hub.features.inventory.application.ports.out.ingredient_repository import (
    IngredientRepository,
)
from restaurant_hub.features.inventory.application.ports.out.stock_entry_repository import (
    StockEntryRepository,
)
from restaurant_hub.features.inventory.application.use_cases._ingredients import (
    existing_ingredient,
)
from restaurant_hub.features.inventory.domain.value_objects.stock_address import StockAddress

MAX_ENTRIES: Final = 200


class ListStockEntriesUseCase:
    """Quem lançou o quê e quando, do mais recente para o mais antigo, em páginas."""

    def __init__(
        self,
        ingredients: IngredientRepository,
        entries: StockEntryRepository,
        authors: AuthorNames,
        guard: AccessGuard,
    ) -> None:
        self._ingredients = ingredients
        self._entries = entries
        self._authors = authors
        self._guard = guard

    def execute(self, query: ListStockEntriesQuery) -> tuple[StockEntryResult, ...]:
        """A página pedida; vazia quando não há lançamento.

        Raises:
            InvalidStockRequestError: `limit` fora de 1 a 200, ou `before` menor que 1.
            IngredientNotFoundError: o insumo não existe no restaurante.
        """
        # Autorização do alvo antes de tudo (ADR 0.0.0020).
        self._guard.authorize(
            query.actor,
            PERMISSION_MANAGE_STOCK,
            tenant_id=query.tenant_id,
            unit_id=query.unit_id,
        )
        if not 1 <= query.limit <= MAX_ENTRIES:
            raise InvalidStockRequestError(f"limit vai de 1 a {MAX_ENTRIES}")
        if query.before is not None and query.before < 1:
            raise InvalidStockRequestError("before começa em 1")
        ingredient = existing_ingredient(self._ingredients, query.tenant_id, query.ingredient_id)
        address = StockAddress(query.tenant_id, query.unit_id, ingredient.id)
        page = [
            to_stock_entry_result(entry, ingredient.measure)
            for entry in self._entries.list_entries(address, before=query.before, limit=query.limit)
        ]
        # Uma leitura por página, com as contas dela (ADR 0.0.0039 §5).
        names = self._authors.names_of(
            query.tenant_id, frozenset(entry.recorded_by for entry in page)
        )
        return tuple(
            replace(entry, recorded_by_name=names.get(entry.recorded_by)) for entry in page
        )
