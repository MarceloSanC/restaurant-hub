"""Use case: estornar um lançamento (Stage 9.2)."""

from restaurant_hub.features.inventory.application.dtos.commands import ReverseEntryCommand
from restaurant_hub.features.inventory.application.dtos.results import (
    StockEntryResult,
    to_stock_entry_result,
)
from restaurant_hub.features.inventory.application.ports.out.access_guard import (
    PERMISSION_MANAGE_STOCK,
    AccessGuard,
)
from restaurant_hub.features.inventory.application.ports.out.ingredient_repository import (
    IngredientRepository,
)
from restaurant_hub.features.inventory.application.ports.out.stock_entry_repository import (
    StockEntryRepository,
)
from restaurant_hub.features.inventory.application.use_cases._ingredients import (
    existing_ingredient,
)
from restaurant_hub.features.inventory.domain.entities.stock_entry import EntryStamp
from restaurant_hub.features.inventory.domain.value_objects.stock_address import StockAddress
from restaurant_hub.shared.application.ports.out.clock import Clock


class ReverseEntryUseCase:
    """Desfaz uma entrada ou perda lançada errado, com outro lançamento."""

    def __init__(
        self,
        ingredients: IngredientRepository,
        entries: StockEntryRepository,
        clock: Clock,
        guard: AccessGuard,
    ) -> None:
        self._ingredients = ingredients
        self._entries = entries
        self._clock = clock
        self._guard = guard

    def execute(self, command: ReverseEntryCommand) -> StockEntryResult:
        """Lança o estorno e o devolve com o saldo que ele deixou.

        Raises:
            IngredientNotFoundError: o insumo não existe no restaurante.
            StockEntryNotFoundError: o lançamento não existe naquele livro.
            EntryNotReversibleError: contagem ou estorno.
            EntryAlreadyReversedError: já estornado.
            EntryPrecedesCountError: uma contagem posterior já corrigiu o saldo.
            InvalidEntryNoteError: observação vazia, longa demais ou com o byte NUL.
        """
        # Autorização do alvo antes de tudo (ADR 0.0.0020).
        scope = self._guard.authorize(
            command.actor,
            PERMISSION_MANAGE_STOCK,
            tenant_id=command.tenant_id,
            unit_id=command.unit_id,
        )
        ingredient = existing_ingredient(
            self._ingredients, command.tenant_id, command.ingredient_id
        )
        stamp = EntryStamp(scope.user_id, self._clock.now(), command.note)
        entry = self._entries.record_reversal(
            StockAddress(command.tenant_id, command.unit_id, ingredient.id),
            command.entry_number,
            lambda position, history: position.reverse(history, stamp),
        )
        return to_stock_entry_result(entry, ingredient.measure)
