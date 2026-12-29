"""Use case: emitir de novo o link de definição de senha de uma conta pendente (issue #451).

O link entregue em mãos sai uma vez só. Quem o perde e não lê e-mail ficava sem caminho. Aqui
quem poderia criar a conta emite outro, e o anterior deixa de valer (ADR 0.0.0040).

1. **O requisito é o de criar a conta como ela está**: o papel dela, em cada unidade dela
   (`required_permissions_for_role`), como na edição de acesso (ADR 0.0.0035). Quem passa já
   poderia criar a conta escolhendo a senha; o link não concede nada a mais.
2. **Menos para o admin agindo como dono sobre a conta de um dono.** Com o link ele entraria como o
   dono de verdade, sem a marca do acesso (ADR 0.0.0029), e transportaria a credencial dele (ADR
   0.0.0018). Para essa conta a plataforma tem `CorrectOwnerEmailUseCase`, que manda por e-mail.
3. **Só conta pendente e ativa.** Quem já definiu a senha usa a redefinição pública. O convite é
   invalidado primeiro, e a contagem prova que a conta ainda está pendente mesmo contra uma
   definição de senha simultânea.

O link volta no result com o prazo da entrega em mãos, qualquer que tenha sido o canal do
primeiro. O log não o leva.
"""

import logging
from datetime import timedelta

from restaurant_hub.features.identity.application.dtos.commands import ReissueSetupLinkCommand
from restaurant_hub.features.identity.application.dtos.results import SetupLinkResult
from restaurant_hub.features.identity.application.dtos.setup_tokens import SetupTokenPurpose
from restaurant_hub.features.identity.application.errors import (
    AccountNotPendingError,
    PermissionDeniedError,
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
from restaurant_hub.features.identity.application.ports.out.setup_token_issuer import (
    SetupTokenIssuer,
)
from restaurant_hub.features.identity.application.ports.out.unit_of_work import UnitOfWork
from restaurant_hub.features.identity.application.ports.out.user_repository import (
    UserRepository,
)
from restaurant_hub.features.identity.application.use_cases._invitation import (
    issue_setup_token,
)
from restaurant_hub.features.identity.application.use_cases.authorize_action import (
    authorize_requirement,
)
from restaurant_hub.features.identity.domain.value_objects.identifiers import RestaurantId
from restaurant_hub.features.identity.domain.value_objects.permission import Permission
from restaurant_hub.features.identity.domain.value_objects.role import Role
from restaurant_hub.shared.application.ports.out.clock import Clock
from restaurant_hub.shared.application.ports.out.id_generator import IdGenerator

_log = logging.getLogger(__name__)


class ReissueSetupLinkUseCase:
    """Emite outro link para uma conta do restaurante que ainda não definiu a senha."""

    def __init__(  # noqa: PLR0913 — grafo de dependências, não parâmetros de chamada
        self,
        users: UserRepository,
        tokens: PasswordSetupTokenRepository,
        token_issuer: SetupTokenIssuer,
        id_generator: IdGenerator,
        clock: Clock,
        handover_ttl: timedelta,
        base_url: str,
        unit_of_work: UnitOfWork,
        authorizer: ActionAuthorizer,
    ) -> None:
        self._users = users
        self._tokens = tokens
        self._token_issuer = token_issuer
        self._id_generator = id_generator
        self._clock = clock
        self._handover_ttl = handover_ttl
        self._base_url = base_url
        self._unit_of_work = unit_of_work
        self._authorizer = authorizer

    def execute(self, command: ReissueSetupLinkCommand) -> SetupLinkResult:
        """Invalida o link anterior e devolve o novo.

        Raises:
            InvalidAccessTokenError, PermissionDeniedError, TenantScopeRequiredError,
                TenantNotVisibleError, UnitScopeRequiredError, UnitNotVisibleError: o ator não
                poderia criar esta conta.
            UserNotVisibleError: a conta não existe ou é de outro restaurante.
            AccountNotPendingError: a conta já definiu a senha ou está desativada.
        """
        authorize_requirement(
            self._authorizer,
            command.actor_id,
            frozenset({Permission.VIEW_USERS}),
            tenant_id=command.tenant_id,
            acting_tenant_id=command.acting_tenant_id,
        )
        if command.tenant_id is None:
            # A autorização já recusa; aqui o tipo se estreita sem confiar nela.
            raise TenantScopeRequiredError("<sem restaurante>")

        with self._unit_of_work.transaction():
            self._users.lock_access_changes(command.tenant_id)
            link = self._reissue(command, command.tenant_id)

        # Depois do commit: quem emitiu para quem, sem o link.
        _log.info(
            "link de definição de senha reemitido: ator=%s conta=%s restaurante=%s",
            command.actor_id,
            command.user_id,
            command.tenant_id,
        )
        return SetupLinkResult(setup_link=link)

    def _reissue(self, command: ReissueSetupLinkCommand, tenant_id: RestaurantId) -> str:
        """Decide e grava, já na vez do restaurante."""
        account = self._users.find_by_id(command.user_id)
        if account is None or account.tenant_id != tenant_id:
            raise UserNotVisibleError(command.actor_id, command.user_id)
        # Casado com a conta aqui: o port não promete o filtro (`UserRepository`, nota 3).
        unit_ids = [
            m.unit_id for m in self._users.list_memberships(account.id) if m.user_id == account.id
        ]
        actor = authorize_requirement(
            self._authorizer,
            command.actor_id,
            required_permissions_for_role(account.role),
            tenant_id=command.tenant_id,
            unit_ids=unit_ids,
            acting_tenant_id=command.acting_tenant_id,
        )
        if command.acting_tenant_id is not None and account.role is Role.OWNER:
            raise PermissionDeniedError(actor.role.value, Permission.MANAGE_TENANT.value)

        now = self._clock.now()
        opened = self._tokens.invalidate_all_for_user(
            account.id, now, purpose=SetupTokenPurpose.INVITATION
        )
        if opened == 0 or not account.is_active:
            raise AccountNotPendingError()
        self._tokens.invalidate_all_for_user(account.id, now)
        issuance = issue_setup_token(
            self._token_issuer,
            self._id_generator,
            user_id=account.id,
            purpose=SetupTokenPurpose.INVITATION,
            now=now,
            ttl=self._handover_ttl,
            base_url=self._base_url,
        )
        self._tokens.add(issuance.record)
        return issuance.link
