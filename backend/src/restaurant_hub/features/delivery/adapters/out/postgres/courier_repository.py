"""Adapter Postgres de `CourierRepository` — L-CO1 a L-CO4. Uma transação por método."""

from typing import Any

from sqlalchemy import Engine, Row, select

from restaurant_hub.features.delivery.adapters.out.postgres import mappers
from restaurant_hub.features.delivery.adapters.out.postgres._keyed_insert import insert_once
from restaurant_hub.features.delivery.adapters.out.postgres._versioned_update import (
    Refused,
    write_over_previous_version,
)
from restaurant_hub.features.delivery.adapters.out.postgres.storage_errors import (
    without_row_data,
)
from restaurant_hub.features.delivery.adapters.out.postgres.tables import couriers
from restaurant_hub.features.delivery.application.errors import (
    CourierNotFoundError,
    CourierVersionConflictError,
)
from restaurant_hub.features.delivery.domain.entities.courier import Courier
from restaurant_hub.features.delivery.domain.value_objects.identifiers import (
    CourierId,
    TenantId,
    UnitId,
)


class PostgresCourierRepository:
    """Implementação PostgreSQL do port `CourierRepository`."""

    def __init__(self, engine: Engine) -> None:
        self._engine = engine

    def add(self, courier: Courier, request_key: str | None = None) -> Courier:
        """L-CO4."""
        row = mappers.courier_to_row(courier)

        def write() -> Row[Any] | None:
            with self._engine.begin() as connection:
                return insert_once(connection, couriers, row, request_key)

        stored = without_row_data("inserir entregador", write)
        return courier if stored is None else mappers.row_to_courier(stored)

    def update(self, courier: Courier) -> None:
        """L-CO2."""
        row = mappers.courier_to_row(courier)

        def write() -> Refused | None:
            with self._engine.begin() as connection:
                return write_over_previous_version(connection, couriers, row)

        refused = without_row_data("gravar entregador", write)
        if refused is None:
            return
        if refused.current is None:
            raise CourierNotFoundError(courier.id)
        raise CourierVersionConflictError(courier.version - 1, refused.current)

    def find_by_id(
        self, tenant_id: TenantId, unit_id: UnitId, courier_id: CourierId
    ) -> Courier | None:
        """L-CO1."""
        with self._engine.connect() as connection:
            row = connection.execute(
                select(couriers).where(
                    couriers.c.tenant_id == tenant_id,
                    couriers.c.unit_id == unit_id,
                    couriers.c.id == courier_id,
                )
            ).one_or_none()
        return None if row is None else mappers.row_to_courier(row)

    def list_by_unit(
        self, tenant_id: TenantId, unit_id: UnitId, *, include_inactive: bool
    ) -> tuple[Courier, ...]:
        """L-CO3 — colação `C` nas duas colunas (ADR 3.3.0003)."""
        statement = select(couriers).where(
            couriers.c.tenant_id == tenant_id, couriers.c.unit_id == unit_id
        )
        if not include_inactive:
            statement = statement.where(couriers.c.active)
        with self._engine.connect() as connection:
            rows = connection.execute(
                statement.order_by(couriers.c.name.collate("C"), couriers.c.id.collate("C"))
            ).all()
        return tuple(mappers.row_to_courier(row) for row in rows)
