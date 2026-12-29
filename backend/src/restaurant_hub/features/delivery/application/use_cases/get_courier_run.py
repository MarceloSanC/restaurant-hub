"""Use case: o entregador vê a saída dele, sem login (Stage 12.4)."""

from restaurant_hub.features.delivery.application.dtos.queries import GetCourierRunQuery
from restaurant_hub.features.delivery.application.dtos.results import RunResult
from restaurant_hub.features.delivery.application.ports.out.delivery_repository import (
    DeliveryRepository,
)
from restaurant_hub.features.delivery.application.use_cases._courier_access import CourierAccess
from restaurant_hub.features.delivery.application.use_cases._run_results import run_result


class GetCourierRunUseCase:
    """As paradas na ordem, enquanto a saída está aberta."""

    def __init__(self, access: CourierAccess, deliveries: DeliveryRepository) -> None:
        self._access = access
        self._deliveries = deliveries

    def execute(self, query: GetCourierRunQuery) -> RunResult:
        """A saída do link.

        Raises:
            TooManyRequestsError, CourierLinkNotAvailableError: como em `CourierAccess.admit`.
        """
        # O link antes de tudo (ADR 12.4.0001).
        run = self._access.admit(query.credential)
        return run_result(self._deliveries, run)
