"""Adapter Postgres de `IngredientRepository` — L-IN1 a L-IN5.

Uma transação por método. A unicidade do nome e a remoção guardada são das constraints, e não
de uma leitura anterior: entre ler e gravar, outro pedido mudaria a resposta.
"""

from sqlalchemy import Engine, select
from sqlalchemy.exc import IntegrityError

from restaurant_hub.features.inventory.adapters.out.postgres import mappers
from restaurant_hub.features.inventory.adapters.out.postgres.integrity_errors import violates
from restaurant_hub.features.inventory.adapters.out.postgres.tables import (
    FK_RECIPE_ITEMS_INGREDIENT,
    FK_STOCK_ENTRIES_INGREDIENT,
    UQ_INGREDIENTS_TENANT_NAME,
    ingredients,
    recipe_items,
)
from restaurant_hub.features.inventory.application.errors import (
    DuplicateIngredientNameError,
    IngredientInRecipeError,
    IngredientInUseError,
    IngredientNotFoundError,
)
from restaurant_hub.features.inventory.domain.entities.ingredient import Ingredient
from restaurant_hub.features.inventory.domain.value_objects.identifiers import (
    IngredientId,
    ProductId,
    TenantId,
)


class PostgresIngredientRepository:
    """Implementação PostgreSQL do port `IngredientRepository`."""

    def __init__(self, engine: Engine) -> None:
        self._engine = engine

    def add(self, ingredient: Ingredient) -> None:
        """L-IN1 — `INSERT` puro."""
        try:
            with self._engine.begin() as connection:
                connection.execute(
                    ingredients.insert().values(mappers.ingredient_to_row(ingredient))
                )
        except IntegrityError as error:
            if violates(error, UQ_INGREDIENTS_TENANT_NAME):
                raise DuplicateIngredientNameError(ingredient.name) from error
            raise

    def find_by_id(self, tenant_id: TenantId, ingredient_id: IngredientId) -> Ingredient | None:
        """L-IN2."""
        with self._engine.connect() as connection:
            row = connection.execute(
                select(ingredients).where(
                    ingredients.c.tenant_id == tenant_id, ingredients.c.id == ingredient_id
                )
            ).one_or_none()
        return None if row is None else mappers.row_to_ingredient(row)

    def list_all(self, tenant_id: TenantId) -> tuple[Ingredient, ...]:
        """L-IN3 — colação `C` nas duas colunas, como nas listagens de staff (ADR 3.3.0003)."""
        with self._engine.connect() as connection:
            rows = connection.execute(
                select(ingredients)
                .where(ingredients.c.tenant_id == tenant_id)
                .order_by(ingredients.c.name.collate("C"), ingredients.c.id.collate("C"))
            ).all()
        return tuple(mappers.row_to_ingredient(row) for row in rows)

    def rename(self, ingredient: Ingredient) -> None:
        """L-IN4 — só o nome entra no `SET`."""
        try:
            with self._engine.begin() as connection:
                renamed = connection.execute(
                    ingredients.update()
                    .where(
                        ingredients.c.tenant_id == ingredient.tenant_id,
                        ingredients.c.id == ingredient.id,
                    )
                    .values(name=ingredient.name)
                ).rowcount
        except IntegrityError as error:
            if violates(error, UQ_INGREDIENTS_TENANT_NAME):
                raise DuplicateIngredientNameError(ingredient.name) from error
            raise
        if not renamed:
            raise IngredientNotFoundError(ingredient.id)

    def delete(self, tenant_id: TenantId, ingredient_id: IngredientId) -> None:
        """L-IN5 — as FKs `RESTRICT` do livro e da ficha recusam, também sob concorrência."""
        try:
            with self._engine.begin() as connection:
                deleted = connection.execute(
                    ingredients.delete().where(
                        ingredients.c.tenant_id == tenant_id, ingredients.c.id == ingredient_id
                    )
                ).rowcount
        except IntegrityError as error:
            in_recipe = violates(error, FK_RECIPE_ITEMS_INGREDIENT)
            if not in_recipe and not violates(error, FK_STOCK_ENTRIES_INGREDIENT):
                raise
            # O banco acusa uma FK só, a primeira que confere; a ficha é procurada nos dois casos.
            product_ids = self._product_ids_using(tenant_id, ingredient_id)
            if in_recipe or product_ids:
                raise IngredientInRecipeError(ingredient_id, product_ids) from error
            raise IngredientInUseError(ingredient_id) from error
        if not deleted:
            raise IngredientNotFoundError(ingredient_id)

    def _product_ids_using(
        self, tenant_id: TenantId, ingredient_id: IngredientId
    ) -> frozenset[ProductId]:
        """Os produtos cuja ficha técnica usa o insumo."""
        with self._engine.connect() as connection:
            found = connection.scalars(
                select(recipe_items.c.product_id).where(
                    recipe_items.c.tenant_id == tenant_id,
                    recipe_items.c.ingredient_id == ingredient_id,
                )
            ).all()
        return frozenset(ProductId(raw) for raw in found)
