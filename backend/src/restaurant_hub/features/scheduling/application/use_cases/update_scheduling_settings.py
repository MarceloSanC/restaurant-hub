"""Use case: gravar a configuração de escala do restaurante (Stage 4.8, ADR 4.8.0001).

Grava a configuração **inteira** — calendário, validação e o aviso de publicação (Stage 4.6)
— sobre a versão que o editor viu (0 quando o tenant nunca gravou); outra versão é recusada
pelo port (`SchedulingSettingsVersionConflictError`, L-CF3). Os valores chegam como value
objects, já validados pelos construtores do domínio; nenhuma política nem default novos.

**Vale dali para frente** (ADR 4.8.0001 §5): a escala criada depois nasce no calendário
gravado; a avaliação seguinte, de qualquer escala, usa a validação gravada; a escala já
gravada guarda o calendário em que nasceu (ADR 4.1.0009), e nenhuma é migrada. A violação
que só existe porque a validação mudou não recusa nem pede aceite numa publicação que não a
introduziu (ADR 4.3.0001) — isso é do `publish`, que compara antes e depois com a mesma
configuração. A transição de calendário é declarada, não preenchida (§6).
"""

from restaurant_hub.features.scheduling.application.dtos.commands import (
    UpdateSchedulingSettingsCommand,
)
from restaurant_hub.features.scheduling.application.dtos.results import (
    SchedulingSettingsResult,
    to_scheduling_settings_result,
)
from restaurant_hub.features.scheduling.application.ports.out.access_guard import (
    PERMISSION_MANAGE_SCHEDULE_SETTINGS,
    AccessGuard,
)
from restaurant_hub.features.scheduling.application.ports.out.schedule_config_repository import (
    ScheduleConfigRepository,
    SchedulingSettings,
)
from restaurant_hub.features.scheduling.application.use_cases._inputs import require_version


class UpdateSchedulingSettingsUseCase:
    """Grava a configuração do restaurante sob a versão otimista."""

    def __init__(self, config: ScheduleConfigRepository, guard: AccessGuard) -> None:
        self._config = config
        self._guard = guard

    def execute(self, command: UpdateSchedulingSettingsCommand) -> SchedulingSettingsResult:
        """Grava e devolve a configuração com a versão nova.

        Raises:
            InvalidScheduleRequestError: `expected_version` não é inteiro `>= 0`.
            SchedulingSettingsVersionConflictError: a versão gravada não é a esperada.
        """
        # (0) Autorização do alvo antes de tudo (ADR 4.3.0002 §3) — o restaurante inteiro.
        self._guard.authorize_tenant(
            command.actor, PERMISSION_MANAGE_SCHEDULE_SETTINGS, tenant_id=command.tenant_id
        )
        expected_version = require_version(command.expected_version)
        settings = SchedulingSettings(
            calendar=command.calendar,
            validation=command.validation,
            notify_on_publish=command.notify_on_publish,
        )
        version = self._config.save_settings(
            command.tenant_id, settings, expected_version=expected_version
        )
        return to_scheduling_settings_result(settings, version)
