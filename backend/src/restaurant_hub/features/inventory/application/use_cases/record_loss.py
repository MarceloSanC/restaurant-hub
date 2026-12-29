"""Use case: perda de insumo (Stage 9.2)."""

from restaurant_hub.features.inventory.application.dtos.commands import RecordLossCommand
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
from restaurant_hub.features.inventory.application.use_cases._request_key import (
    refuse_reused_key,
)
from restaurant_hub.features.inventory.domain.entities.stock_entry import EntryKind, EntryStamp
from restaurant_hub.features.inventory.domain.value_objects.measure import Quantity
from restaurant_hub.features.inventory.domain.value_objects.stock_address import StockAddress
from restaurant_hub.shared.application.ports.out.clock import Clock


class RecordLossUseCase:
    """Tira a quantidade do saldo da unidade, que pode ficar negativo (ADR 9.2.0001 §4)."""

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

    def execute(self, command: RecordLossCommand) -> StockEntryResult:
        """Lança e devolve o lançamento com o saldo que ele deixou; o envio repetido, o já gravado.

        Raises:
            IngredientNotFoundError: o insumo não existe no restaurante.
            InvalidQuantityError: zero, negativa, não numérica ou com casas demais.
            InvalidEntryNoteError: observação vazia, longa demais ou com o byte NUL.
            EntryRequestReusedError: a chave já serviu a um lançamento diferente.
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
        quantity = Quantity(command.quantity, ingredient.measure)
        stamp = EntryStamp(scope.user_id, self._clock.now(), command.note)
        entry = self._entries.record(
            StockAddress(command.tenant_id, command.unit_id, ingredient.id),
            lambda position: position.lose(quantity, stamp, command.request_key),
        )
        refuse_reused_key(entry, EntryKind.LOSS, quantity, command.note)
        return to_stock_entry_result(entry, ingredient.measure)
