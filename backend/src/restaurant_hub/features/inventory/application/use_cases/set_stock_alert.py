"""Use case: ligar ou desligar o próprio e-mail de reposição da unidade (Stage 9.7)."""

from restaurant_hub.features.inventory.application.dtos.replenishment import (
    SetStockAlertCommand,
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


class SetStockAlertUseCase:
    """Cada pessoa liga o seu, e só o seu: o alvo é a conta do token (ADR 9.7.0001 §4)."""

    def __init__(self, alerts: StockAlertRepository, guard: AccessGuard) -> None:
        self._alerts = alerts
        self._guard = guard

    def execute(self, command: SetStockAlertCommand) -> StockAlertResult:
        """Grava e devolve a escolha; repetir não muda nada."""
        # Autorização do alvo antes de tudo (ADR 0.0.0020).
        scope = self._guard.authorize(
            command.actor,
            PERMISSION_MANAGE_STOCK,
            tenant_id=command.tenant_id,
            unit_id=command.unit_id,
        )
        self._alerts.save(
            command.tenant_id, command.unit_id, scope.user_id, enabled=command.enabled
        )
        return to_stock_alert_result(command.enabled)
