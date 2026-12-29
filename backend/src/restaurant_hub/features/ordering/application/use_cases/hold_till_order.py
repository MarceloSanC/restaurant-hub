"""Use case: tirar um pedido da fila do caixa para digitá-lo (Stage 11.5)."""

from restaurant_hub.features.ordering.application.dtos.commands import HoldTillOrderCommand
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


class HoldTillOrderUseCase:
    """Para o envio **antes** de a pessoa digitar; o pedido fica na lista até ela o acertar."""

    def __init__(
        self,
        submissions: TillSubmissionRepository,
        orders: OrderRepository,
        guard: AccessGuard,
    ) -> None:
        self._submissions = submissions
        self._orders = orders
        self._guard = guard

    def execute(self, command: HoldTillOrderCommand) -> None:
        """Grava a decisão sobre a versão que a pessoa viu.

        Raises:
            TillSubmissionNotFoundError: a unidade não tem este pedido no caixa.
            TillSubmissionConflictError: o envio andou depois que a pessoa o viu.
            TillHoldRefusedError: ele não está mais à espera, ou foi cancelado.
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
        changed = submission.hold(cancelled=cancelled)
        if not self._submissions.save(changed):
            raise TillSubmissionConflictError
