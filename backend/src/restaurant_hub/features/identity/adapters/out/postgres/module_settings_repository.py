"""Adapter Postgres de `ModuleSettingsRepository` (Stage 13.6, ADR 13.6.0001).

A gravação é otimista e atômica numa instrução, na forma do ADR 4.8.0001 §2: `INSERT … ON
CONFLICT DO NOTHING` para a versão 0, `UPDATE … WHERE version = :expected` para as demais. Na
recusa, a versão atual é lida depois, na mesma transação, só para o corpo do 409.
"""

from sqlalchemy import Connection, Engine, select
from sqlalchemy.dialects.postgresql import insert

from restaurant_hub.features.identity.adapters.out.postgres import mappers
from restaurant_hub.features.identity.adapters.out.postgres.tables import module_settings
from restaurant_hub.features.identity.adapters.out.postgres.unit_connection import (
    for_read,
    for_write,
)
from restaurant_hub.features.identity.application.errors import (
    ModuleSettingsVersionConflictError,
)
from restaurant_hub.features.identity.application.ports.out.module_settings_repository import (
    VersionedModuleSettings,
)
from restaurant_hub.features.identity.domain.value_objects.identifiers import RestaurantId
from restaurant_hub.features.identity.domain.value_objects.module_settings import ModuleSettings

_NEVER_WRITTEN = 0


class PostgresModuleSettingsRepository:
    """Implementação PostgreSQL do port `ModuleSettingsRepository`."""

    def __init__(self, engine: Engine) -> None:
        self._engine = engine

    def find_by_restaurant(self, restaurant_id: RestaurantId) -> VersionedModuleSettings | None:
        with for_read(self._engine) as connection:
            row = connection.execute(
                select(module_settings).where(module_settings.c.restaurant_id == restaurant_id)
            ).one_or_none()
        return mappers.row_to_module_settings(row) if row is not None else None

    def save(
        self, restaurant_id: RestaurantId, settings: ModuleSettings, *, expected_version: int
    ) -> int:
        """Grava sobre `expected_version` ou levanta `ModuleSettingsVersionConflictError`."""
        with for_write(self._engine) as connection:
            written = self._write(connection, restaurant_id, settings, expected_version)
            if written is None:
                raise ModuleSettingsVersionConflictError(
                    expected_version, self._current_version(connection, restaurant_id)
                )
        return written

    # ---- núcleo sobre `Connection` (a mesma dentro ou fora da unidade de trabalho) ----

    def _write(
        self,
        connection: Connection,
        restaurant_id: RestaurantId,
        settings: ModuleSettings,
        expected_version: int,
    ) -> int | None:
        """A versão nova, ou `None` se a gravada não era a esperada."""
        columns = mappers.module_settings_to_row(settings)
        if expected_version == _NEVER_WRITTEN:
            return connection.execute(
                insert(module_settings)
                .values(restaurant_id=restaurant_id, version=1, **columns)
                .on_conflict_do_nothing(index_elements=[module_settings.c.restaurant_id])
                .returning(module_settings.c.version)
            ).scalar_one_or_none()
        return connection.execute(
            module_settings.update()
            .where(
                module_settings.c.restaurant_id == restaurant_id,
                module_settings.c.version == expected_version,
            )
            .values(version=module_settings.c.version + 1, **columns)
            .returning(module_settings.c.version)
        ).scalar_one_or_none()

    def _current_version(self, connection: Connection, restaurant_id: RestaurantId) -> int:
        version = connection.execute(
            select(module_settings.c.version).where(
                module_settings.c.restaurant_id == restaurant_id
            )
        ).scalar_one_or_none()
        return version if version is not None else _NEVER_WRITTEN
