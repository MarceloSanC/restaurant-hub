"""Use case: mudar as tolerâncias do restaurante (Stage 7.4).

Muda também a leitura do passado: nenhum resultado é gravado (`attendance.md` §5.3).
"""

from restaurant_hub.features.timeclock.application.dtos.commands import UpdateTolerancesCommand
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
from restaurant_hub.features.timeclock.domain.value_objects.tolerance_config import (
    ToleranceConfig,
)


class UpdateTolerancesUseCase:
    """Troca as duas de uma vez; de duas trocas, vale a última."""

    def __init__(self, config: ToleranceConfigRepository, guard: AccessGuard) -> None:
        self._config = config
        self._guard = guard

    def execute(self, command: UpdateTolerancesCommand) -> ToleranceResult:
        """As tolerâncias como ficaram.

        Raises:
            InvalidToleranceConfigError: fora de 0 a 120 minutos inteiros.
        """
        # Autorização do alvo antes de tudo (ADR 0.0.0020).
        self._guard.authorize_tenant(
            command.actor, PERMISSION_MANAGE_TENANT, tenant_id=command.tenant_id
        )
        tolerances = ToleranceConfig(command.late_minutes, command.early_leave_minutes)
        self._config.save_tolerances(command.tenant_id, tolerances)
        return to_tolerance_result(tolerances)
