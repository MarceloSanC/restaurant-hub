"""Adapter Postgres de `TableServiceRepository` — L-TS1 a L-TS6 (ADR 11.2.0001)."""

from collections.abc import Callable

from sqlalchemy import Engine, func, select
from sqlalchemy.exc import IntegrityError

from restaurant_hub.features.ordering.adapters.out.postgres import mappers
from restaurant_hub.features.ordering.adapters.out.postgres.integrity_errors import violates
from restaurant_hub.features.ordering.adapters.out.postgres.locked_rows import (
    locked_service,
    locked_table,
)
from restaurant_hub.features.ordering.adapters.out.postgres.tables import (
    UQ_TABLE_SERVICES_OPEN_TABLE,
    orders,
    table_services,
)
from restaurant_hub.features.ordering.application.errors import TableAlreadyOpenError
from restaurant_hub.features.ordering.domain.entities.dining_table import DiningTable
from restaurant_hub.features.ordering.domain.entities.table_service import TableService
from restaurant_hub.features.ordering.domain.value_objects.identifiers import (
    DiningTableId,
    TableServiceId,
    TenantId,
    UnitId,
)
from restaurant_hub.features.ordering.domain.value_objects.order_status import PENDING_STATUSES


class PostgresTableServiceRepository:
    """Implementação PostgreSQL do port `TableServiceRepository`."""

    def __init__(self, engine: Engine) -> None:
        self._engine = engine

    def open(
        self,
        tenant_id: TenantId,
        unit_id: UnitId,
        table_id: DiningTableId,
        decide: Callable[[DiningTable], TableService],
    ) -> TableService:
        """L-TS1 e L-TS2 — a mesa travada; quem recusa a segunda abertura é o índice parcial."""
        try:
            with self._engine.begin() as connection:
                service = decide(locked_table(connection, tenant_id, unit_id, table_id))
                connection.execute(table_services.insert().values(mappers.service_to_row(service)))
        except IntegrityError as error:
            if violates(error, UQ_TABLE_SERVICES_OPEN_TABLE):
                raise TableAlreadyOpenError(table_id) from error
            raise
        return service

    def close(
        self,
        tenant_id: TenantId,
        unit_id: UnitId,
        service_id: TableServiceId,
        decide: Callable[[TableService, int], TableService],
    ) -> TableService:
        """L-TS3 — o atendimento travado, e **depois** a contagem dos pendentes."""
        with self._engine.begin() as connection:
            service = locked_service(connection, tenant_id, unit_id, service_id)
            pending = connection.execute(
                select(func.count())
                .select_from(orders)
                .where(
                    orders.c.service_id == service_id,
                    orders.c.status.in_([status.value for status in PENDING_STATUSES]),
                )
            ).scalar_one()
            closed = decide(service, pending)
            connection.execute(
                table_services.update()
                .where(table_services.c.id == service_id)
                .values(closed_by=closed.closed_by, closed_at=closed.closed_at)
            )
        return closed

    def find_by_id(
        self, tenant_id: TenantId, unit_id: UnitId, service_id: TableServiceId
    ) -> TableService | None:
        """L-TS4."""
        with self._engine.connect() as connection:
            row = connection.execute(
                select(table_services).where(
                    table_services.c.tenant_id == tenant_id,
                    table_services.c.unit_id == unit_id,
                    table_services.c.id == service_id,
                )
            ).one_or_none()
        return None if row is None else mappers.row_to_service(row)

    def find_open_by_table(
        self, tenant_id: TenantId, unit_id: UnitId, table_id: DiningTableId
    ) -> TableService | None:
        """L-TS6 — pelo índice parcial dos abertos, que garante um só."""
        with self._engine.connect() as connection:
            row = connection.execute(
                select(table_services).where(
                    table_services.c.tenant_id == tenant_id,
                    table_services.c.unit_id == unit_id,
                    table_services.c.table_id == table_id,
                    table_services.c.closed_at.is_(None),
                )
            ).one_or_none()
        return None if row is None else mappers.row_to_service(row)

    def list_open(self, tenant_id: TenantId, unit_id: UnitId) -> tuple[TableService, ...]:
        """Pelo índice parcial dos abertos, que é também o que os lista."""
        with self._engine.connect() as connection:
            rows = connection.execute(
                select(table_services).where(
                    table_services.c.tenant_id == tenant_id,
                    table_services.c.unit_id == unit_id,
                    table_services.c.closed_at.is_(None),
                )
            ).all()
        return tuple(mappers.row_to_service(row) for row in rows)
