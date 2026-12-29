"""Use case: revogar o link do entregador de uma saída (ADR 12.4.0001)."""

from restaurant_hub.features.delivery.application.dtos.commands import RevokeCourierLinkCommand
from restaurant_hub.features.delivery.application.ports.out.access_guard import (
    PERMISSION_MANAGE_DELIVERIES,
    AccessGuard,
)
from restaurant_hub.features.delivery.application.ports.out.courier_link_repository import (
    CourierLinkRepository,
)
from restaurant_hub.features.delivery.application.ports.out.delivery_run_repository import (
    DeliveryRunRepository,
)
from restaurant_hub.features.delivery.application.use_cases._records import existing_run


class RevokeCourierLinkUseCase:
    """O link deixa de valer na hora; a saída segue. Revogar de novo não falha."""

    def __init__(
        self, runs: DeliveryRunRepository, links: CourierLinkRepository, guard: AccessGuard
    ) -> None:
        self._runs = runs
        self._links = links
        self._guard = guard

    def execute(self, command: RevokeCourierLinkCommand) -> None:
        """Apaga o link.

        Raises:
            RunNotFoundError: a saída não existe na unidade.
        """
        # Autorização do alvo antes de tudo (ADR 0.0.0020).
        self._guard.authorize(
            command.actor,
            PERMISSION_MANAGE_DELIVERIES,
            tenant_id=command.tenant_id,
            unit_id=command.unit_id,
        )
        run = existing_run(self._runs, command.tenant_id, command.unit_id, command.run_id)
        self._links.delete(run.tenant_id, run.unit_id, run.id)
