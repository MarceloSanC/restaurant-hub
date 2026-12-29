"""Adapter Postgres de `TillSubmissionRepository` — L-TS1 a L-TS5 (ADR 11.5.0001).

Nenhum método segura transação além da própria instrução: a rede fica entre duas chamadas daqui.
"""

from datetime import datetime

from sqlalchemy import ColumnElement, Engine, Select, and_, func, or_, select

from restaurant_hub.features.ordering.adapters.out.postgres import mappers
from restaurant_hub.features.ordering.adapters.out.postgres.tables import orders, till_submissions
from restaurant_hub.features.ordering.application.ports.out.till_submission_repository import (
    DueUnit,
)
from restaurant_hub.features.ordering.domain.entities.till_submission import (
    OVERDUE_AFTER,
    TillSubmission,
)
from restaurant_hub.features.ordering.domain.value_objects.identifiers import (
    OrderId,
    TenantId,
    UnitId,
)
from restaurant_hub.features.ordering.domain.value_objects.order_status import OrderStatus
from restaurant_hub.features.ordering.domain.value_objects.till import TillState, TillTask

_table = till_submissions.c


class PostgresTillSubmissionRepository:
    """Implementação PostgreSQL do port `TillSubmissionRepository`."""

    def __init__(self, engine: Engine) -> None:
        self._engine = engine

    def find_by_order(
        self, tenant_id: TenantId, unit_id: UnitId, order_id: OrderId
    ) -> TillSubmission | None:
        """L-TS1 e L-TS5."""
        found = self._read(_of_unit(tenant_id, unit_id).where(_table.order_id == order_id))
        return found[0] if found else None

    def save(self, submission: TillSubmission) -> bool:
        """L-TS2 — a versão no `WHERE`: a segunda execução não acha a linha que viu."""
        with self._engine.begin() as connection:
            written = connection.execute(
                till_submissions.update()
                .where(
                    _table.tenant_id == submission.tenant_id,
                    _table.unit_id == submission.unit_id,
                    _table.order_id == submission.order_id,
                    _table.version == submission.version - 1,
                )
                .values(mappers.submission_to_row(submission))
            )
        return written.rowcount == 1

    def list_due(
        self, tenant_id: TenantId, unit_id: UnitId, now: datetime
    ) -> tuple[TillSubmission, ...]:
        """L-TS3."""
        due = _of_unit(tenant_id, unit_id).where(_table.due_at <= now)
        return self._read(due.order_by(_table.due_at, _table.order_id.collate("C")))

    def list_open(
        self, tenant_id: TenantId, unit_id: UnitId, now: datetime
    ) -> tuple[TillSubmission, ...]:
        """L-TS4 — a regra é a de `TillSubmission.needs_attention`; o contrato compara as duas."""
        return self._read(
            _of_unit(tenant_id, unit_id)
            .join(orders, orders.c.id == _table.order_id)
            .where(_needs_attention(now))
            .order_by(orders.c.placed_at, orders.c.id.collate("C"))
        )

    def list_due_units(self, now: datetime) -> tuple[DueUnit, ...]:
        """L-TS5 — pelo índice parcial dos que esperam o comando."""
        units = (
            select(_table.tenant_id, _table.unit_id).where(_table.due_at <= now).distinct()
        ).subquery()
        with self._engine.connect() as connection:
            rows = connection.execute(
                select(units).order_by(units.c.tenant_id.collate("C"), units.c.unit_id.collate("C"))
            )
            return tuple(DueUnit(TenantId(row.tenant_id), UnitId(row.unit_id)) for row in rows)

    def _read(self, query: Select[tuple[object, ...]]) -> tuple[TillSubmission, ...]:
        with self._engine.connect() as connection:
            return tuple(mappers.row_to_submission(row) for row in connection.execute(query))


def _of_unit(tenant_id: TenantId, unit_id: UnitId) -> Select[tuple[object, ...]]:
    return select(till_submissions).where(_table.tenant_id == tenant_id, _table.unit_id == unit_id)


def _needs_attention(now: datetime) -> ColumnElement[bool]:
    cancelled = orders.c.status == OrderStatus.CANCELLED.value
    to_remove = and_(
        _table.state.in_(_values(TillState.SENT, TillState.BY_HAND, TillState.UNCERTAIN)),
        _table.settled_task.is_distinct_from(TillTask.REMOVE_ORDER.value),
    )
    unsolved = or_(
        _table.state.in_(_values(TillState.FAILED, TillState.UNCERTAIN)),
        and_(_table.state == TillState.PENDING.value, _table.problem.is_not(None)),
        and_(
            _table.state == TillState.SENT.value,
            func.cardinality(_table.left_out) > 0,
            _table.settled_task.is_distinct_from(TillTask.TYPE_ITEMS.value),
        ),
        _table.due_at <= now - OVERDUE_AFTER,
    )
    return or_(and_(cancelled, to_remove), and_(~cancelled, unsolved))


def _values(*states: TillState) -> list[str]:
    return [state.value for state in states]
