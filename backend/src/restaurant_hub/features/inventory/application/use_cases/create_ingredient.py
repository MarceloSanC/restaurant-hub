"""Use case: cadastrar um insumo do restaurante (Stage 9.2)."""

from restaurant_hub.features.inventory.application.dtos.commands import CreateIngredientCommand
from restaurant_hub.features.inventory.application.dtos.results import (
    IngredientResult,
    to_ingredient_result,
)
from restaurant_hub.features.inventory.application.ports.out.access_guard import (
    PERMISSION_MANAGE_STOCK,
    AccessGuard,
)
from restaurant_hub.features.inventory.application.ports.out.ingredient_repository import (
    IngredientRepository,
)
from restaurant_hub.features.inventory.domain.entities.ingredient import Ingredient
from restaurant_hub.features.inventory.domain.value_objects.identifiers import IngredientId
from restaurant_hub.shared.application.ports.out.id_generator import IdGenerator


class CreateIngredientUseCase:
    """Cadastra o insumo; ele aparece com saldo zero em todas as unidades.

    A unidade do command é de onde o ator age, e não limita o insumo: a permissão é por
    unidade, e cadastrar só acrescenta (ADR 9.2.0002 §2).
    """

    def __init__(
        self, ingredients: IngredientRepository, ids: IdGenerator, guard: AccessGuard
    ) -> None:
        self._ingredients = ingredients
        self._ids = ids
        self._guard = guard

    def execute(self, command: CreateIngredientCommand) -> IngredientResult:
        """Cadastra e devolve o insumo.

        Raises:
            InvalidIngredientNameError: nome vazio ou com o byte NUL.
            DuplicateIngredientNameError: o restaurante já tem insumo com este nome.
        """
        # Autorização do alvo antes de tudo (ADR 0.0.0020).
        self._guard.authorize(
            command.actor,
            PERMISSION_MANAGE_STOCK,
            tenant_id=command.tenant_id,
            unit_id=command.unit_id,
        )
        ingredient = Ingredient.create(
            id=IngredientId(str(self._ids.next_id())),
            tenant_id=command.tenant_id,
            name=command.name,
            measure=command.measure,
        )
        self._ingredients.add(ingredient)
        return to_ingredient_result(ingredient)
