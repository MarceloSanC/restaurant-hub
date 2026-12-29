"""Use case: apagar um insumo sem lançamentos (Stage 9.2)."""

from restaurant_hub.features.inventory.application.dtos.commands import DeleteIngredientCommand
from restaurant_hub.features.inventory.application.ports.out.access_guard import (
    PERMISSION_MANAGE_STOCK,
    AccessGuard,
)
from restaurant_hub.features.inventory.application.ports.out.ingredient_repository import (
    IngredientRepository,
)


class DeleteIngredientUseCase:
    """Apaga o insumo cadastrado por engano.

    Com lançamento em qualquer unidade o port recusa (L-IN5); sem nenhum, a remoção não muda
    o estoque de ninguém, e por isso basta a permissão da unidade (ADR 9.2.0002 §2). As ligações
    dele com itens de fornecedor somem junto (ADR 9.4.0002 §4).
    """

    def __init__(self, ingredients: IngredientRepository, guard: AccessGuard) -> None:
        self._ingredients = ingredients
        self._guard = guard

    def execute(self, command: DeleteIngredientCommand) -> None:
        """Apaga o insumo.

        Raises:
            IngredientNotFoundError: não existe no restaurante.
            IngredientInUseError: tem lançamento em alguma unidade.
        """
        # Autorização do alvo antes de tudo (ADR 0.0.0020).
        self._guard.authorize(
            command.actor,
            PERMISSION_MANAGE_STOCK,
            tenant_id=command.tenant_id,
            unit_id=command.unit_id,
        )
        self._ingredients.delete(command.tenant_id, command.ingredient_id)
