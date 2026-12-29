"""Use case: a pessoa troca ou apaga o próprio nome na conta (issue #437, ADR 0.0.0039).

**Não autoriza, por exclusão nomeada** no inventário do ADR 0.0.0020, da mesma espécie de
`GET /me`: o token verificado é a autoridade e o único alvo é o próprio ator. O
alcance é vigiado do mesmo jeito: só o router de identity e o composition root o nomeiam.

Fail-closed nos fatos do token, como a leitura: conta que sumiu ou foi desativada é 401, e
restaurante diferente do gravado é 403. No acesso como dono, a conta é a do admin, a mesma que
`GET /me` mostra. Outra pessoa não edita o nome de ninguém: não há alvo no command.
"""

from restaurant_hub.features.identity.application.dtos.commands import ChangeMyNameCommand
from restaurant_hub.features.identity.application.errors import (
    InvalidAccessTokenError,
    TenantNotVisibleError,
)
from restaurant_hub.features.identity.application.ports.out.user_repository import (
    UserRepository,
)
from restaurant_hub.features.identity.application.use_cases._owner_access import (
    effective_actor,
)


class ChangeMyNameUseCase:
    """Grava o nome da conta do token, ou o apaga."""

    def __init__(self, users: UserRepository) -> None:
        self._users = users

    def execute(self, command: ChangeMyNameCommand) -> None:
        """Troca o nome; `None` apaga.

        Raises:
            InvalidAccessTokenError: o sujeito do token não existe mais ou está desativado, ou o
                token age como dono e a conta não é mais `platform_admin` (401).
            TenantNotVisibleError: o tenant do token não é o da conta gravada (403).
        """
        stored = self._users.find_by_id(command.actor_id)
        if stored is None:
            raise InvalidAccessTokenError()
        user = effective_actor(stored, command.acting_tenant_id)
        if user.tenant_id != command.token_tenant_id:
            raise TenantNotVisibleError(user.tenant_id, str(command.token_tenant_id))
        self._users.set_name(user.id, command.name)
