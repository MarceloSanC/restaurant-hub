"""Use case: o `platform_admin` abre uma sessão que age como dono de um restaurante.

Issue #282, ADR 0.0.0029. O admin escolhe um restaurante no diretório da plataforma e
recebe um par de tokens no formato do login. A sessão emitida age com os poderes de
**dono** naquele tenant, em todas as unidades, e em nenhum outro.

**O token não se passa por um dono real.** O `sub` é o próprio admin; o papel é
`owner`, o tenant é o restaurante escolhido e a claim `act` (RFC 8693 §4.1) identifica
o admin. Nada do que a sessão fizer é atribuído a um dono de verdade, e não existe
linha em `users` com papel de dono para o admin: a decisão de acesso monta o principal
efetivo a partir da conta gravada (`_owner_access.effective_actor`).

**A sessão de refresh grava o restaurante** (`Session.acting_tenant_id`), para que a
rotação reemita o mesmo acesso, e não um token de admin. O logout com o refresh desta
sessão revoga só ela: a sessão de admin de onde o pedido saiu continua valendo.

**O acesso nasce de uma sessão de admin viva e não dura mais do que ela.** O pedido
traz a sessão do token (`sid`); se ela foi revogada (logout, reuso), expirou ou já é
de acesso, a credencial não vale (401). A sessão de acesso expira no instante da
sessão de origem, no máximo, e a rotação não a renova (`RefreshSessionUseCase`): um
access token de admin vazado não vira acesso de dias.

**Uma sessão de acesso não abre outra**: ela age como `owner`, que não detém
`manage_platform`, e a autorização (primeira instrução) a nega.

**Auditoria**: uma linha de log no início do acesso, com o admin, o restaurante, a
sessão e o instante. Não há tabela de auditoria no projeto; a linha da sessão também
fica, com `user_id`, `acting_tenant_id` e `issued_at`, até o expurgo de sessões.
"""

import logging
from datetime import timedelta

from restaurant_hub.features.identity.application.dtos.commands import (
    StartImpersonationCommand,
)
from restaurant_hub.features.identity.application.dtos.identifiers import SessionId
from restaurant_hub.features.identity.application.dtos.results import (
    AuthenticationResult,
    to_authentication_result,
)
from restaurant_hub.features.identity.application.dtos.session import Session
from restaurant_hub.features.identity.application.dtos.tokens import AccessTokenClaims
from restaurant_hub.features.identity.application.errors import (
    InvalidAccessTokenError,
    RestaurantNotFoundError,
)
from restaurant_hub.features.identity.application.ports.out.action_authorizer import (
    ActionAuthorizer,
)
from restaurant_hub.features.identity.application.ports.out.restaurant_repository import (
    RestaurantRepository,
)
from restaurant_hub.features.identity.application.ports.out.session_repository import (
    SessionRepository,
)
from restaurant_hub.features.identity.application.ports.out.token_issuer import TokenIssuer
from restaurant_hub.features.identity.application.ports.out.user_repository import (
    UserRepository,
)
from restaurant_hub.features.identity.application.use_cases._owner_access import (
    effective_actor,
)
from restaurant_hub.features.identity.application.use_cases.authorize_action import (
    authorize_requirement,
)
from restaurant_hub.features.identity.domain.value_objects.permission import Permission
from restaurant_hub.shared.application.ports.out.clock import Clock
from restaurant_hub.shared.application.ports.out.id_generator import IdGenerator

_log = logging.getLogger(__name__)


class StartImpersonationUseCase:
    """Emite a sessão de acesso do admin como dono de um restaurante."""

    # PLR0913: costura de injeção de dependência, como em `AuthenticateUserUseCase` —
    # seis ports, o autorizador e os dois TTLs, montados uma vez pelo composition root.
    def __init__(  # noqa: PLR0913
        self,
        users: UserRepository,
        restaurants: RestaurantRepository,
        sessions: SessionRepository,
        token_issuer: TokenIssuer,
        id_generator: IdGenerator,
        clock: Clock,
        access_token_ttl: timedelta,
        refresh_token_ttl: timedelta,
        authorizer: ActionAuthorizer,
    ) -> None:
        self._users = users
        self._restaurants = restaurants
        self._sessions = sessions
        self._token_issuer = token_issuer
        self._id_generator = id_generator
        self._clock = clock
        self._access_token_ttl = access_token_ttl
        self._refresh_token_ttl = refresh_token_ttl
        self._authorizer = authorizer

    def execute(self, command: StartImpersonationCommand) -> AuthenticationResult:
        """Abre a sessão de acesso e devolve o par de tokens.

        Raises:
            PermissionDeniedError: o ator não detém `manage_platform` — todo papel de
                restaurante e toda sessão que já é de acesso.
            RestaurantNotFoundError: o restaurante pedido não existe (404).
            InvalidAccessTokenError: a conta do ator sumiu entre a autorização e a
                emissão, ou a sessão de origem do token não está viva, não é dele ou
                já é de acesso.
        """
        authorize_requirement(
            self._authorizer,
            command.actor_id,
            frozenset({Permission.MANAGE_PLATFORM}),
            tenant_id=None,
            acting_tenant_id=command.acting_tenant_id,
        )

        now = self._clock.now()
        source = self._sessions.find_by_id(command.source_session_id)
        if (
            source is None
            or source.user_id != command.actor_id
            or source.acting_tenant_id is not None
            or not source.is_active(now)
        ):
            raise InvalidAccessTokenError()

        restaurant = self._restaurants.find_by_id(command.restaurant_id)
        if restaurant is None:
            raise RestaurantNotFoundError(command.restaurant_id)
        admin = self._users.find_by_id(command.actor_id)
        if admin is None:
            raise InvalidAccessTokenError()
        # A mesma regra da decisão de acesso: só uma conta `platform_admin` age como dono.
        owner = effective_actor(admin, restaurant.id)

        session_id = SessionId(str(self._id_generator.next_id()))
        access_token_expires_at = now + self._access_token_ttl
        refresh_token_expires_at = min(now + self._refresh_token_ttl, source.expires_at)

        issued_refresh = self._token_issuer.issue_refresh_token()
        access_token = self._token_issuer.issue_access_token(
            AccessTokenClaims(
                subject=admin.id,
                role=owner.role,
                tenant_id=owner.tenant_id,
                session_id=session_id,
                expires_at=access_token_expires_at,
                act_subject=admin.id,
            )
        )
        self._sessions.add(
            Session(
                id=session_id,
                user_id=admin.id,
                refresh_token_fingerprint=issued_refresh.fingerprint,
                issued_at=now,
                expires_at=refresh_token_expires_at,
                acting_tenant_id=restaurant.id,
            )
        )

        _log.info(
            "acesso como dono iniciado: admin=%s restaurante=%s sessao=%s em=%s",
            admin.id,
            restaurant.id,
            session_id,
            now.isoformat(),
        )

        return to_authentication_result(
            access_token=access_token,
            issued_refresh=issued_refresh,
            access_token_expires_at=access_token_expires_at,
            refresh_token_expires_at=refresh_token_expires_at,
            user_id=admin.id,
        )
