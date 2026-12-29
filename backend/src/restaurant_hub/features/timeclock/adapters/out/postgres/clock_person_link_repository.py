"""Adapter Postgres de `ClockPersonLinkRepository` — L-LR1 a L-LR4.

As duas unicidades são do banco, e por isso valem entre gravações simultâneas. O adapter só
descobre, depois da recusa, se o par já era o mesmo (L-LR2) e qual das duas pontas estava
ocupada.
"""

from sqlalchemy import Engine, delete, select
from sqlalchemy.exc import IntegrityError

from restaurant_hub.features.timeclock.adapters.out.postgres.integrity_errors import (
    violated_constraint,
)
from restaurant_hub.features.timeclock.adapters.out.postgres.tables import (
    PK_CLOCK_PERSON_LINKS,
    UQ_CLOCK_PERSON_LINKS_EMPLOYEE,
    clock_person_links,
)
from restaurant_hub.features.timeclock.application.errors import (
    ClockPersonAlreadyLinkedError,
    EmployeeAlreadyLinkedError,
)
from restaurant_hub.features.timeclock.domain.entities.clock_person_link import ClockPersonLink
from restaurant_hub.features.timeclock.domain.value_objects.identifiers import (
    EmployeeId,
    PersonRef,
    TenantId,
    UnitId,
)


class PostgresClockPersonLinkRepository:
    """Implementação PostgreSQL do port `ClockPersonLinkRepository`."""

    def __init__(self, engine: Engine) -> None:
        self._engine = engine

    def list_links(self, tenant_id: TenantId, unit_id: UnitId) -> tuple[ClockPersonLink, ...]:
        """L-LR3."""
        with self._engine.connect() as connection:
            rows = connection.execute(
                select(clock_person_links).where(
                    clock_person_links.c.tenant_id == tenant_id,
                    clock_person_links.c.unit_id == unit_id,
                )
            ).all()
        return tuple(
            ClockPersonLink(
                tenant_id=TenantId(row.tenant_id),
                unit_id=UnitId(row.unit_id),
                person_ref=PersonRef(row.person_ref),
                employee_id=EmployeeId(row.employee_id),
            )
            for row in rows
        )

    def add(self, link: ClockPersonLink) -> None:
        """L-LR1 e L-LR2."""
        try:
            with self._engine.begin() as connection:
                connection.execute(
                    clock_person_links.insert().values(
                        tenant_id=link.tenant_id,
                        unit_id=link.unit_id,
                        person_ref=link.person_ref,
                        employee_id=link.employee_id,
                    )
                )
        except IntegrityError as error:
            constraint = violated_constraint(error)
            if constraint not in (PK_CLOCK_PERSON_LINKS, UQ_CLOCK_PERSON_LINKS_EMPLOYEE):
                raise
            if link in self.list_links(link.tenant_id, link.unit_id):
                return
            # `from None`: o texto do driver traz os valores da linha, e um deles é a referência.
            if constraint == PK_CLOCK_PERSON_LINKS:
                raise ClockPersonAlreadyLinkedError from None
            raise EmployeeAlreadyLinkedError(link.employee_id) from None

    def remove(self, tenant_id: TenantId, unit_id: UnitId, employee_id: EmployeeId) -> bool:
        """L-LR4."""
        with self._engine.begin() as connection:
            removed = connection.execute(
                delete(clock_person_links).where(
                    clock_person_links.c.tenant_id == tenant_id,
                    clock_person_links.c.unit_id == unit_id,
                    clock_person_links.c.employee_id == employee_id,
                )
            )
        return removed.rowcount > 0
