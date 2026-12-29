"""Adapter Postgres de `SupplierItemLinkRepository` — L-SL1 a L-SL3 (ADR 9.4.0002)."""

from sqlalchemy import Engine, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import IntegrityError

from restaurant_hub.features.inventory.adapters.out.postgres import mappers
from restaurant_hub.features.inventory.adapters.out.postgres.integrity_errors import violates
from restaurant_hub.features.inventory.adapters.out.postgres.tables import (
    FK_SUPPLIER_ITEM_LINKS_INGREDIENT,
    supplier_item_links,
)
from restaurant_hub.features.inventory.application.errors import IngredientNotFoundError
from restaurant_hub.features.inventory.domain.entities.supplier_item_link import SupplierItemLink
from restaurant_hub.features.inventory.domain.value_objects.identifiers import TenantId, UnitId


class PostgresSupplierItemLinkRepository:
    """Implementação PostgreSQL do port `SupplierItemLinkRepository`."""

    def __init__(self, engine: Engine) -> None:
        self._engine = engine

    def save(self, link: SupplierItemLink) -> None:
        """L-SL1 — `ON CONFLICT` na PK: dois pedidos simultâneos, vale o último."""
        statement = insert(supplier_item_links).values(mappers.link_to_row(link))
        try:
            with self._engine.begin() as connection:
                connection.execute(
                    statement.on_conflict_do_update(
                        constraint=supplier_item_links.primary_key,
                        set_={
                            "ingredient_id": statement.excluded.ingredient_id,
                            "factor": statement.excluded.factor,
                        },
                    )
                )
        except IntegrityError as error:
            if violates(error, FK_SUPPLIER_ITEM_LINKS_INGREDIENT):
                raise IngredientNotFoundError(link.ingredient_id) from error
            raise

    def list_by_supplier(
        self, tenant_id: TenantId, unit_id: UnitId, supplier_tax_id: str
    ) -> tuple[SupplierItemLink, ...]:
        """L-SL2."""
        with self._engine.connect() as connection:
            rows = connection.execute(
                select(supplier_item_links).where(
                    supplier_item_links.c.tenant_id == tenant_id,
                    supplier_item_links.c.unit_id == unit_id,
                    supplier_item_links.c.supplier_tax_id == supplier_tax_id,
                )
            ).all()
        return tuple(mappers.row_to_link(row) for row in rows)
