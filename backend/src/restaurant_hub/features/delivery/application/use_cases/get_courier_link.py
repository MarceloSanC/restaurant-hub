"""Use case: saber se a saída tem um link do entregador valendo (ADR 12.4.0001)."""

from restaurant_hub.features.delivery.application.dtos.queries import GetCourierLinkQuery
from restaurant_hub.features.delivery.application.dtos.results import CourierLinkResult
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


class GetCourierLinkUseCase:
    """Desde quando o link vale. O valor não volta: o banco só guarda a impressão digital."""

    def __init__(
        self, runs: DeliveryRunRepository, links: CourierLinkRepository, guard: AccessGuard
    ) -> None:
        self._runs = runs
        self._links = links
        self._guard = guard

    def execute(self, query: GetCourierLinkQuery) -> CourierLinkResult:
        """O instante em que o link vigente foi gerado, ou nada se nenhum abre a saída.

        Raises:
            RunNotFoundError: a saída não existe na unidade.
        """
        # Autorização do alvo antes de tudo (ADR 0.0.0020).
        self._guard.authorize(
            query.actor,
            PERMISSION_MANAGE_DELIVERIES,
            tenant_id=query.tenant_id,
            unit_id=query.unit_id,
        )
        run = existing_run(self._runs, query.tenant_id, query.unit_id, query.run_id)
        link = self._links.find_by_run(query.tenant_id, query.unit_id, query.run_id)
        return CourierLinkResult(
            issued_at=link.issued_at if link is not None and link.opens(run) else None
        )
