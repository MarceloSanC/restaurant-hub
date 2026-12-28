"""Use case: mudar o papel e as unidades de uma conta do restaurante (issue #328).

Até aqui o acesso de uma conta era o da criação. Quatro regras (ADR 0.0.0035):

1. **Não se concede o que não se detém, dos dois lados.** O ator precisa do requisito de
   *criar* a conta como ela **ficaria** (`required_permissions_for_role` do papel novo,
   em cada unidade nova) — a mesma regra de `CreateUserUseCase` — e também como ela
   **está**. Sem a segunda metade, um gerente rebaixaria o dono, ou tiraria alguém de
   uma unidade em que ele não atua.
2. **Ninguém muda o próprio acesso.**
3. **O restaurante não fica sem dono com conta ativa.** O caso alcançável é o do admin da
   plataforma agindo como dono, sozinho ou ao mesmo tempo que um dono rebaixa outro.
4. **Acesso que diminui derruba as sessões** da conta (`User.loses_access`), na mesma
   unidade de trabalho da mudança. A decisão de acesso relê a conta a cada pedido, então
   a mudança em si vale na requisição seguinte, sem esperar o access token vencer.

**Autoriza antes de qualquer outra instrução** (ADR 0.0.0020 §Decision 3) com
`view_users`: é o que se pode exigir antes de conhecer a conta alvo. O requisito inteiro,
que depende dela, vem em seguida.

**Conta de outro restaurante e conta inexistente são a mesma recusa**
(`UserNotVisibleError`, 403 de corpo constante).

**Tudo o que decide é lido dentro da unidade, depois da fila do restaurante**
(`lock_access_changes`) — ao contrário dos outros use cases, que checam antes de abrir a
unidade (ADR 2.6.0001 §2). Dois pedidos simultâneos se decidem em sequência: o segundo vê
o que o primeiro gravou, inclusive se o primeiro tirou o acesso de quem pede o segundo.

**Auditoria**: uma linha de log por mudança gravada, com ids e papéis, sem e-mail (não há
tabela de auditoria no projeto, como no ADR 0.0.0029 §7).
"""

import logging
from collections.abc import Sequence

from restaurant_hub.features.identity.application.dtos.account_status import AccountStatus
from restaurant_hub.features.identity.application.dtos.commands import (
    UpdateUserAccessCommand,
)
from restaurant_hub.features.identity.application.dtos.results import (
    UserSummaryResult,
    to_user_summary_result,
)
from restaurant_hub.features.identity.application.errors import (
    LastOwnerError,
    OwnAccessChangeError,
    TenantScopeRequiredError,
    UserNotVisibleError,
)
from restaurant_hub.features.identity.application.ports.out.action_authorizer import (
    ActionAuthorizer,
    required_permissions_for_role,
)
from restaurant_hub.features.identity.application.ports.out.password_setup_token_repository import (
    PasswordSetupTokenRepository,
)
from restaurant_hub.features.identity.application.ports.out.session_repository import (
    SessionRepository,
)
from restaurant_hub.features.identity.application.ports.out.unit_of_work import UnitOfWork
from restaurant_hub.features.identity.application.ports.out.unit_repository import (
    UnitRepository,
)
from restaurant_hub.features.identity.application.ports.out.user_repository import (
    UserRepository,
)
from restaurant_hub.features.identity.application.use_cases._unit_links import link_units
from restaurant_hub.features.identity.application.use_cases.authorize_action import (
    authorize_requirement,
)
from restaurant_hub.features.identity.domain.entities.user import User
from restaurant_hub.features.identity.domain.value_objects.identifiers import (
    RestaurantId,
    UnitId,
)
from restaurant_hub.features.identity.domain.value_objects.permission import Permission
from restaurant_hub.features.identity.domain.value_objects.role import Role
from restaurant_hub.shared.application.ports.out.clock import Clock

_log = logging.getLogger(__name__)


