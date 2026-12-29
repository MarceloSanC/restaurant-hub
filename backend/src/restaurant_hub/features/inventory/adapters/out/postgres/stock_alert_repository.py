"""Adapter Postgres de `StockAlertRepository` — L-SA1 e L-SA2 (ADR 9.7.0001 §4)."""

from sqlalchemy import Engine, select
from sqlalchemy.dialects.postgresql import insert

from restaurant_hub.features.inventory.adapters.out.postgres.tables import (
    stock_alert_subscriptions as subscriptions,
)
from restaurant_hub.features.inventory.domain.value_objects.identifiers import TenantId, UnitId


class PostgresStockAlertRepository:
    """Implementação PostgreSQL do port `StockAlertRepository`."""

    def __init__(self, engine: Engine) -> None:
        self._engine = engine

    def save(self, tenant_id: TenantId, unit_id: UnitId, user_id: str, *, enabled: bool) -> None:
        """L-SA1 — a linha existe enquanto o aviso está ligado."""
        with self._engine.begin() as connection:
            if enabled:
                connection.execute(
                    insert(subscriptions)
                    .values(tenant_id=tenant_id, unit_id=unit_id, user_id=user_id)
                    .on_conflict_do_nothing()
                )
                return
            connection.execute(
                subscriptions.delete().where(
                    subscriptions.c.tenant_id == tenant_id,
                    subscriptions.c.unit_id == unit_id,
                    subscriptions.c.user_id == user_id,
                )
            )

    def list_subscribers(self, tenant_id: TenantId, unit_id: UnitId) -> frozenset[str]:
        """L-SA2."""
        with self._engine.connect() as connection:
            found = connection.scalars(
                select(subscriptions.c.user_id).where(
                    subscriptions.c.tenant_id == tenant_id, subscriptions.c.unit_id == unit_id
                )
            ).all()
        return frozenset(found)
