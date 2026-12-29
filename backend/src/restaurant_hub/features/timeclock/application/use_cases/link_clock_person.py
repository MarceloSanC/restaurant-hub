"""Use case: ligar uma pessoa do relógio a um registro da unidade (Stage 7.4).

Ato humano: o nome não é único no cadastro, e o sistema não decide por ele. As marcações
antigas passam a contar na hora, porque o relatório é calculado na leitura.
"""

from restaurant_hub.features.timeclock.application.dtos.commands import LinkClockPersonCommand
from restaurant_hub.features.timeclock.application.errors import (
    ClockPersonNotFoundError,
    LinkedEmployeeNotFoundError,
)
from restaurant_hub.features.timeclock.application.ports.out.access_guard import (
    PERMISSION_MANAGE_STAFF,
    AccessGuard,
)
from restaurant_hub.features.timeclock.application.ports.out.clock_person_link_repository import (
    ClockPersonLinkRepository,
)
from restaurant_hub.features.timeclock.application.ports.out.staff_read_port import StaffReadPort
from restaurant_hub.features.timeclock.application.ports.out.time_record_repository import (
    TimeRecordRepository,
)
from restaurant_hub.features.timeclock.domain.entities.clock_person_link import ClockPersonLink


class LinkClockPersonUseCase:
    """Só quem já marcou o ponto na unidade, e só registro ativo dela."""

    def __init__(
        self,
        records: TimeRecordRepository,
        links: ClockPersonLinkRepository,
        staff: StaffReadPort,
        guard: AccessGuard,
    ) -> None:
        self._records = records
        self._links = links
        self._staff = staff
        self._guard = guard

    def execute(self, command: LinkClockPersonCommand) -> None:
        """Grava o vínculo; repetir o mesmo par não muda nada.

        Raises:
            ClockPersonNotFoundError: a pessoa não tem marcação guardada na unidade.
            LinkedEmployeeNotFoundError: o registro não existe ativo na unidade.
            ClockPersonAlreadyLinkedError: a pessoa já tem outro registro.
            EmployeeAlreadyLinkedError: o registro já tem outra pessoa.
        """
        # Autorização do alvo antes de tudo (ADR 0.0.0020).
        self._guard.authorize(
            command.actor,
            PERMISSION_MANAGE_STAFF,
            tenant_id=command.tenant_id,
            unit_id=command.unit_id,
        )
        tenant_id, unit_id, employee_id = command.tenant_id, command.unit_id, command.employee_id
        if command.person_ref not in self._records.list_person_refs(tenant_id, unit_id):
            raise ClockPersonNotFoundError
        found = self._staff.list_members(tenant_id, unit_id, frozenset({employee_id}))
        if not any(member.active for member in found):
            raise LinkedEmployeeNotFoundError(employee_id)
        self._links.add(ClockPersonLink(tenant_id, unit_id, command.person_ref, employee_id))
