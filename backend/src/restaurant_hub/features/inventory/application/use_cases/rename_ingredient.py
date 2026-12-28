"""Use case: renomear um insumo do restaurante (Stage 9.2)."""

from restaurant_hub.features.inventory.application.dtos.commands import RenameIngredientCommand
from restaurant_hub.features.inventory.application.dtos.results import (
    IngredientResult,
    to_ingredient_result,
)
from restaurant_hub.features.inventory.application.ports.out.access_guard import (
    PERMISSION_MANAGE_TENANT,
    AccessGuard,
)
from restaurant_hub.features.inventory.application.ports.out.ingredient_repository import (
    IngredientRepository,
)
from restaurant_hub.features.inventory.application.use_cases._ingredients import (
    existing_ingredient,
)


class RenameIngredientUseCase:
    """Troca o nome, que aparece no estoque de todas as unidades.

    Por isso exige alcance sobre o restaurante inteiro, como renomear função de trabalho
    (ADR 0.0.0023; ADR 9.2.0002 §2).
    """

    def __init__(self, ingredients: IngredientRepository, guard: AccessGuard) -> None:
        self._ingredients = ingredients
        self._guard = guard

    def execute(self, command: RenameIngredientCommand) -> IngredientResult:
        """Renomeia e devolve o insumo.

        Raises:
            IngredientNotFoundError: não existe no restaurante.
            InvalidIngredientNameError: nome vazio ou com o byte NUL.
            DuplicateIngredientNameError: outro insumo do restaurante tem este nome.
        """
        # Autorização do alvo antes de tudo (ADR 0.0.0020) — o restaurante inteiro.
        self._guard.authorize_tenant(
            command.actor, PERMISSION_MANAGE_TENANT, tenant_id=command.tenant_id
        )
        renamed = existing_ingredient(
            self._ingredients, command.tenant_id, command.ingredient_id
        ).rename(command.name)
        self._ingredients.rename(renamed)
        return to_ingredient_result(renamed)
