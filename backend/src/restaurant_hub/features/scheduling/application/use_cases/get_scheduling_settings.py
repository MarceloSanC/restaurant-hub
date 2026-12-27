"""Use case: a configuração de escala vigente do restaurante (Stage 4.8, ADR 4.8.0001).

A gravada, com a versão; ou os defaults de domínio na versão 0, quando o tenant nunca
gravou — os mesmos que os outros use cases aplicam (`_inputs.py`). Tenant-wide: autoriza o
restaurante inteiro, com `view_schedule_settings`, que todo papel do restaurante detém (ADR
4.8.0001 §4, nota de 2026-12-27; issue #319).
"""

from restaurant_hub.features.scheduling.application.dtos.queries import (
    GetSchedulingSettingsQuery,
)
from restaurant_hub.features.scheduling.application.dtos.results import (
    SchedulingSettingsResult,
    to_scheduling_settings_result,
)
from restaurant_hub.features.scheduling.application.ports.out.access_guard import (
    PERMISSION_VIEW_SCHEDULE_SETTINGS,
    AccessGuard,
)
from restaurant_hub.features.scheduling.application.ports.out.schedule_config_repository import (
    ScheduleConfigRepository,
)
from restaurant_hub.features.scheduling.application.use_cases._inputs import (
    versioned_settings_of,
)


class GetSchedulingSettingsUseCase:
    """Lê a configuração do restaurante, com os defaults."""

    def __init__(self, config: ScheduleConfigRepository, guard: AccessGuard) -> None:
        self._config = config
        self._guard = guard

    def execute(self, query: GetSchedulingSettingsQuery) -> SchedulingSettingsResult:
        """A configuração vigente e a versão dela (0 para os defaults)."""
        # (0) Autorização do alvo antes de tudo (ADR 4.3.0002 §3) — o restaurante inteiro.
        self._guard.authorize_tenant(
            query.actor, PERMISSION_VIEW_SCHEDULE_SETTINGS, tenant_id=query.tenant_id
        )
        settings, version = versioned_settings_of(self._config, query.tenant_id)
        return to_scheduling_settings_result(settings, version)
