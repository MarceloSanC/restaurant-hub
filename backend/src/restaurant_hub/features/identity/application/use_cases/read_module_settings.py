"""Use case: ler os módulos ligados de um restaurante, para outro bounded context.

Nasce na Stage 11.4 para a fachada (ADR 11.4.0001): a rota pública do pedido em mesa fecha quando
o restaurante desliga o módulo, e quem guarda a escolha é identity. Só leitura; quem nunca gravou
recebe o default do código, como em `GetModuleSettingsUseCase`.

Não autoriza e não recebe ator: só a fachada o chama, e é exclusão nomeada do inventário do ADR
0.0.0020. Restaurante desconhecido também recebe o default, e quem consome já o tirou de um dado
gravado.
"""

from restaurant_hub.features.identity.application.dtos.commands import ReadModuleSettingsCommand
from restaurant_hub.features.identity.application.dtos.results import (
    ModuleSettingsResult,
    to_module_settings_result,
)
from restaurant_hub.features.identity.application.ports.out.module_settings_repository import (
    ModuleSettingsRepository,
)
from restaurant_hub.features.identity.domain.value_objects.module_settings import ModuleSettings

_NEVER_WRITTEN_VERSION = 0


class ReadModuleSettingsUseCase:
    """Devolve a configuração vigente do restaurante pedido."""

    def __init__(self, module_settings: ModuleSettingsRepository) -> None:
        self._module_settings = module_settings

    def execute(self, command: ReadModuleSettingsCommand) -> ModuleSettingsResult:
        """Lê a configuração; a falha do repositório sobe como é."""
        stored = self._module_settings.find_by_restaurant(command.tenant_id)
        if stored is None:
            return to_module_settings_result(ModuleSettings.default(), _NEVER_WRITTEN_VERSION)
        return to_module_settings_result(stored.settings, stored.version)
