"""Adapter Postgres de `RecipeRepository` — L-RC1 a L-RC6 (ADR 9.5.0001).

**Gravar é uma transação**, nesta ordem:

1. trava os insumos da ficha contra remoção (`FOR KEY SHARE`) e confere que todos existem. Quem
   apaga um deles espera, e então a FK recusa;
2. grava a versão, condicionada à anterior. A linha de `recipes` fica travada, e a segunda de
   duas gravações concorrentes já encontra a versão nova;
3. troca os itens.
"""

from sqlalchemy import Connection, Engine, select
from sqlalchemy.dialects.postgresql import insert

from restaurant_hub.features.inventory.adapters.out.postgres.tables import (
    ingredients,
    recipe_items,
    recipes,
)
from restaurant_hub.features.inventory.application.errors import (
    IngredientNotFoundError,
    RecipeVersionConflictError,
)
from restaurant_hub.features.inventory.domain.entities.recipe import Recipe, RecipeItem
from restaurant_hub.features.inventory.domain.value_objects.identifiers import (
    IngredientId,
    ProductId,
    TenantId,
)
from restaurant_hub.features.inventory.domain.value_objects.measure import Measure, Quantity


class PostgresRecipeRepository:
    """Implementação PostgreSQL do port `RecipeRepository`."""

    def __init__(self, engine: Engine) -> None:
        self._engine = engine

    def save(self, recipe: Recipe) -> None:
        """L-RC1, L-RC2 e L-RC3."""
        key = {"tenant_id": recipe.tenant_id, "product_id": recipe.product_id}
        with self._engine.begin() as connection:
            _lock_ingredients(connection, recipe)
            _write_version(connection, recipe)
            connection.execute(recipe_items.delete().filter_by(**key))
            if recipe.items:
                connection.execute(
                    recipe_items.insert(),
                    [
                        {
                            **key,
                            "ingredient_id": item.ingredient_id,
                            "quantity": item.quantity.amount,
                        }
                        for item in recipe.items
                    ],
                )

    def find_by_product(self, tenant_id: TenantId, product_id: ProductId) -> Recipe | None:
        """L-RC4."""
        found = self.list_by_products(tenant_id, frozenset({product_id}))
        return found[0] if found else None

    def list_by_products(
        self, tenant_id: TenantId, product_ids: frozenset[ProductId]
    ) -> tuple[Recipe, ...]:
        """L-RC6 — uma consulta só: a versão e os itens saem do mesmo instante."""
        with self._engine.connect() as connection:
            rows = connection.execute(
                select(
                    recipes.c.product_id,
                    recipes.c.version,
                    recipe_items.c.ingredient_id,
                    recipe_items.c.quantity,
                    ingredients.c.measure,
                )
                .select_from(recipes.outerjoin(recipe_items).outerjoin(ingredients))
                .where(recipes.c.tenant_id == tenant_id, recipes.c.product_id.in_(product_ids))
            ).all()
        versions = {row.product_id: row.version for row in rows}
        items: dict[str, list[RecipeItem]] = {product_id: [] for product_id in versions}
        for row in rows:
            if row.ingredient_id is not None:
                quantity = Quantity(row.quantity, Measure(row.measure))
                items[row.product_id].append(RecipeItem(IngredientId(row.ingredient_id), quantity))
        return tuple(
            Recipe(tenant_id, ProductId(product_id), tuple(items[product_id]), version)
            for product_id, version in versions.items()
        )

    def list_product_ids_with_items(self, tenant_id: TenantId) -> frozenset[ProductId]:
        """L-RC5."""
        with self._engine.connect() as connection:
            found = connection.scalars(
                select(recipe_items.c.product_id)
                .where(recipe_items.c.tenant_id == tenant_id)
                .distinct()
            ).all()
        return frozenset(ProductId(raw) for raw in found)


def _lock_ingredients(connection: Connection, recipe: Recipe) -> None:
    """Levanta `IngredientNotFoundError` se algum insumo da ficha não existe no restaurante."""
    wanted = [item.ingredient_id for item in recipe.items]
    found = set(
        connection.scalars(
            select(ingredients.c.id)
            .where(ingredients.c.tenant_id == recipe.tenant_id, ingredients.c.id.in_(wanted))
            .with_for_update(read=True, key_share=True)
        )
    )
    for ingredient_id in wanted:
        if ingredient_id not in found:
            raise IngredientNotFoundError(ingredient_id)


def _write_version(connection: Connection, recipe: Recipe) -> None:
    """Grava a versão sobre a imediatamente anterior, ou levanta o conflito."""
    expected_version = recipe.version - 1
    address = (
        recipes.c.tenant_id == recipe.tenant_id,
        recipes.c.product_id == recipe.product_id,
    )
    # `RETURNING`, e não `rowcount`: num `INSERT` o SQLAlchemy responde -1, tenha gravado ou não.
    if expected_version == 0:
        written = connection.scalar(
            insert(recipes)
            .values(
                tenant_id=recipe.tenant_id, product_id=recipe.product_id, version=recipe.version
            )
            .on_conflict_do_nothing(index_elements=[recipes.c.tenant_id, recipes.c.product_id])
            .returning(recipes.c.version)
        )
    else:
        written = connection.scalar(
            recipes.update()
            .where(*address, recipes.c.version == expected_version)
            .values(version=recipe.version)
            .returning(recipes.c.version)
        )
    if written is None:
        current = connection.scalar(select(recipes.c.version).where(*address))
        raise RecipeVersionConflictError(expected_version, current or 0)
