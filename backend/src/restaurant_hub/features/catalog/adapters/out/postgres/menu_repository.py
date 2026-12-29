"""Adapter Postgres de `MenuRepository` — L-MN1…L-MN5.

**A gravação é otimista e atômica numa instrução** (L-MN2), a forma do ADR 4.8.0001 §2: a
primeira é `INSERT … ON CONFLICT DO NOTHING`; as outras, `UPDATE … WHERE version = :anterior`.
De duas simultâneas sobre a mesma versão, a segunda espera a primeira e não casa mais. A versão
atual é lida depois da recusa, só para informar.

**O produto do tenant é da FK composta** (L-MN1), traduzida pelo **nome** da constraint. Outra
constraint violada sobe intacta: é defeito do adapter.
"""

from typing import Final

from sqlalchemy import Connection, Engine, and_, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import IntegrityError

from restaurant_hub.features.catalog.adapters.out.postgres import mappers
from restaurant_hub.features.catalog.adapters.out.postgres.tables import (
    menu_items,
    products,
    sold_out_products,
)
from restaurant_hub.features.catalog.application.errors import (
    MenuItemVersionConflictError,
    ProductNotFoundError,
)
from restaurant_hub.features.catalog.domain.entities.menu_item import UNWRITTEN_VERSION, MenuItem
from restaurant_hub.features.catalog.domain.services.menu import MenuLine
from restaurant_hub.features.catalog.domain.value_objects.identifiers import (
    ProductId,
    TenantId,
    UnitId,
)

_PRODUCT_FKS: Final = frozenset({"fk_menu_items_product", "fk_sold_out_products_product"})


class PostgresMenuRepository:
    """Implementação PostgreSQL do port `MenuRepository`."""

    def __init__(self, engine: Engine) -> None:
        self._engine = engine

    def find_item(self, tenant_id: TenantId, product_id: ProductId) -> MenuItem | None:
        """O item gravado do produto, ou `None` (L-MN1)."""
        with self._engine.connect() as connection:
            row = connection.execute(
                select(menu_items).where(
                    menu_items.c.tenant_id == tenant_id, menu_items.c.product_id == product_id
                )
            ).one_or_none()
        return mappers.row_to_menu_item(row) if row is not None else None

    def list_items(
        self, tenant_id: TenantId, product_ids: frozenset[ProductId]
    ) -> tuple[MenuItem, ...]:
        """Os itens gravados dos produtos pedidos (L-MN1)."""
        with self._engine.connect() as connection:
            rows = connection.execute(
                select(menu_items).where(
                    menu_items.c.tenant_id == tenant_id, menu_items.c.product_id.in_(product_ids)
                )
            ).all()
        return tuple(mappers.row_to_menu_item(row) for row in rows)

    def list_lines(self, tenant_id: TenantId, unit_id: UnitId) -> tuple[MenuLine, ...]:
        """Produto, item e esgotado numa consulta só: um retrato, não três (L-MN5)."""
        # As colunas do item ganham prefixo: `tenant_id` e `version` existem nas duas tabelas.
        item_columns = [column.label(f"item_{column.name}") for column in menu_items.c]
        statement = (
            select(
                products,
                *item_columns,
                sold_out_products.c.product_id.is_not(None).label("sold_out"),
            )
            .join(
                menu_items,
                and_(
                    menu_items.c.tenant_id == products.c.tenant_id,
                    menu_items.c.product_id == products.c.id,
                ),
            )
            .outerjoin(
                sold_out_products,
                and_(
                    sold_out_products.c.tenant_id == products.c.tenant_id,
                    sold_out_products.c.product_id == products.c.id,
                    sold_out_products.c.unit_id == unit_id,
                ),
            )
            .where(products.c.tenant_id == tenant_id)
        )
        with self._engine.connect() as connection:
            rows = connection.execute(statement).all()
        return tuple(mappers.row_to_menu_line(row) for row in rows)

    def save(self, item: MenuItem) -> None:
        """Insere a primeira versão ou grava sobre a anterior (L-MN2)."""
        columns = mappers.menu_item_to_row(item)
        expected_version = item.version - 1
        try:
            with self._engine.begin() as connection:
                if expected_version == UNWRITTEN_VERSION:
                    written = connection.execute(
                        insert(menu_items)
                        .values(**columns)
                        .on_conflict_do_nothing()
                        .returning(menu_items.c.version)
                    ).scalar_one_or_none()
                else:
                    written = connection.execute(
                        menu_items.update()
                        .where(
                            menu_items.c.tenant_id == item.tenant_id,
                            menu_items.c.product_id == item.product_id,
                            menu_items.c.version == expected_version,
                        )
                        .values(**columns)
                        .returning(menu_items.c.version)
                    ).scalar_one_or_none()
                if written is not None:
                    return
                current_version = _current_version(connection, item)
        except IntegrityError as error:
            raise _translate(error, item.product_id) from error
        raise MenuItemVersionConflictError(expected_version, current_version)

    def set_sold_out(
        self, tenant_id: TenantId, unit_id: UnitId, product_id: ProductId, *, sold_out: bool
    ) -> None:
        """A linha existe enquanto o produto está esgotado; repetir não muda nada (L-MN4)."""
        table = sold_out_products
        try:
            with self._engine.begin() as connection:
                if sold_out:
                    connection.execute(
                        insert(table)
                        .values(tenant_id=tenant_id, unit_id=unit_id, product_id=product_id)
                        .on_conflict_do_nothing()
                    )
                else:
                    connection.execute(
                        table.delete().where(
                            table.c.tenant_id == tenant_id,
                            table.c.unit_id == unit_id,
                            table.c.product_id == product_id,
                        )
                    )
        except IntegrityError as error:
            raise _translate(error, product_id) from error


def _current_version(connection: Connection, item: MenuItem) -> int:
    """A versão gravada do item, ou 0 quando ele nunca foi gravado."""
    version = connection.execute(
        select(menu_items.c.version).where(
            menu_items.c.tenant_id == item.tenant_id, menu_items.c.product_id == item.product_id
        )
    ).scalar_one_or_none()
    return int(version) if version is not None else UNWRITTEN_VERSION


def _translate(error: IntegrityError, product_id: ProductId) -> Exception:
    """`ProductNotFoundError` para a FK do produto, ou o próprio erro."""
    diag = getattr(error.orig, "diag", None)
    if getattr(diag, "constraint_name", None) in _PRODUCT_FKS:
        return ProductNotFoundError(product_id)
    return error
