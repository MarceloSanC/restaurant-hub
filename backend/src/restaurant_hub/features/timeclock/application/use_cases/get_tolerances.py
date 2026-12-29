"""Use case: ler as tolerâncias do restaurante (Stage 7.4)."""

from restaurant_hub.features.timeclock.application.dtos.queries import GetTolerancesQuery
from restaurant_hub.features.timeclock.application.dtos.results import (
    ToleranceResult,
    to_tolerance_result,
)
from restaurant_hub.features.timeclock.application.ports.out.access_guard import (
    PERMISSION_MANAGE_TENANT,
    AccessGuard,
)
from restaurant_hub.features.timeclock.application.ports.out.tolerance_config_repository import (
    ToleranceConfigRepository,
)
from restaurant_hub.features.timeclock.application.use_cases._reading import tolerances_of


class GetTolerancesUseCase:
    """As gravadas, ou o default do domínio."""

    def __init__(self, config: ToleranceConfigRepository, guard: AccessGuard) -> None:
        self._config = config
        self._guard = guard

    def execute(self, query: GetTolerancesQuery) -> ToleranceResult:
        # Autorização do alvo antes de tudo (ADR 0.0.0020).
        self._guard.authorize_tenant(
            query.actor, PERMISSION_MANAGE_TENANT, tenant_id=query.tenant_id
        )
        return to_tolerance_result(tolerances_of(self._config, query.tenant_id))
