"""Use case: apagar um insumo sem lançamentos e fora de toda ficha técnica (Stages 9.2 e 9.5)."""

from restaurant_hub.features.inventory.application.dtos.commands import DeleteIngredientCommand
from restaurant_hub.features.inventory.application.errors import IngredientInRecipeError
from restaurant_hub.features.inventory.application.ports.out.access_guard import (
    PERMISSION_MANAGE_STOCK,
    AccessGuard,
)
from restaurant_hub.features.inventory.application.ports.out.ingredient_repository import (
    IngredientRepository,
)
from restaurant_hub.features.inventory.application.ports.out.product_read_port import (
    ProductReadPort,
)


class DeleteIngredientUseCase:
    """Apaga o insumo cadastrado por engano.

    Com lançamento em qualquer unidade, ou em alguma ficha técnica, o port recusa (L-IN5); sem
    nenhum dos dois, a remoção não muda o estoque de ninguém, e por isso basta a permissão da
    unidade (ADR 9.2.0002 §2). As ligações dele com itens de fornecedor somem junto (ADR
    9.4.0002 §4).
    """

    def __init__(
        self, ingredients: IngredientRepository, products: ProductReadPort, guard: AccessGuard
    ) -> None:
        self._ingredients = ingredients
        self._products = products
        self._guard = guard

    def execute(self, command: DeleteIngredientCommand) -> None:
        """Apaga o insumo.

        Raises:
            IngredientNotFoundError: não existe no restaurante.
            IngredientInUseError: tem lançamento em alguma unidade.
            IngredientInRecipeError: está em ficha técnica; leva os produtos, com nome.
        """
        # Autorização do alvo antes de tudo (ADR 0.0.0020).
        self._guard.authorize(
            command.actor,
            PERMISSION_MANAGE_STOCK,
            tenant_id=command.tenant_id,
            unit_id=command.unit_id,
        )
        try:
            self._ingredients.delete(command.tenant_id, command.ingredient_id)
        except IngredientInRecipeError as error:
            raise IngredientInRecipeError(
                command.ingredient_id,
                error.product_ids,
                self._products.list_products(command.tenant_id, error.product_ids),
            ) from error
