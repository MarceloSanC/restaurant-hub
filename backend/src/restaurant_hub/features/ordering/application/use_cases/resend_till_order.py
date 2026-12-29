"""Use case: enviar de novo ao caixa um pedido que parou (Stage 11.5)."""

from restaurant_hub.features.ordering.application.dtos.commands import ResendTillOrderCommand
from restaurant_hub.features.ordering.application.errors import TillSubmissionConflictError
from restaurant_hub.features.ordering.application.ports.out.access_guard import (
    PERMISSION_OPERATE_ORDERING,
    AccessGuard,
)
from restaurant_hub.features.ordering.application.ports.out.order_repository import OrderRepository
from restaurant_hub.features.ordering.application.ports.out.till_submission_repository import (
    TillSubmissionRepository,
)
from restaurant_hub.features.ordering.application.use_cases._till_submissions import (
    seen_submission,
)
from restaurant_hub.shared.application.ports.out.clock import Clock


class ResendTillOrderUseCase:
    """Devolve o pedido à fila de envio; quem pede já conferiu que ele não está no caixa."""

    def __init__(
        self,
        submissions: TillSubmissionRepository,
        orders: OrderRepository,
        clock: Clock,
        guard: AccessGuard,
    ) -> None:
        self._submissions = submissions
        self._orders = orders
        self._clock = clock
        self._guard = guard

    def execute(self, command: ResendTillOrderCommand) -> None:
        """Grava a decisão sobre a versão que a pessoa viu.

        Raises:
            TillSubmissionNotFoundError: a unidade não tem este pedido no caixa.
            TillSubmissionConflictError: o envio andou depois que a pessoa o viu.
            TillResendRefusedError: o envio não parou, ou o pedido foi cancelado.
        """
        # Autorização do alvo antes de tudo (ADR 0.0.0020).
        self._guard.authorize(
            command.actor,
            PERMISSION_OPERATE_ORDERING,
            tenant_id=command.tenant_id,
            unit_id=command.unit_id,
        )
        submission, cancelled = seen_submission(
            self._submissions,
            self._orders,
            command.tenant_id,
            command.unit_id,
            command.order_id,
            command.expected_version,
        )
        changed = submission.resend(cancelled=cancelled, at=self._clock.now())
        if not self._submissions.save(changed):
            raise TillSubmissionConflictError
