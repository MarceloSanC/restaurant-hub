"""Fake in-memory de `StockAlertRepository`; obedece L-SA1 e L-SA2 (suíte de contrato)."""

from restaurant_hub.features.inventory.application.ports.out.stock_alert_repository import (
    StockAlertRepository,
)
from restaurant_hub.features.inventory.domain.value_objects.identifiers import TenantId, UnitId


class InMemoryStockAlertRepository:
    """Quem ligou o aviso, em memória."""

    def __init__(self) -> None:
        self._subscribed: set[tuple[TenantId, UnitId, str]] = set()

    def save(self, tenant_id: TenantId, unit_id: UnitId, user_id: str, *, enabled: bool) -> None:
        if enabled:
            self._subscribed.add((tenant_id, unit_id, user_id))
        else:
            self._subscribed.discard((tenant_id, unit_id, user_id))

    def list_subscribers(self, tenant_id: TenantId, unit_id: UnitId) -> frozenset[str]:
        return frozenset(
            user_id
            for tenant, unit, user_id in self._subscribed
            if (tenant, unit) == (tenant_id, unit_id)
        )


_conforms: StockAlertRepository = InMemoryStockAlertRepository()
