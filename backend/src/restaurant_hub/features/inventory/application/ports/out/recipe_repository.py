"""Port de saída: as fichas técnicas do restaurante.

**As leis** (suíte de contrato, contra o fake e o Postgres):

- **L-RC1** — `save` grava a ficha inteira: os itens de antes que não estão nela somem.
- **L-RC2** — `save` é condicional à versão: grava só se a versão gravada for
  `recipe.version - 1` (nenhuma ficha gravada conta como zero). Senão levanta o conflito com a
  versão atual, e nada muda. De gravações concorrentes sobre a mesma versão, uma entra.
- **L-RC3** — todo insumo da ficha existe no restaurante no instante da gravação; faltando
  algum, nada é gravado.
- **L-RC4** — tudo é do restaurante pedido: ficha alheia é inexistente.
- **L-RC5** — `list_product_ids_with_items` ignora a ficha vazia.
- **L-RC6** — `list_by_products` traz a ficha gravada de cada produto pedido, vazia ou não; todas
  do mesmo instante, sem ordem prometida.
"""

from typing import Protocol

from restaurant_hub.features.inventory.domain.entities.recipe import Recipe
from restaurant_hub.features.inventory.domain.value_objects.identifiers import ProductId, TenantId


class RecipeRepository(Protocol):
    """Persistência de `Recipe`."""

    def save(self, recipe: Recipe) -> None:
        """Substitui a ficha do produto pela versão seguinte (L-RC1 a L-RC3).

        Raises:
            RecipeVersionConflictError: a versão gravada não é a anterior à da ficha.
            IngredientNotFoundError: um dos insumos não existe no restaurante.
        """
        ...

    def find_by_product(self, tenant_id: TenantId, product_id: ProductId) -> Recipe | None:
        """A ficha do produto, ou `None` se nunca foi gravada (L-RC4)."""
        ...

    def list_product_ids_with_items(self, tenant_id: TenantId) -> frozenset[ProductId]:
        """Os produtos cuja ficha tem algum insumo (L-RC5)."""
        ...

    def list_by_products(
        self, tenant_id: TenantId, product_ids: frozenset[ProductId]
    ) -> tuple[Recipe, ...]:
        """As fichas dos produtos pedidos (L-RC6)."""
        ...
