"""Use case: ligar uma pessoa do relógio a um registro da unidade (Stage 7.4).

Ato humano: o nome não é único no cadastro, e o sistema não decide por ele. As marcações
antigas passam a contar na hora, porque o relatório é calculado na leitura.

Quem nunca marcou o ponto na unidade só o dono liga (ADR 7.5.0002): a lista do relógio é da
empresa, e nela pode estar a equipe de outra unidade.
"""

from restaurant_hub.features.timeclock.application.dtos.commands import LinkClockPersonCommand
from restaurant_hub.features.timeclock.application.errors import (
    ClockPersonNotFoundError,
    LinkedEmployeeNotFoundError,
)
from restaurant_hub.features.timeclock.application.ports.out.access_guard import (
    PERMISSION_MANAGE_STAFF,
    PERMISSION_MANAGE_TENANT,
    AccessGuard,
)
from restaurant_hub.features.timeclock.application.ports.out.clock_person_link_repository import (
    ClockPersonLinkRepository,
)
from restaurant_hub.features.timeclock.application.ports.out.clock_source_catalog import (
    ClockSourceCatalog,
)
from restaurant_hub.features.timeclock.application.ports.out.staff_read_port import StaffReadPort
from restaurant_hub.features.timeclock.application.ports.out.time_record_repository import (
    TimeRecordRepository,
)
from restaurant_hub.features.timeclock.application.ports.out.time_record_source import (
    TimeRecordSource,
)
from restaurant_hub.features.timeclock.application.ports.out.unit_timezone_port import (
    UnitTimezonePort,
)
from restaurant_hub.features.timeclock.application.use_cases._reading import clock_people
from restaurant_hub.features.timeclock.domain.entities.clock_person_link import ClockPersonLink


class LinkClockPersonUseCase:
    """Quem já marcou o ponto na unidade, ou quem o relógio conhece, a um registro ativo dela."""

    def __init__(  # noqa: PLR0913 — os dois lugares onde a pessoa pode estar, e o cadastro
        self,
        source: TimeRecordSource,
        catalog: ClockSourceCatalog,
        records: TimeRecordRepository,
        links: ClockPersonLinkRepository,
        staff: StaffReadPort,
        timezones: UnitTimezonePort,
        guard: AccessGuard,
    ) -> None:
        self._source = source
        self._catalog = catalog
        self._records = records
        self._links = links
        self._staff = staff
        self._timezones = timezones
        self._guard = guard

    def execute(self, command: LinkClockPersonCommand) -> None:
        """Grava o vínculo; repetir o mesmo par não muda nada.

        Raises:
            ClockPersonNotFoundError: a pessoa não tem marcação guardada na unidade e, se
                `before_first_punch`, o relógio também não a conhece.
            LinkedEmployeeNotFoundError: o registro não existe ativo na unidade.
            ClockPersonAlreadyLinkedError: a pessoa já tem outro registro.
            EmployeeAlreadyLinkedError: o registro já tem outra pessoa.
            TimeRecordSourceError: foi preciso ler o relógio e não deu.
            UnitTimezoneUnavailableError: idem, sem o fuso da unidade.
        """
        # Autorização do alvo antes de tudo (ADR 0.0.0020).
        self._guard.authorize(
            command.actor,
            PERMISSION_MANAGE_STAFF,
            tenant_id=command.tenant_id,
            unit_id=command.unit_id,
        )
        if command.before_first_punch:
            self._guard.authorize_tenant(
                command.actor, PERMISSION_MANAGE_TENANT, tenant_id=command.tenant_id
            )
        tenant_id, unit_id, employee_id = command.tenant_id, command.unit_id, command.employee_id
        if not self._is_known(command):
            raise ClockPersonNotFoundError
        found = self._staff.list_members(tenant_id, unit_id, frozenset({employee_id}))
        if not any(member.active for member in found):
            raise LinkedEmployeeNotFoundError(employee_id)
        self._links.add(ClockPersonLink(tenant_id, unit_id, command.person_ref, employee_id))

    def _is_known(self, command: LinkClockPersonCommand) -> bool:
        """O relógio só é lido quando as marcações guardadas não bastam."""
        tenant_id, unit_id = command.tenant_id, command.unit_id
        if command.person_ref in self._records.list_person_refs(tenant_id, unit_id):
            return True
        return command.before_first_punch and any(
            person.person_ref == command.person_ref
            for person in clock_people(
                self._source, self._catalog, self._timezones, tenant_id, unit_id
            )
        )
