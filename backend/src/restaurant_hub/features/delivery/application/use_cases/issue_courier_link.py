"""Use case: gerar o link do entregador de uma saída, ou trocá-lo (ADR 12.4.0001)."""

from restaurant_hub.features.delivery.application.dtos.commands import IssueCourierLinkCommand
from restaurant_hub.features.delivery.application.dtos.results import IssuedCourierLinkResult
from restaurant_hub.features.delivery.application.ports.out.access_guard import (
    PERMISSION_MANAGE_DELIVERIES,
    AccessGuard,
)
from restaurant_hub.features.delivery.application.ports.out.courier_link_issuer import (
    CourierLinkIssuer,
)
from restaurant_hub.features.delivery.application.ports.out.courier_link_repository import (
    CourierLinkRepository,
)
from restaurant_hub.features.delivery.application.ports.out.delivery_run_repository import (
    DeliveryRunRepository,
)
from restaurant_hub.features.delivery.application.use_cases._records import existing_run
from restaurant_hub.features.delivery.domain.entities.courier_link import CourierLink
from restaurant_hub.shared.application.ports.out.clock import Clock


class IssueCourierLinkUseCase:
    """Sorteia um valor novo; o link anterior da saída deixa de valer na hora."""

    def __init__(
        self,
        runs: DeliveryRunRepository,
        links: CourierLinkRepository,
        issuer: CourierLinkIssuer,
        clock: Clock,
        guard: AccessGuard,
    ) -> None:
        self._runs = runs
        self._links = links
        self._issuer = issuer
        self._clock = clock
        self._guard = guard

    def execute(self, command: IssueCourierLinkCommand) -> IssuedCourierLinkResult:
        """Grava a impressão digital e devolve o valor, que não se lê de novo.

        Raises:
            RunNotFoundError: a saída não existe na unidade.
            RunAlreadyClosedError: a saída foi encerrada ou cancelada.
        """
        # Autorização do alvo antes de tudo (ADR 0.0.0020).
        self._guard.authorize(
            command.actor,
            PERMISSION_MANAGE_DELIVERIES,
            tenant_id=command.tenant_id,
            unit_id=command.unit_id,
        )
        run = existing_run(self._runs, command.tenant_id, command.unit_id, command.run_id)
        issued = self._issuer.issue()
        link = CourierLink.issue(run, issued.fingerprint, self._clock.now())
        self._links.save(link)
        return IssuedCourierLinkResult(courier_token=issued.token, issued_at=link.issued_at)
