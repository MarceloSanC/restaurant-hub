"""Use case: os módulos ligados do restaurante, para o menu de todo papel (Stage 13.6).

A configuração gravada, com a versão; ou o default do domínio na versão 0, quando o restaurante
nunca gravou. Autoriza com `view_module_settings`, tenant-wide, que todo papel do restaurante
detém (ADR 13.6.0001).
"""

from restaurant_hub.features.identity.application.dtos.commands import GetModuleSettingsCommand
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
from restaurant_hub.features.identity.domain.value_objects.module_settings import ModuleSettings
from restaurant_hub.features.identity.domain.value_objects.permission import Permission
from restaurant_hub.features.identity.domain.value_objects.role import Role

_NEVER_WRITTEN_VERSION = 0


class GetModuleSettingsUseCase:
    """Lê os módulos ligados do restaurante do ator."""

    def __init__(
        self, module_settings: ModuleSettingsRepository, authorizer: ActionAuthorizer
    ) -> None:
        self._module_settings = module_settings
        self._authorizer = authorizer

    def execute(self, command: GetModuleSettingsCommand) -> ModuleSettingsResult:
        """A configuração vigente e a versão dela (0: o default, nunca gravada).

        Raises:
            InvalidAccessTokenError, PermissionDeniedError, TenantScopeRequiredError,
                TenantNotVisibleError: o ator não detém `view_module_settings` no restaurante
                do command.
        """
        authorize_requirement(
            self._authorizer,
            command.actor_id,
            frozenset({Permission.VIEW_MODULE_SETTINGS}),
            tenant_id=command.tenant_id,
            acting_tenant_id=command.acting_tenant_id,
        )
        if command.tenant_id is None:
            # A autorização já recusa; aqui o tipo se estreita sem confiar nela.
            raise TenantScopeRequiredError(Role.PLATFORM_ADMIN.value)

        stored = self._module_settings.find_by_restaurant(command.tenant_id)
        if stored is None:
            return to_module_settings_result(ModuleSettings.default(), _NEVER_WRITTEN_VERSION)
        return to_module_settings_result(stored.settings, stored.version)
