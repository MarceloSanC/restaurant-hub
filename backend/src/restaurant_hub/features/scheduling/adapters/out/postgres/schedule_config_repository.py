"""Adapter Postgres de `ScheduleConfigRepository` — L-CF1, L-CF2 e L-CF3.

Leitura pela PK de `scheduling_settings`; a linha volta pelo mapper, que reidrata pelos
construtores e **não aplica default** (os defaults são do use case, `_inputs.py`). Tenant
sem linha devolve `None`.

**A gravação é otimista e atômica numa instrução** (Stage 4.8, ADR 4.8.0001 §2):

- `expected_version == 0` ("nunca gravada"): `INSERT … ON CONFLICT (tenant_id) DO NOTHING`
  na versão 1. Se a linha já existe, nada é inserido e a gravação é recusada.
- `expected_version >= 1`: `UPDATE … SET version = version + 1 WHERE tenant_id = :t AND
  version = :expected`. Duas gravações sobre a mesma versão: a segunda espera o lock de
  linha da primeira, relê o predicado (READ COMMITTED) e não casa mais.

Na recusa, a versão atual é lida **depois**, na mesma transação, só para o corpo do 409:
ela pode já ter mudado de novo, e o cliente relê de qualquer forma.
"""

from sqlalchemy import Connection, Engine, select
from sqlalchemy.dialects.postgresql import insert

from restaurant_hub.features.scheduling.adapters.out.postgres import mappers
from restaurant_hub.features.scheduling.adapters.out.postgres.tables import scheduling_settings
from restaurant_hub.features.scheduling.application.errors import (
    SchedulingSettingsVersionConflictError,
)
from restaurant_hub.features.scheduling.application.ports.out.schedule_config_repository import (
    SchedulingSettings,
    VersionedSchedulingSettings,
)
from restaurant_hub.features.scheduling.domain.value_objects.identifiers import TenantId

_NEVER_WRITTEN = 0


class PostgresScheduleConfigRepository:
    """Implementação PostgreSQL do port `ScheduleConfigRepository`."""

    def __init__(self, engine: Engine) -> None:
        self._engine = engine

    def find_settings(self, tenant_id: TenantId) -> SchedulingSettings | None:
        """A configuração gravada do tenant, ou `None` — nunca a de outro (L-CF1)."""
        found = self.find_versioned_settings(tenant_id)
        return found.settings if found is not None else None

    def find_versioned_settings(self, tenant_id: TenantId) -> VersionedSchedulingSettings | None:
        """A configuração gravada do tenant com a versão, ou `None` (L-CF2)."""
        with self._engine.connect() as connection:
            row = connection.execute(
                select(scheduling_settings).where(scheduling_settings.c.tenant_id == tenant_id)
            ).one_or_none()
        if row is None:
            return None
        return VersionedSchedulingSettings(
            settings=mappers.row_to_settings(row), version=row.version
        )

    def save_settings(
        self, tenant_id: TenantId, settings: SchedulingSettings, *, expected_version: int
    ) -> int:
        """Grava sobre `expected_version` e devolve a versão nova, ou recusa (L-CF3).

        Raises:
            SchedulingSettingsVersionConflictError: a versão gravada não é a esperada.
        """
        columns = mappers.settings_to_row(settings)
        with self._engine.begin() as connection:
            if expected_version == _NEVER_WRITTEN:
                written = connection.execute(
                    insert(scheduling_settings)
                    .values(tenant_id=tenant_id, version=1, **columns)
                    .on_conflict_do_nothing(index_elements=[scheduling_settings.c.tenant_id])
                    .returning(scheduling_settings.c.version)
                ).scalar_one_or_none()
            else:
                written = connection.execute(
                    scheduling_settings.update()
                    .where(
                        scheduling_settings.c.tenant_id == tenant_id,
                        scheduling_settings.c.version == expected_version,
                    )
                    .values(version=scheduling_settings.c.version + 1, **columns)
                    .returning(scheduling_settings.c.version)
                ).scalar_one_or_none()
            if written is None:
                raise SchedulingSettingsVersionConflictError(
                    expected_version, _current_version(connection, tenant_id)
                )
        return int(written)


def _current_version(connection: Connection, tenant_id: TenantId) -> int:
    """A versão gravada do tenant, ou 0 quando ele nunca gravou."""
    version = connection.execute(
        select(scheduling_settings.c.version).where(scheduling_settings.c.tenant_id == tenant_id)
    ).scalar_one_or_none()
    return int(version) if version is not None else _NEVER_WRITTEN
