"""Adapter Postgres de `ToleranceConfigRepository` — L-TC1 a L-TC3."""

from sqlalchemy import Engine, select
from sqlalchemy.dialects.postgresql import insert

from restaurant_hub.features.timeclock.adapters.out.postgres.tables import timeclock_settings
from restaurant_hub.features.timeclock.domain.value_objects.identifiers import TenantId
from restaurant_hub.features.timeclock.domain.value_objects.tolerance_config import (
    ToleranceConfig,
)


class PostgresToleranceConfigRepository:
    """Implementação PostgreSQL do port `ToleranceConfigRepository`."""

    def __init__(self, engine: Engine) -> None:
        self._engine = engine

    def find_tolerances(self, tenant_id: TenantId) -> ToleranceConfig | None:
        """L-TC1."""
        with self._engine.connect() as connection:
            row = connection.execute(
                select(timeclock_settings).where(timeclock_settings.c.tenant_id == tenant_id)
            ).one_or_none()
        return None if row is None else ToleranceConfig(row.late_minutes, row.early_leave_minutes)

    def save_tolerances(self, tenant_id: TenantId, tolerances: ToleranceConfig) -> None:
        """L-TC2."""
        values = {
            "late_minutes": tolerances.late_minutes,
            "early_leave_minutes": tolerances.early_leave_minutes,
        }
        with self._engine.begin() as connection:
            connection.execute(
                insert(timeclock_settings)
                .values(tenant_id=tenant_id, **values)
                .on_conflict_do_update(index_elements=["tenant_id"], set_=values)
            )