class UpdateUserAccessUseCase:
    """Muda papel e unidades de uma conta, na fila de edições do restaurante."""

    def __init__(  # noqa: PLR0913 — grafo de dependências, não parâmetros de chamada
        self,
        users: UserRepository,
        units: UnitRepository,
        sessions: SessionRepository,
        tokens: PasswordSetupTokenRepository,
        clock: Clock,
        unit_of_work: UnitOfWork,
        authorizer: ActionAuthorizer,
    ) -> None:
        self._users = users
        self._units = units
        self._sessions = sessions
        self._tokens = tokens
        self._clock = clock
        self._unit_of_work = unit_of_work
        self._authorizer = authorizer

    def execute(self, command: UpdateUserAccessCommand) -> UserSummaryResult:
        """Aplica a mudança e devolve a conta como ficou.

        Raises:
            InvalidAccessTokenError, PermissionDeniedError, TenantScopeRequiredError,
                TenantNotVisibleError, UnitScopeRequiredError, UnitNotVisibleError: o
                ator não detém o requisito sobre a conta como está ou como ficaria.
            OwnAccessChangeError: a conta alvo é a do próprio ator.
            UserNotVisibleError: a conta não existe ou é de outro restaurante.
            LastOwnerError: não sobraria dono com conta ativa.
        """
        authorize_requirement(
            self._authorizer,
            command.actor_id,
            frozenset({Permission.VIEW_USERS}),
            tenant_id=command.tenant_id,
            acting_tenant_id=command.acting_tenant_id,
        )

        if command.user_id == command.actor_id:
            raise OwnAccessChangeError()
        if command.tenant_id is None:
            # A autorização já recusa; aqui o tipo se estreita sem confiar nela.
            raise TenantScopeRequiredError("<sem restaurante>")

        with self._unit_of_work.transaction():
            self._users.lock_access_changes(command.tenant_id)
            result, change = self._apply(command, command.tenant_id)

        # Depois do commit: o log não afirma mudança que foi desfeita.
        _log.info(
            "acesso editado: ator=%s conta=%s restaurante=%s %s",
            command.actor_id,
            result.id,
            command.tenant_id,
            change,
        )
        return result

    def _apply(
        self, command: UpdateUserAccessCommand, tenant_id: RestaurantId
    ) -> tuple[UserSummaryResult, str]:
        """Decide e grava, já na vez do restaurante. Devolve o result e a descrição do log."""
        account = self._users.find_by_id(command.user_id)
        if account is None or account.tenant_id != tenant_id:
            raise UserNotVisibleError(command.actor_id, command.user_id)
        # Casado com a conta aqui: o port não promete o filtro (`UserRepository`, nota 3).
        memberships = tuple(
            m for m in self._users.list_memberships(account.id) if m.user_id == account.id
        )
        self._authorize_over(command, account.role, [m.unit_id for m in memberships])

        role = account.role if command.role is None else command.role
        unit_ids = (
            [m.unit_id for m in memberships]
            if command.unit_ids is None
            # Sem repetição: cada id é uma autorização, feita com a fila do restaurante presa.
            else list(dict.fromkeys(command.unit_ids))
        )
        self._authorize_over(command, role, unit_ids)
        changed = account.change_role(role)
        if account.role is Role.OWNER and changed.role is not Role.OWNER:
            self._assert_another_active_owner(account, tenant_id)

        changed_memberships = link_units(changed, unit_ids, self._units)
        revoked = account.loses_access(changed, memberships, changed_memberships)
        # Sessões antes da conta, a mesma ordem de `SetPasswordWithTokenUseCase`: na ordem
        # inversa, os dois sobre a mesma conta ao mesmo tempo se travariam mutuamente.
        if revoked:
            self._sessions.revoke_all_for_user(account.id, self._clock.now())
        self._users.update_access(changed, changed_memberships)

        pending = account.id in self._tokens.list_users_with_open_invitation([account.id])
        result = to_user_summary_result(
            changed,
            changed_memberships,
            AccountStatus.PENDING if pending else AccountStatus.ACTIVE,
        )
        change = (
            f"papel={account.role.value}->{changed.role.value} "
            f"unidades={len(memberships)}->{len(changed_memberships)} "
            f"sessoes_revogadas={revoked}"
        )
        return result, change

    def _authorize_over(
        self, command: UpdateUserAccessCommand, role: Role, unit_ids: Sequence[UnitId]
    ) -> None:
        """O requisito de criar uma conta com este papel nestas unidades (regra 1).

        Sem unidade, só quem enxerga o restaurante inteiro passa: conta sem vínculo é
        assunto do dono, como na criação.
        """
        authorize_requirement(
            self._authorizer,
            command.actor_id,
            required_permissions_for_role(role),
            tenant_id=command.tenant_id,
            unit_ids=unit_ids,
            acting_tenant_id=command.acting_tenant_id,
        )

    def _assert_another_active_owner(self, account: User, tenant_id: RestaurantId) -> None:
        others = {
            user.id
            for user in self._users.list_by_tenant(tenant_id)
            if user.role is Role.OWNER and user.id != account.id
        }
        if not others - self._tokens.list_users_with_open_invitation(others):
            raise LastOwnerError()
