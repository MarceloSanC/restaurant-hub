"""Use case: as pessoas do relógio, para vincular (Stage 7.4, ADR 7.4.0002).

A lista do relógio é da **empresa**, e não da unidade. Por isso só aparece quem já marcou o
ponto nesta unidade: o gerente de uma não vê o nome da equipe da outra. Nome e matrícula são
lidos na hora e não são gravados.
"""

from restaurant_hub.features.timeclock.application.dtos.queries import ListClockPeopleQuery
from restaurant_hub.features.timeclock.application.dtos.results import (
    ClockPeopleResult,
    ClockPersonResult,
)
from restaurant_hub.features.timeclock.application.ports.out.access_guard import (
    PERMISSION_MANAGE_STAFF,
    AccessGuard,
)
from restaurant_hub.features.timeclock.application.ports.out.clock_person_link_repository import (
    ClockPersonLinkRepository,
)
from restaurant_hub.features.timeclock.application.ports.out.clock_source_catalog import (
    ClockSourceCatalog,
)
from restaurant_hub.features.timeclock.application.ports.out.time_record_repository import (
    TimeRecordRepository,
)
from restaurant_hub.features.timeclock.application.ports.out.time_record_source import (
    ClockPerson,
    ClockSourceRef,
    TimeRecordSource,
)
from restaurant_hub.features.timeclock.application.ports.out.unit_timezone_port import (
    UnitTimezonePort,
)
from restaurant_hub.features.timeclock.application.use_cases._reading import zone_of


class ListClockPeopleUseCase:
    """Quem já marcou o ponto na unidade, com o nome do relógio e o vínculo atual."""

    def __init__(  # noqa: PLR0913 — a fonte e os dois conjuntos gravados que ela cruza
        self,
        source: TimeRecordSource,
        catalog: ClockSourceCatalog,
        records: TimeRecordRepository,
        links: ClockPersonLinkRepository,
        timezones: UnitTimezonePort,
        guard: AccessGuard,
    ) -> None:
        self._source = source
        self._catalog = catalog
        self._records = records
        self._links = links
        self._timezones = timezones
        self._guard = guard

    def execute(self, query: ListClockPeopleQuery) -> ClockPeopleResult:
        """As pessoas, por nome; as que o relógio não conhece mais vêm no fim, sem nome.

        Raises:
            TimeRecordSourceError: um relógio da unidade não pôde ser lido.
            UnitTimezoneUnavailableError: sem o fuso da unidade.
        """
        # Autorização do alvo antes de tudo (ADR 0.0.0020).
        self._guard.authorize(
            query.actor,
            PERMISSION_MANAGE_STAFF,
            tenant_id=query.tenant_id,
            unit_id=query.unit_id,
        )
        tenant_id, unit_id = query.tenant_id, query.unit_id
        zone = zone_of(self._timezones, tenant_id, unit_id)
        known: dict[str, ClockPerson] = {}
        without_document = 0
        for source in self._catalog.list_unit_sources(tenant_id, unit_id):
            for person in self._source.list_people(
                ClockSourceRef(tenant_id, source.source_id, zone.key)
            ):
                if person.person_ref is None:
                    without_document += 1
                else:
                    known.setdefault(person.person_ref, person)
        linked = {
            link.person_ref: link.employee_id for link in self._links.list_links(tenant_id, unit_id)
        }
        people = [
            ClockPersonResult(
                person_ref=ref,
                name=known[ref].name if ref in known else None,
                registration=known[ref].registration if ref in known else None,
                employee_id=linked.get(ref),
            )
            for ref in self._records.list_person_refs(tenant_id, unit_id)
        ]
        people.sort(key=lambda p: (p.name is None, (p.name or "").casefold(), p.person_ref))
        return ClockPeopleResult(people=tuple(people), without_document=without_document)
