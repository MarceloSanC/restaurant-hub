"""Use case: listar os produtos ativos sem ficha técnica (Stage 9.5)."""

from restaurant_hub.features.inventory.application.dtos.queries import (
    ListProductsWithoutRecipeQuery,
)
from restaurant_hub.features.inventory.application.dtos.results import (
    ProductWithoutRecipeResult,
    to_product_without_recipe_result,
)
from restaurant_hub.features.inventory.application.ports.out.access_guard import (
    PERMISSION_MANAGE_PRODUCTS,
    AccessGuard,
)
from restaurant_hub.features.inventory.application.ports.out.product_read_port import (
    ProductReadPort,
)
from restaurant_hub.features.inventory.application.ports.out.recipe_repository import (
    RecipeRepository,
)


class ListProductsWithoutRecipeUseCase:
    """O que falta preencher para a venda dar baixa; ficha vazia conta como sem ficha."""

    def __init__(
        self, recipes: RecipeRepository, products: ProductReadPort, guard: AccessGuard
    ) -> None:
        self._recipes = recipes
        self._products = products
        self._guard = guard

    def execute(
        self, query: ListProductsWithoutRecipeQuery
    ) -> tuple[ProductWithoutRecipeResult, ...]:
        """Os produtos pendentes, por nome (L-PD3)."""
        # Autorização do alvo antes de tudo (ADR 0.0.0020) — o restaurante inteiro.
        self._guard.authorize_tenant(
            query.actor, PERMISSION_MANAGE_PRODUCTS, tenant_id=query.tenant_id
        )
        with_recipe = self._recipes.list_product_ids_with_items(query.tenant_id)
        return tuple(
            to_product_without_recipe_result(product)
            for product in self._products.list_active_products(query.tenant_id)
            if product.product_id not in with_recipe
        )
