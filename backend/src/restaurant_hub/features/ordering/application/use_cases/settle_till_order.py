"""Use case: alguém fez no caixa o que faltava (Stage 11.5)."""

from restaurant_hub.features.ordering.application.dtos.commands import SettleTillOrderCommand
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


class SettleTillOrderUseCase:
    """Tira o pedido da lista do caixa, com quem o resolveu."""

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

    def execute(self, command: SettleTillOrderCommand) -> None:
        """Grava a decisão sobre a versão que a pessoa viu.

        Raises:
            TillSubmissionNotFoundError: a unidade não tem este pedido no caixa.
            TillSubmissionConflictError: o envio andou depois que a pessoa o viu.
            TillTaskChangedError: não é isto que falta agora.
        """
        # Autorização do alvo antes de tudo (ADR 0.0.0020).
        scope = self._guard.authorize(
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
        changed = submission.settle(
            command.task, cancelled=cancelled, by=scope.user_id, at=self._clock.now()
        )
        if not self._submissions.save(changed):
            raise TillSubmissionConflictError
