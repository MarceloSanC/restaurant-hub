"""O restaurante não fica sem dono que consiga entrar — uma cópia só.

Rebaixar um dono (`update_user_access`, issue #328) e desativar um dono
(`change_account_status`, issue #259) tiram o mesmo tipo de conta pela mesma regra
(ADR 0.0.0035 §4, ADR 0.0.0036). Vale só chamada **depois** de `lock_access_changes`: é a fila
que faz a resposta continuar certa até a gravação.
"""

from restaurant_hub.features.identity.application.errors import LastOwnerError
from restaurant_hub.features.identity.application.ports.out.password_setup_token_repository import (
    PasswordSetupTokenRepository,
)
from restaurant_hub.features.identity.application.ports.out.user_repository import (
    UserRepository,
)
from restaurant_hub.features.identity.domain.entities.user import User
from restaurant_hub.features.identity.domain.value_objects.identifiers import RestaurantId
from restaurant_hub.features.identity.domain.value_objects.role import Role


def assert_another_active_owner(
    account: User,
    tenant_id: RestaurantId,
    users: UserRepository,
    tokens: PasswordSetupTokenRepository,
) -> None:
    """Exige outro dono, além de `account`, que consiga entrar.

    Dono só convidado não conta (ainda não tem senha), nem dono desativado.

    Raises:
        LastOwnerError: não há outro.
    """
    others = {
        user.id
        for user in users.list_by_tenant(tenant_id)
        if user.role is Role.OWNER and user.is_active and user.id != account.id
    }
    if not others - tokens.list_users_with_open_invitation(others):
        raise LastOwnerError()
