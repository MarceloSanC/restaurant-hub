"""Adapter Postgres de `DeliveryRepository` — L-DE1 a L-DE7. Uma transação por método."""

from collections.abc import Collection
from datetime import datetime
from typing import Any

from sqlalchemy import Connection, Engine, Row, func, select

from restaurant_hub.features.delivery.adapters.out.postgres import mappers
from restaurant_hub.features.delivery.adapters.out.postgres._keyed_insert import insert_once
from restaurant_hub.features.delivery.adapters.out.postgres._versioned_update import (
    write_over_previous_version,
)
from restaurant_hub.features.delivery.adapters.out.postgres.storage_errors import (
    without_row_data,
)
from restaurant_hub.features.delivery.adapters.out.postgres.tables import deliveries
from restaurant_hub.features.delivery.application.errors import (
    DeliveryNotFoundError,
    DeliveryVersionConflictError,
)
from restaurant_hub.features.delivery.domain.entities.delivery import Delivery
from restaurant_hub.features.delivery.domain.value_objects.identifiers import (
    DeliveryId,
    TenantId,
    UnitId,
)


def write_delivery(connection: Connection, delivery: Delivery) -> None:
    """L-DE2, na transação de quem chama — aqui e no repositório de saídas (L-RU2).

    Raises:
        DeliveryNotFoundError: não existe na unidade.
        DeliveryVersionConflictError: a versão gravada não é a anterior.
    """
    row = mappers.delivery_to_row(delivery)
    refused = write_over_previous_version(connection, deliveries, row)
    if refused is None:
        return
    if refused.current is None:
        raise DeliveryNotFoundError(delivery.id)
    raise DeliveryVersionConflictError(delivery.version - 1, refused.current)


class PostgresDeliveryRepository:
    """Implementação PostgreSQL do port `DeliveryRepository`."""

    def __init__(self, engine: Engine) -> None:
        self._engine = engine

    def add(self, delivery: Delivery, request_key: str | None = None) -> Delivery:
        """L-DE7."""
        row = mappers.delivery_to_row(delivery)

        def write() -> Row[Any] | None:
            with self._engine.begin() as connection:
                return insert_once(connection, deliveries, row, request_key)

        stored = without_row_data("inserir entrega", write)
        return delivery if stored is None else mappers.row_to_delivery(stored)

    def update(self, delivery: Delivery) -> None:
        """L-DE2."""

        def write() -> None:
            with self._engine.begin() as connection:
                write_delivery(connection, delivery)

        without_row_data("gravar entrega", write)

    def find_by_id(
        self, tenant_id: TenantId, unit_id: UnitId, delivery_id: DeliveryId
    ) -> Delivery | None:
        """L-DE1."""
        with self._engine.connect() as connection:
            row = connection.execute(
                select(deliveries).where(
                    deliveries.c.tenant_id == tenant_id,
                    deliveries.c.unit_id == unit_id,
                    deliveries.c.id == delivery_id,
                )
            ).one_or_none()
        return None if row is None else mappers.row_to_delivery(row)

    def list_by_ids(
        self, tenant_id: TenantId, unit_id: UnitId, delivery_ids: Collection[DeliveryId]
    ) -> tuple[Delivery, ...]:
        """L-DE1."""
        if not delivery_ids:
            return ()
        with self._engine.connect() as connection:
            rows = connection.execute(
                select(deliveries).where(
                    deliveries.c.tenant_id == tenant_id,
                    deliveries.c.unit_id == unit_id,
                    deliveries.c.id.in_(delivery_ids),
                )
            ).all()
        return tuple(mappers.row_to_delivery(row) for row in rows)

    def list_created_between(
        self, tenant_id: TenantId, unit_id: UnitId, start: datetime, end: datetime
    ) -> tuple[Delivery, ...]:
        """L-DE3."""
        with self._engine.connect() as connection:
            rows = connection.execute(
                select(deliveries)
                .where(
                    deliveries.c.tenant_id == tenant_id,
                    deliveries.c.unit_id == unit_id,
                    deliveries.c.created_at >= start,
                    deliveries.c.created_at < end,
                )
                .order_by(deliveries.c.created_at, deliveries.c.id.collate("C"))
            ).all()
        return tuple(mappers.row_to_delivery(row) for row in rows)

    def list_open_created_before(
        self, tenant_id: TenantId, unit_id: UnitId, before: datetime, limit: int
    ) -> tuple[tuple[Delivery, ...], int]:
        """L-DE6 — o total sai da mesma leitura, antes do corte."""
        with self._engine.connect() as connection:
            rows = connection.execute(
                select(deliveries, func.count().over().label("total"))
                .where(
                    deliveries.c.tenant_id == tenant_id,
                    deliveries.c.unit_id == unit_id,
                    deliveries.c.created_at < before,
                    deliveries.c.finished_at.is_(None),
                )
                .order_by(deliveries.c.created_at.desc(), deliveries.c.id.collate("C").desc())
                .limit(limit)
            ).all()
        found = tuple(mappers.row_to_delivery(row) for row in reversed(rows))
        return found, rows[0].total if rows else 0

    def erase_customer_data(self, created_until: datetime) -> int:
        """L-DE4 — numa instrução só, para todos os restaurantes."""
        # Fora de `without_row_data`: a instrução só grava nulos, e o prazo é o único valor dela.
        with self._engine.begin() as connection:
            return connection.execute(
                deliveries.update()
                .where(
                    deliveries.c.created_at <= created_until,
                    deliveries.c.customer_name.is_not(None),
                )
                .values(
                    customer_name=None,
                    customer_address=None,
                    customer_phone=None,
                    note=None,
                    version=deliveries.c.version + 1,
                )
            ).rowcount
