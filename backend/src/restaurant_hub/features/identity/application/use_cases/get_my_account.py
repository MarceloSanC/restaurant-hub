"""Use case: a própria conta do login autenticado — restaurante e unidades que enxerga.

Nasce na issue #258 (ADR 0.0.0026). O token carrega o sujeito e o tenant, não as
unidades, e toda rota de staff e de escala é por `unit_id`: sem esta leitura o login
não descobre pela API onde atua.

**As unidades são as do tenant que a conta enxerga**, pela regra de visibilidade de
identity, numa cópia só (`User.can_view_unit`; ADR 0.0.0020 §Decision 3): o dono,
todas as do tenant; gerente, RH e funcionário, as dos seus vínculos. O
`platform_admin` não tem tenant cujas unidades listar e recebe nenhuma. Enxergar a
unidade não é ter registro de funcionário nela — "minha escala" responde vazio onde
não há (concept 4.3, divergência 10).

**Não autoriza, por exclusão nomeada** no inventário do ADR 0.0.0020: o token
verificado é a autoridade e o único alvo é o próprio ator — o command não declara
outro. Por confiar que quem o monta leu o token, o **alcance** é vigiado: só o router
de identity e o composition root o importam (`test_use_cases_authorize.py`).

**Fail-closed nos dois fatos do token** (ADR 0.0.0005): sujeito que não existe mais é
credencial inválida (401, a mesma tradução de `authorize_at_boundary`); tenant do
token diferente do gravado é negado (403), como no passo 3 do
`AuthorizeActionUseCase`. O que se devolve é sempre o gravado.

**Na sessão de acesso como dono** (issue #282, ADR 0.0.0029) a conta é a do admin
agindo como dono do restaurante do token: papel `owner`, aquele restaurante e todas
as unidades dele, mais o admin em `impersonated_by`. A conta gravada ainda precisa ser
`platform_admin` (`effective_actor`, a mesma regra da decisão de acesso).
"""

from restaurant_hub.features.identity.application.dtos.commands import GetMyAccountCommand
from restaurant_hub.features.identity.application.dtos.results import (
    MyAccountResult,
    to_my_account_result,
)
from restaurant_hub.features.identity.application.errors import (
    InvalidAccessTokenError,
    TenantNotVisibleError,
)
from restaurant_hub.features.identity.application.ports.out.restaurant_repository import (
    RestaurantRepository,
)
from restaurant_hub.features.identity.application.ports.out.unit_repository import (
    UnitRepository,
)
from restaurant_hub.features.identity.application.ports.out.user_repository import (
    UserRepository,
)
from restaurant_hub.features.identity.application.use_cases._owner_access import (
    effective_actor,
)


class GetMyAccountUseCase:
    """Devolve a conta do token, o restaurante dela e as unidades que ela enxerga."""

    def __init__(
        self,
        users: UserRepository,
        restaurants: RestaurantRepository,
        units: UnitRepository,
    ) -> None:
        self._users = users
        self._restaurants = restaurants
        self._units = units

    def execute(self, command: GetMyAccountCommand) -> MyAccountResult:
        """Lê a conta do sujeito do token.

        Raises:
            InvalidAccessTokenError: o sujeito do token não existe mais ou está
                desativado, ou o token age como dono e a conta não é mais
                `platform_admin` (401).
            TenantNotVisibleError: o tenant do token não é o da conta gravada (403).
        """
        stored = self._users.find_by_id(command.actor_id)
        if stored is None:
            raise InvalidAccessTokenError()
        user = effective_actor(stored, command.acting_tenant_id)
        impersonator = stored if command.acting_tenant_id is not None else None
        if user.tenant_id != command.token_tenant_id:
            raise TenantNotVisibleError(user.tenant_id, str(command.token_tenant_id))
        if user.tenant_id is None:
            return to_my_account_result(user, None, ())

        memberships = self._users.list_memberships(user.id)
        visible = sorted(
            (
                unit
                for unit in self._units.list_by_restaurant(user.tenant_id)
                if user.can_view_unit(unit, memberships)
            ),
            key=lambda unit: (unit.name, unit.id),
        )
        restaurant = self._restaurants.find_by_id(user.tenant_id)
        return to_my_account_result(user, restaurant, tuple(visible), impersonator)
