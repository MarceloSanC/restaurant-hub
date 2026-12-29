"""Adapter Postgres de `ReorderPointRepository` — L-RP1 a L-RP4 (ADR 9.7.0001)."""

from sqlalchemy import Engine, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import IntegrityError

from restaurant_hub.features.inventory.adapters.out.postgres.integrity_errors import violates
from restaurant_hub.features.inventory.adapters.out.postgres.tables import (
    FK_REORDER_POINTS_INGREDIENT,
    ingredients,
    reorder_points,
)
from restaurant_hub.features.inventory.application.errors import IngredientNotFoundError
from restaurant_hub.features.inventory.domain.entities.reorder_point import ReorderPoint
from restaurant_hub.features.inventory.domain.value_objects.identifiers import (
    IngredientId,
    TenantId,
    UnitId,
)
from restaurant_hub.features.inventory.domain.value_objects.measure import Measure, Quantity
from restaurant_hub.features.inventory.domain.value_objects.stock_address import StockAddress


class PostgresReorderPointRepository:
    """Implementação PostgreSQL do port `ReorderPointRepository`."""

    def __init__(self, engine: Engine) -> None:
        self._engine = engine

    def save(self, point: ReorderPoint) -> None:
        """L-RP1 — `ON CONFLICT` na PK: dois pedidos simultâneos, vale o último."""
        address = point.address
        statement = insert(reorder_points).values(
            tenant_id=address.tenant_id,
            unit_id=address.unit_id,
            ingredient_id=address.ingredient_id,
            quantity=point.quantity.amount,
        )
        try:
            with self._engine.begin() as connection:
                connection.execute(
                    statement.on_conflict_do_update(
                        constraint=reorder_points.primary_key,
                        set_={"quantity": statement.excluded.quantity},
                    )
                )
        except IntegrityError as error:
            if violates(error, FK_REORDER_POINTS_INGREDIENT):
                raise IngredientNotFoundError(address.ingredient_id) from error
            raise

    def delete(self, address: StockAddress) -> None:
        """L-RP4."""
        with self._engine.begin() as connection:
            connection.execute(
                reorder_points.delete().where(
                    reorder_points.c.tenant_id == address.tenant_id,
                    reorder_points.c.unit_id == address.unit_id,
                    reorder_points.c.ingredient_id == address.ingredient_id,
                )
            )

    def list_by_unit(self, tenant_id: TenantId, unit_id: UnitId) -> tuple[ReorderPoint, ...]:
        """L-RP2 — a unidade de medida vem do cadastro, que é onde ela mora."""
        with self._engine.connect() as connection:
            rows = connection.execute(
                select(reorder_points, ingredients.c.measure)
                .join(
                    ingredients,
                    (ingredients.c.tenant_id == reorder_points.c.tenant_id)
                    & (ingredients.c.id == reorder_points.c.ingredient_id),
                )
                .where(reorder_points.c.tenant_id == tenant_id, reorder_points.c.unit_id == unit_id)
            ).all()
        return tuple(
            ReorderPoint(
                StockAddress(tenant_id, unit_id, IngredientId(row.ingredient_id)),
                Quantity(row.quantity, Measure(row.measure)),
            )
            for row in rows
        )
