"""Fake in-memory de `ClockPersonLinkRepository` (L-LR1 a L-LR4)."""

from restaurant_hub.features.timeclock.application.errors import (
    ClockPersonAlreadyLinkedError,
    EmployeeAlreadyLinkedError,
)
from restaurant_hub.features.timeclock.application.ports.out.clock_person_link_repository import (
    ClockPersonLinkRepository,
)
from restaurant_hub.features.timeclock.domain.entities.clock_person_link import ClockPersonLink
from restaurant_hub.features.timeclock.domain.value_objects.identifiers import (
    EmployeeId,
    TenantId,
    UnitId,
)


class InMemoryClockPersonLinkRepository:
    """Os vínculos, com as duas unicidades conferidas na gravação."""

    def __init__(self) -> None:
        self._links: list[ClockPersonLink] = []

    def list_links(self, tenant_id: TenantId, unit_id: UnitId) -> tuple[ClockPersonLink, ...]:
        return tuple(
            link for link in self._links if (link.tenant_id, link.unit_id) == (tenant_id, unit_id)
        )

    def add(self, link: ClockPersonLink) -> None:
        unit = self.list_links(link.tenant_id, link.unit_id)
        if link in unit:
            return
        if any(other.person_ref == link.person_ref for other in unit):
            raise ClockPersonAlreadyLinkedError
        if any(other.employee_id == link.employee_id for other in unit):
            raise EmployeeAlreadyLinkedError(link.employee_id)
        self._links.append(link)

    def remove(self, tenant_id: TenantId, unit_id: UnitId, employee_id: EmployeeId) -> bool:
        for link in self.list_links(tenant_id, unit_id):
            if link.employee_id == employee_id:
                self._links.remove(link)
                return True
        return False


_conforms: ClockPersonLinkRepository = InMemoryClockPersonLinkRepository()
