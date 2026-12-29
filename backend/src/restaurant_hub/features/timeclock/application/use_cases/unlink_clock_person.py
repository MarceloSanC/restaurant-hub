"""Use case: desfazer o vínculo de uma pessoa do relógio (Stage 7.4)."""

from restaurant_hub.features.timeclock.application.dtos.commands import UnlinkClockPersonCommand
from restaurant_hub.features.timeclock.application.errors import ClockPersonLinkNotFoundError
from restaurant_hub.features.timeclock.application.ports.out.access_guard import (
    PERMISSION_MANAGE_STAFF,
    AccessGuard,
)
from restaurant_hub.features.timeclock.application.ports.out.clock_person_link_repository import (
    ClockPersonLinkRepository,
)


class UnlinkClockPersonUseCase:
    """As marcações continuam guardadas, sem identificação."""

    def __init__(self, links: ClockPersonLinkRepository, guard: AccessGuard) -> None:
        self._links = links
        self._guard = guard

    def execute(self, command: UnlinkClockPersonCommand) -> None:
        """Apaga o vínculo.

        Raises:
            ClockPersonLinkNotFoundError: o registro não estava ligado a ninguém do relógio.
        """
        # Autorização do alvo antes de tudo (ADR 0.0.0020).
        self._guard.authorize(
            command.actor,
            PERMISSION_MANAGE_STAFF,
            tenant_id=command.tenant_id,
            unit_id=command.unit_id,
        )
        if not self._links.remove(command.tenant_id, command.unit_id, command.employee_id):
            raise ClockPersonLinkNotFoundError
