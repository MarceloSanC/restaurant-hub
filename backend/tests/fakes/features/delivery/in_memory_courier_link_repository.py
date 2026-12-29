"""Fake in-memory do `CourierLinkRepository`, sob as mesmas leis L-CL* do adapter Postgres."""

from restaurant_hub.features.delivery.application.ports.out.courier_link_repository import (
    CourierLinkRepository,
)
from restaurant_hub.features.delivery.domain.entities.courier_link import CourierLink
from restaurant_hub.features.delivery.domain.value_objects.identifiers import (
    RunId,
    TenantId,
    UnitId,
)


class InMemoryCourierLinkRepository:
    """Um link por saída, num dicionário."""

    def __init__(self) -> None:
        self.links: dict[RunId, CourierLink] = {}

    def save(self, link: CourierLink) -> None:
        self.links[link.run_id] = link

    def delete(self, tenant_id: TenantId, unit_id: UnitId, run_id: RunId) -> None:
        if self.find_by_run(tenant_id, unit_id, run_id) is not None:
            del self.links[run_id]

    def find_by_run(
        self, tenant_id: TenantId, unit_id: UnitId, run_id: RunId
    ) -> CourierLink | None:
        found = self.links.get(run_id)
        if found is None or (found.tenant_id, found.unit_id) != (tenant_id, unit_id):
            return None
        return found

    def find_by_fingerprint(self, fingerprint: str) -> CourierLink | None:
        return next((x for x in self.links.values() if x.fingerprint == fingerprint), None)


_conforms: CourierLinkRepository = InMemoryCourierLinkRepository()
