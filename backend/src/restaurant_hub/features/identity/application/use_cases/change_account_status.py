"""Use case: desativar e reativar a conta de alguém do restaurante (issue #259).

É ato **separado do desligamento** do funcionário: desligar em staff nunca chega aqui, e
desativar a conta não toca no registro nem no vínculo dele (ADR 3.8.0001 §4). As regras (ADR
0.0.0036):

1. **Dono e RH.** O requisito é `deactivate_users` em **cada** unidade da conta, e o papel do
   ator tem de alcançar o papel dela (`Role.can_deactivate`): o RH, gerente e funcionário.
   O admin da plataforma, no acesso como dono, vale como dono (ADR 0.0.0029).
2. **Ninguém desativa a própria conta**, e **o restaurante não fica sem dono que consiga
   entrar** — a mesma regra e a mesma fila da edição de acesso (ADR 0.0.0035 §4).
3. **As sessões caem na mesma unidade de trabalho.** O access token ainda não vencido para de
   valer na requisição seguinte, porque a decisão de acesso relê a conta
   (`_owner_access.effective_actor`).
4. **Reativar também revoga**: um login ou uma renovação simultâneos à desativação podem ter
   gravado uma sessão depois dela. Morta enquanto a conta está desativada, ela voltaria a
   valer sem ninguém ter entrado de novo.
5. **Pedir o estado que a conta já tem não faz nada** — nem derruba sessão de conta ativa.

O convite em aberto não é consumido: a conta convidada, desativada e reativada volta a ser
pendente. Enquanto desativada, quem o recusa é `SetPasswordWithTokenUseCase`.

**Autoriza antes de qualquer outra instrução** (ADR 0.0.0020 §Decision 3) com `view_users`,
e **lê tudo o que decide depois da fila**, como `UpdateUserAccessUseCase`, pelos mesmos
motivos. Conta de outro restaurante e conta inexistente são a mesma recusa.

**Auditoria**: uma linha de log por mudança gravada, sem e-mail.
"""

import logging

from restaurant_hub.features.identity.application.dtos.commands import (
    ChangeAccountStatusCommand,
)
from restaurant_hub.features.identity.application.dtos.results import (
    UserSummaryResult,
    to_user_summary_result,
)
from restaurant_hub.features.identity.application.errors import (
    OwnAccessChangeError,
    PermissionDeniedError,
    TenantScopeRequiredError,
    UserNotVisibleError,
)
from restaurant_hub.features.identity.application.ports.out.action_authorizer import (
    ActionAuthorizer,
)
from restaurant_hub.features.identity.application.ports.out.password_setup_token_repository import (
    PasswordSetupTokenRepository,
)
from restaurant_hub.features.identity.application.ports.out.session_repository import (
    SessionRepository,
)
from restaurant_hub.features.identity.application.ports.out.unit_of_work import UnitOfWork
from restaurant_hub.features.identity.application.ports.out.user_repository import (
    UserRepository,
)
from restaurant_hub.features.identity.application.use_cases._last_owner import (
    assert_another_active_owner,
)
from restaurant_hub.features.identity.application.use_cases.authorize_action import (
    authorize_requirement,
)
from restaurant_hub.features.identity.domain.value_objects.identifiers import RestaurantId
from restaurant_hub.features.identity.domain.value_objects.permission import Permission
from restaurant_hub.features.identity.domain.value_objects.role import Role
from restaurant_hub.shared.application.ports.out.clock import Clock

_log = logging.getLogger(__name__)


class ChangeAccountStatusUseCase:
    """Desativa ou reativa uma conta, na fila de edições do restaurante."""

    def __init__(  # noqa: PLR0913 — grafo de dependências, não parâmetros de chamada
        self,
        users: UserRepository,
        sessions: SessionRepository,
        tokens: PasswordSetupTokenRepository,
        clock: Clock,
        unit_of_work: UnitOfWork,
        authorizer: ActionAuthorizer,
    ) -> None:
        self._users = users
        self._sessions = sessions
        self._tokens = tokens
        self._clock = clock
        self._unit_of_work = unit_of_work
        self._authorizer = authorizer

    def execute(self, command: ChangeAccountStatusCommand) -> UserSummaryResult:
        """Aplica a mudança e devolve a conta como ficou.

        Raises:
            InvalidAccessTokenError, PermissionDeniedError, TenantScopeRequiredError,
                TenantNotVisibleError, UnitScopeRequiredError, UnitNotVisibleError: o
                ator não pode desativar esta conta.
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
            result, changed = self._apply(command, command.tenant_id)

        # Depois do commit: o log não afirma mudança que foi desfeita.
        if changed:
            _log.info(
                "conta %s: ator=%s conta=%s restaurante=%s",
                "reativada" if command.active else "desativada",
                command.actor_id,
                result.id,
                command.tenant_id,
            )
        return result

    def _apply(
        self, command: ChangeAccountStatusCommand, tenant_id: RestaurantId
    ) -> tuple[UserSummaryResult, bool]:
        """Decide e grava, já na vez do restaurante. Devolve o result e se algo mudou."""
        account = self._users.find_by_id(command.user_id)
        if account is None or account.tenant_id != tenant_id:
            raise UserNotVisibleError(command.actor_id, command.user_id)
        # Casado com a conta aqui: o port não promete o filtro (`UserRepository`, nota 3).
        memberships = tuple(
            m for m in self._users.list_memberships(account.id) if m.user_id == account.id
        )
        # Sem unidade, só quem enxerga o restaurante inteiro passa, como na edição.
        actor = authorize_requirement(
            self._authorizer,
            command.actor_id,
            frozenset({Permission.DEACTIVATE_USERS}),
            tenant_id=command.tenant_id,
            unit_ids=[m.unit_id for m in memberships],
            acting_tenant_id=command.acting_tenant_id,
        )
        if not actor.role.can_deactivate(account.role):
            raise PermissionDeniedError(actor.role.value, Permission.DEACTIVATE_USERS.value)

        changed = account.is_active is not command.active
        if changed:
            if not command.active and account.role is Role.OWNER:
                assert_another_active_owner(account, tenant_id, self._users, self._tokens)
            account = account.reactivate() if command.active else account.deactivate()
            # Sessões antes da conta: a ordem das travas de `UpdateUserAccessUseCase`.
            self._sessions.revoke_all_for_user(account.id, self._clock.now())
            self._users.update_active(account)

        pending = self._tokens.list_users_with_open_invitation([account.id])
        result = to_user_summary_result(
            account, memberships, has_open_invitation=account.id in pending
        )
        return result, changed
