"""Fake in-memory de `TillSubmissionRepository`; obedece L-TS1 a L-TS5 (suíte de contrato)."""

from datetime import datetime

from restaurant_hub.features.ordering.application.ports.out.till_submission_repository import (
    DueUnit,
    TillSubmissionRepository,
)
from restaurant_hub.features.ordering.domain.entities.till_submission import TillSubmission
from restaurant_hub.features.ordering.domain.value_objects.identifiers import (
    OrderId,
    TenantId,
    UnitId,
)
from restaurant_hub.features.ordering.domain.value_objects.order_status import OrderStatus
from tests.fakes.features.ordering.in_memory_store import InMemoryStore


class InMemoryTillSubmissionRepository:
    """Os envios em memória."""

    def __init__(self, store: InMemoryStore) -> None:
        self._store = store

    def find_by_order(
        self, tenant_id: TenantId, unit_id: UnitId, order_id: OrderId
    ) -> TillSubmission | None:
        return next((s for s in self._of(tenant_id, unit_id) if s.order_id == order_id), None)

    def save(self, submission: TillSubmission) -> bool:
        stored = self.find_by_order(submission.tenant_id, submission.unit_id, submission.order_id)
        if stored is None or stored.version != submission.version - 1:
            return False
        self._store.submissions[submission.order_id] = submission
        return True

    def list_due(
        self, tenant_id: TenantId, unit_id: UnitId, now: datetime
    ) -> tuple[TillSubmission, ...]:
        due = [
            (s.due_at, s.order_id, s)
            for s in self._of(tenant_id, unit_id)
            if s.due_at is not None and s.due_at <= now
        ]
        return tuple(submission for *_, submission in sorted(due, key=lambda item: item[:2]))

    def list_open(
        self, tenant_id: TenantId, unit_id: UnitId, now: datetime
    ) -> tuple[TillSubmission, ...]:
        orders = self._store.orders
        shown = [
            s
            for s in self._of(tenant_id, unit_id)
            if s.needs_attention(
                cancelled=orders[s.order_id].status is OrderStatus.CANCELLED, now=now
            )
        ]
        return tuple(sorted(shown, key=lambda s: (orders[s.order_id].placed_at, s.order_id)))

    def list_due_units(self, now: datetime) -> tuple[DueUnit, ...]:
        units = {
            (s.tenant_id, s.unit_id)
            for s in self._store.submissions.values()
            if s.due_at is not None and s.due_at <= now
        }
        return tuple(DueUnit(tenant, unit) for tenant, unit in sorted(units))

    def _of(self, tenant_id: TenantId, unit_id: UnitId) -> list[TillSubmission]:
        return [
            s
            for s in self._store.submissions.values()
            if (s.tenant_id, s.unit_id) == (tenant_id, unit_id)
        ]


_conforms: TillSubmissionRepository = InMemoryTillSubmissionRepository(InMemoryStore())
