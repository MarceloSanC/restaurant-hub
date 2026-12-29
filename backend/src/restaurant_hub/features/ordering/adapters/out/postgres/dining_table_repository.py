"""Adapter Postgres de `DiningTableRepository` — L-DT1 a L-DT5. Uma transação por método."""

from collections.abc import Callable

from sqlalchemy import Engine, exists, select
from sqlalchemy.exc import IntegrityError

from restaurant_hub.features.ordering.adapters.out.postgres import mappers
from restaurant_hub.features.ordering.adapters.out.postgres.integrity_errors import violates
from restaurant_hub.features.ordering.adapters.out.postgres.locked_rows import locked_table
from restaurant_hub.features.ordering.adapters.out.postgres.tables import (
    UQ_DINING_TABLES_UNIT_NAME,
    dining_tables,
    table_services,
)
from restaurant_hub.features.ordering.application.errors import DuplicateTableNameError
from restaurant_hub.features.ordering.domain.entities.dining_table import DiningTable
from restaurant_hub.features.ordering.domain.value_objects.identifiers import (
    DiningTableId,
    TenantId,
    UnitId,
)
from restaurant_hub.features.ordering.domain.value_objects.table_code import TableCode


class PostgresDiningTableRepository:
    """Implementação PostgreSQL do port `DiningTableRepository`."""

    def __init__(self, engine: Engine) -> None:
        self._engine = engine

    def add(self, table: DiningTable) -> None:
        """L-DT1 — `INSERT` puro; a unicidade do nome é da constraint."""
        try:
            with self._engine.begin() as connection:
                connection.execute(dining_tables.insert().values(mappers.table_to_row(table)))
        except IntegrityError as error:
            raise _translate(error, table) from error

    def find_by_id(
        self, tenant_id: TenantId, unit_id: UnitId, table_id: DiningTableId
    ) -> DiningTable | None:
        """L-DT2."""
        with self._engine.connect() as connection:
            row = connection.execute(
                select(dining_tables).where(
                    dining_tables.c.tenant_id == tenant_id,
                    dining_tables.c.unit_id == unit_id,
                    dining_tables.c.id == table_id,
                )
            ).one_or_none()
        return None if row is None else mappers.row_to_table(row)

    def find_by_code(self, code: TableCode) -> DiningTable | None:
        """L-DT5 — sem restaurante no `WHERE`: `uq_dining_tables_code` garante uma linha só."""
        with self._engine.connect() as connection:
            row = connection.execute(
                select(dining_tables).where(dining_tables.c.code == code.value)
            ).one_or_none()
        return None if row is None else mappers.row_to_table(row)

    def list_by_unit(self, tenant_id: TenantId, unit_id: UnitId) -> tuple[DiningTable, ...]:
        """L-DT3 — colação `C` nas duas colunas, como nas listagens de staff (ADR 3.3.0003)."""
        with self._engine.connect() as connection:
            rows = connection.execute(
                select(dining_tables)
                .where(dining_tables.c.tenant_id == tenant_id, dining_tables.c.unit_id == unit_id)
                .order_by(dining_tables.c.name.collate("C"), dining_tables.c.id.collate("C"))
            ).all()
        return tuple(mappers.row_to_table(row) for row in rows)

    def change(
        self,
        tenant_id: TenantId,
        unit_id: UnitId,
        table_id: DiningTableId,
        decide: Callable[[DiningTable, bool], DiningTable],
    ) -> DiningTable:
        """L-DT4 — a mesa travada, e **depois** a pergunta se está ocupada."""
        with self._engine.begin() as connection:
            table = locked_table(connection, tenant_id, unit_id, table_id)
            occupied = connection.execute(
                select(
                    exists().where(
                        table_services.c.tenant_id == tenant_id,
                        table_services.c.unit_id == unit_id,
                        table_services.c.table_id == table_id,
                        table_services.c.closed_at.is_(None),
                    )
                )
            ).scalar_one()
            changed = decide(table, occupied)
            try:
                connection.execute(
                    dining_tables.update()
                    .where(dining_tables.c.id == table_id)
                    .values(name=changed.name, code=changed.code.value, active=changed.active)
                )
            except IntegrityError as error:
                raise _translate(error, changed) from error
        return changed


def _translate(error: IntegrityError, table: DiningTable) -> Exception:
    """A exceção de aplicação da constraint violada, ou o próprio erro."""
    if violates(error, UQ_DINING_TABLES_UNIT_NAME):
        return DuplicateTableNameError(table.name)
    return error
