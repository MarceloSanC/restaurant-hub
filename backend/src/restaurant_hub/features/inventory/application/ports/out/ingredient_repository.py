"""Port de saída: o cadastro de insumos do restaurante.

**As leis** (suíte de contrato, contra o fake e o Postgres):

- **L-IN1** — `add` insere, nunca sobrescreve; nome repetido no restaurante é recusado, e o
  mesmo nome em outro restaurante não conta.
- **L-IN2** — toda leitura e escrita é do restaurante pedido: insumo alheio é inexistente.
- **L-IN3** — `list_all` tem ordem total: nome e, no empate, id, ambos por codepoint.
- **L-IN4** — `rename` grava só o nome. A unidade de medida nunca muda.
- **L-IN5** — `delete` recusa o insumo que tem lançamento em **qualquer** unidade, e o que está
  em alguma ficha técnica (Stage 9.5); com os dois, a recusa é a da ficha. A checagem e a
  remoção são atômicas: lançamento ou ficha concorrente não fica órfão.
"""

from typing import Protocol

from restaurant_hub.features.inventory.domain.entities.ingredient import Ingredient
from restaurant_hub.features.inventory.domain.value_objects.identifiers import (
    IngredientId,
    TenantId,
)


class IngredientRepository(Protocol):
    """Persistência de `Ingredient`."""

    def add(self, ingredient: Ingredient) -> None:
        """Insere o insumo (L-IN1).

        Raises:
            DuplicateIngredientNameError: o restaurante já tem insumo com este nome.
        """
        ...

    def find_by_id(self, tenant_id: TenantId, ingredient_id: IngredientId) -> Ingredient | None:
        """O insumo do restaurante, ou `None` (L-IN2)."""
        ...

    def list_all(self, tenant_id: TenantId) -> tuple[Ingredient, ...]:
        """Os insumos do restaurante, em ordem total (L-IN3)."""
        ...

    def rename(self, ingredient: Ingredient) -> None:
        """Grava o nome de um insumo existente (L-IN4).

        Raises:
            IngredientNotFoundError: não existe no restaurante.
            DuplicateIngredientNameError: outro insumo do restaurante tem este nome.
        """
        ...

    def delete(self, tenant_id: TenantId, ingredient_id: IngredientId) -> None:
        """Apaga o insumo sem lançamentos e fora de toda ficha (L-IN5).

        Raises:
            IngredientNotFoundError: não existe no restaurante.
            IngredientInUseError: há lançamento dele em alguma unidade.
            IngredientInRecipeError: há ficha técnica com ele; diz de quais produtos.
        """
        ...
