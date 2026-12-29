"""Adapter Postgres de `ShopLinkRepository` — L-SL1 a L-SL5 (ADR 10.3.0002).

Quem decide a loja repetida é a `UNIQUE` do banco, e não uma leitura antes: duas ligações ao mesmo
tempo passariam as duas pela leitura.
"""

from datetime import UTC

from sqlalchemy import Engine, Row, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import IntegrityError

from restaurant_hub.features.pos.adapters.out.postgres.tables import pos_shop_links
from restaurant_hub.features.pos.application.errors import ShopAlreadyLinkedError
from restaurant_hub.features.pos.application.ports.out.shop_link_repository import (
    LinkedUnit,
    ShopLink,
)
from restaurant_hub.features.pos.domain.value_objects.identifiers import TenantId, UnitId

_UNIQUE_SHOP = "uq_pos_shop_links_shop"


class PostgresShopLinkRepository:
    """Implementação PostgreSQL do port `ShopLinkRepository`."""

    def __init__(self, engine: Engine) -> None:
        self._engine = engine

    def save(self, tenant_id: TenantId, link: ShopLink) -> None:
        """L-SL1 e L-SL2."""
        row = {
            "shop_id": link.shop_id,
            "shop_name": link.shop_name,
            "linked_by": link.linked_by,
            "linked_at": link.linked_at,
        }
        try:
            with self._engine.begin() as connection:
                connection.execute(
                    insert(pos_shop_links)
                    .values(tenant_id=tenant_id, unit_id=link.unit_id, **row)
                    .on_conflict_do_update(index_elements=["tenant_id", "unit_id"], set_=row)
                )
        except IntegrityError as error:
            diag = getattr(error.orig, "diag", None)
            if getattr(diag, "constraint_name", None) == _UNIQUE_SHOP:
                raise ShopAlreadyLinkedError from error
            raise

    def find_link(self, tenant_id: TenantId, unit_id: UnitId) -> ShopLink | None:
        """L-SL3."""
        with self._engine.connect() as connection:
            row = connection.execute(
                select(pos_shop_links).where(
                    pos_shop_links.c.tenant_id == tenant_id, pos_shop_links.c.unit_id == unit_id
                )
            ).one_or_none()
        return None if row is None else _to_link(row)

    def list_links(self, tenant_id: TenantId) -> tuple[ShopLink, ...]:
        """L-SL4 — colação `C`, como nas listagens dos outros BCs (ADR 3.3.0003)."""
        with self._engine.connect() as connection:
            rows = connection.execute(
                select(pos_shop_links)
                .where(pos_shop_links.c.tenant_id == tenant_id)
                .order_by(pos_shop_links.c.unit_id.collate("C"))
            ).all()
        return tuple(_to_link(row) for row in rows)

    def list_linked_units(self) -> tuple[LinkedUnit, ...]:
        """L-SL5."""
        columns = (pos_shop_links.c.tenant_id, pos_shop_links.c.unit_id)
        with self._engine.connect() as connection:
            rows = connection.execute(
                select(*columns).order_by(*(column.collate("C") for column in columns))
            ).all()
        return tuple(LinkedUnit(TenantId(row.tenant_id), UnitId(row.unit_id)) for row in rows)

    def delete(self, tenant_id: TenantId, unit_id: UnitId) -> None:
        """Apaga a linha, se houver."""
        with self._engine.begin() as connection:
            connection.execute(
                pos_shop_links.delete().where(
                    pos_shop_links.c.tenant_id == tenant_id, pos_shop_links.c.unit_id == unit_id
                )
            )


def _to_link(row: Row[tuple[object, ...]]) -> ShopLink:
    return ShopLink(
        unit_id=UnitId(row.unit_id),
        shop_id=row.shop_id,
        shop_name=row.shop_name,
        linked_by=row.linked_by,
        linked_at=row.linked_at.astimezone(UTC),
    )
