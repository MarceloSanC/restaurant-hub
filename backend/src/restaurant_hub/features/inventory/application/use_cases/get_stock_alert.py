"""Use case: o ator recebe o e-mail de reposição da unidade? (Stage 9.7)."""

from restaurant_hub.features.inventory.application.dtos.replenishment import (
    GetStockAlertQuery,
    StockAlertResult,
    to_stock_alert_result,
)
from restaurant_hub.features.inventory.application.ports.out.access_guard import (
    PERMISSION_MANAGE_STOCK,
    AccessGuard,
)
from restaurant_hub.features.inventory.application.ports.out.stock_alert_repository import (
    StockAlertRepository,
)


class GetStockAlertUseCase:
    """Lê a escolha da própria conta; quem nunca escolheu está desligado."""

    def __init__(self, alerts: StockAlertRepository, guard: AccessGuard) -> None:
        self._alerts = alerts
        self._guard = guard

    def execute(self, query: GetStockAlertQuery) -> StockAlertResult:
        """Devolve a escolha."""
        # Autorização do alvo antes de tudo (ADR 0.0.0020).
        scope = self._guard.authorize(
            query.actor,
            PERMISSION_MANAGE_STOCK,
            tenant_id=query.tenant_id,
            unit_id=query.unit_id,
        )
        subscribers = self._alerts.list_subscribers(query.tenant_id, query.unit_id)
        return to_stock_alert_result(scope.user_id in subscribers)
