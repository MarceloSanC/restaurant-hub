"""Use case: as contas do restaurante, com papel, unidades e situação (issue #328).

Quem convida precisa ver quem já aceitou. O dono recebe todas as contas do restaurante;
gerente e RH, a própria e as que têm vínculo com alguma unidade sua. A regra é da
entidade (`User.can_view_account`), como a de unidade em `GET /me`.

**Autoriza antes de qualquer outra instrução** (ADR 0.0.0020 §Decision 3) com
`view_users`, tenant-wide: a listagem não tem unidade a nomear, e o que cada um vê é o
filtro que vem depois (ADR 0.0.0035).

**Pendente é quem tem convite em aberto** (regra 6 de `PasswordSetupTokenRepository`).

Três leituras, qualquer que seja o tamanho da equipe, e nenhuma carrega credencial. Sem
paginação: a medição está no ADR 0.0.0035.
"""

from collections import defaultdict

from restaurant_hub.features.identity.application.dtos.account_status import AccountStatus
from restaurant_hub.features.identity.application.dtos.commands import ListUsersCommand
from restaurant_hub.features.identity.application.dtos.results import (
    UserSummaryResult,
    to_user_summary_result,
)
from restaurant_hub.features.identity.application.errors import (
    InvalidAccessTokenError,
    TenantScopeRequiredError,
)
from restaurant_hub.features.identity.application.ports.out.action_authorizer import (
    ActionAuthorizer,
)
from restaurant_hub.features.identity.application.ports.out.password_setup_token_repository import (
    PasswordSetupTokenRepository,
)
from restaurant_hub.features.identity.application.ports.out.user_repository import (
    UserRepository,
)
from restaurant_hub.features.identity.application.use_cases._owner_access import (
    effective_actor,
)
from restaurant_hub.features.identity.application.use_cases.authorize_action import (
    authorize_requirement,
)
from restaurant_hub.features.identity.domain.value_objects.identifiers import UserId
from restaurant_hub.features.identity.domain.value_objects.permission import Permission
from restaurant_hub.features.identity.domain.value_objects.unit_membership import (
    UnitMembership,
)


class ListUsersUseCase:
    """Lista as contas do restaurante do ator que ele enxerga."""

    def __init__(
        self,
        users: UserRepository,
        tokens: PasswordSetupTokenRepository,
        authorizer: ActionAuthorizer,
    ) -> None:
        self._users = users
        self._tokens = tokens
        self._authorizer = authorizer

    def execute(self, command: ListUsersCommand) -> tuple[UserSummaryResult, ...]:
        """As contas visíveis, em ordem de e-mail.

        Raises:
            InvalidAccessTokenError, PermissionDeniedError, TenantScopeRequiredError,
                TenantNotVisibleError: o ator não detém `view_users` no restaurante do
                command.
        """
        authorize_requirement(
            self._authorizer,
            command.actor_id,
            frozenset({Permission.VIEW_USERS}),
            tenant_id=command.tenant_id,
            acting_tenant_id=command.acting_tenant_id,
        )

        stored = self._users.find_by_id(command.actor_id)
        if stored is None:
            raise InvalidAccessTokenError()
        actor = effective_actor(stored, command.acting_tenant_id)
        if command.tenant_id is None:
            # A autorização já recusa; aqui o tipo se estreita sem confiar nela.
            raise TenantScopeRequiredError(actor.role.value)

        memberships: defaultdict[UserId, list[UnitMembership]] = defaultdict(list)
        for membership in self._users.list_memberships_by_tenant(command.tenant_id):
            memberships[membership.user_id].append(membership)
        visible = sorted(
            (
                account
                for account in self._users.list_by_tenant(command.tenant_id)
                if actor.can_view_account(account, memberships[actor.id], memberships[account.id])
            ),
            key=lambda account: account.email.value,
        )
        pending = self._tokens.list_users_with_open_invitation([account.id for account in visible])
        return tuple(
            to_user_summary_result(
                account,
                memberships[account.id],
                AccountStatus.PENDING if account.id in pending else AccountStatus.ACTIVE,
            )
            for account in visible
        )
