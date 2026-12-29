"""Use case: o dono liga e desliga os módulos do restaurante (Stage 13.6, ADR 13.6.0001).

Grava a escolha **inteira** sobre a versão que o editor viu (0 quando o restaurante nunca
gravou); outra versão é recusada pelo port. Exige `manage_tenant`, que só o dono detém — e o
admin da plataforma agindo como dono (ADR 0.0.0029).

Desligar só tira o módulo do menu: nenhuma rota consulta esta configuração.
"""

from restaurant_hub.features.identity.application.dtos.commands import (
    UpdateModuleSettingsCommand,
)
from restaurant_hub.features.identity.application.dtos.results import (
    ModuleSettingsResult,
    to_module_settings_result,
)
from restaurant_hub.features.identity.application.errors import TenantScopeRequiredError
from restaurant_hub.features.identity.application.ports.out.action_authorizer import (
    ActionAuthorizer,
)
from restaurant_hub.features.identity.application.ports.out.module_settings_repository import (
    ModuleSettingsRepository,
)
from restaurant_hub.features.identity.application.use_cases.authorize_action import (
    authorize_requirement,
)
from restaurant_hub.features.identity.domain.value_objects.permission import Permission
from restaurant_hub.features.identity.domain.value_objects.role import Role


class UpdateModuleSettingsUseCase:
    """Grava os módulos ligados do restaurante sob a versão otimista."""

    def __init__(
        self, module_settings: ModuleSettingsRepository, authorizer: ActionAuthorizer
    ) -> None:
        self._module_settings = module_settings
        self._authorizer = authorizer

    def execute(self, command: UpdateModuleSettingsCommand) -> ModuleSettingsResult:
        """Grava e devolve a configuração com a versão nova.

        Raises:
            InvalidAccessTokenError, PermissionDeniedError, TenantScopeRequiredError,
                TenantNotVisibleError: o ator não detém `manage_tenant` no restaurante do
                command.
            ModuleSettingsVersionConflictError: a versão gravada não é a esperada.
        """
        authorize_requirement(
            self._authorizer,
            command.actor_id,
            frozenset({Permission.MANAGE_TENANT}),
            tenant_id=command.tenant_id,
            acting_tenant_id=command.acting_tenant_id,
        )
        if command.tenant_id is None:
            # A autorização já recusa; aqui o tipo se estreita sem confiar nela.
            raise TenantScopeRequiredError(Role.PLATFORM_ADMIN.value)

        version = self._module_settings.save(
            command.tenant_id, command.settings, expected_version=command.expected_version
        )
        return to_module_settings_result(command.settings, version)
