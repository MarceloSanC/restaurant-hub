"""Use case: a plataforma corrige o e-mail de um dono que ainda não definiu a senha (issue #451).

Convite digitado errado deixava o restaurante com um dono que ninguém alcança: a redefinição
pública vai para o mesmo endereço, e provisionar de novo cria um segundo restaurante. Aqui a
conta pendente muda de e-mail, sem conta nem restaurante novo (ADR 0.0.0040).

1. **Só conta pendente de dono, no restaurante do path.** Quem já definiu a senha é uma pessoa
   com acesso, e trocar o e-mail dela seria tomar a conta. O que não é dono deste restaurante é
   404: a plataforma já lista restaurantes e donos, então não há o que esconder dela.
2. **Nenhum link enviado antes sobrevive**, nem o de redefinição: quem recebeu o convite errado
   pode ter pedido uma pela rota pública.
3. **E-mail de outra conta é o mesmo 409 dos convites**, checado depois de a conta se mostrar
   pendente. O papel que chega aqui já obtém essa resposta em `POST /restaurants`.
4. **O endereço igual ao gravado reenvia o convite.** É também a saída quando o envio falha:
   repetir o pedido.

**A ordem das escritas decide as corridas.** O convite é invalidado primeiro, e a contagem é a
prova de que a conta ainda está pendente: se a pessoa define a senha no mesmo instante, a linha do
token faz um dos dois esperar, e quem chega depois não acha convite aberto. O resto dos tokens cai
**depois** da troca do e-mail, para alcançar a redefinição que foi pedida com o endereço antigo
enquanto esta unidade corria (`RequestPasswordResetUseCase` relê o e-mail pelo outro lado).

O e-mail sai depois do commit, como em todo convite (ADR 2.6.0002 §3).
"""

import logging
from datetime import timedelta

from restaurant_hub.features.identity.application.dtos.commands import CorrectOwnerEmailCommand
from restaurant_hub.features.identity.application.dtos.results import UserResult, to_user_result
from restaurant_hub.features.identity.application.dtos.setup_tokens import SetupTokenPurpose
from restaurant_hub.features.identity.application.errors import (
    AccountNotPendingError,
    EmailAlreadyRegisteredError,
    UserNotFoundError,
)
from restaurant_hub.features.identity.application.ports.out.action_authorizer import (
    ActionAuthorizer,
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
    deliver_invitation,
    invitation_message,
    issue_setup_token,
)
from restaurant_hub.features.identity.application.use_cases.authorize_action import (
    authorize_requirement,
)
from restaurant_hub.features.identity.domain.entities.user import User
from restaurant_hub.features.identity.domain.value_objects.permission import Permission
from restaurant_hub.features.identity.domain.value_objects.role import Role
from restaurant_hub.shared.application.ports.out.clock import Clock
from restaurant_hub.shared.application.ports.out.email_sender import EmailSender
from restaurant_hub.shared.application.ports.out.id_generator import IdGenerator

_log = logging.getLogger(__name__)


class CorrectOwnerEmailUseCase:
    """Troca o e-mail de um dono pendente e manda um convite novo."""

    def __init__(  # noqa: PLR0913 — grafo de dependências, não parâmetros de chamada
        self,
        users: UserRepository,
        tokens: PasswordSetupTokenRepository,
        token_issuer: SetupTokenIssuer,
        email_sender: EmailSender,
        id_generator: IdGenerator,
        clock: Clock,
        invitation_ttl: timedelta,
        base_url: str,
        unit_of_work: UnitOfWork,
        authorizer: ActionAuthorizer,
    ) -> None:
        self._users = users
        self._tokens = tokens
        self._token_issuer = token_issuer
        self._email_sender = email_sender
        self._id_generator = id_generator
        self._clock = clock
        self._invitation_ttl = invitation_ttl
        self._base_url = base_url
        self._unit_of_work = unit_of_work
        self._authorizer = authorizer

    def execute(self, command: CorrectOwnerEmailCommand) -> UserResult:
        """Corrige, invalida os links anteriores e convida o endereço certo.

        Raises:
            InvalidAccessTokenError, PermissionDeniedError: o ator não pode agir como plataforma.
            UserNotFoundError: a conta não existe, não é dono, ou não é deste restaurante.
            AccountNotPendingError: a conta já definiu a senha ou está desativada.
            EmailAlreadyRegisteredError: o e-mail é de outra conta, em qualquer restaurante.
            InvitationNotSentError: o `EmailSender` falhou, com a correção já gravada.
        """
        authorize_requirement(
            self._authorizer,
            command.actor_id,
            frozenset({Permission.MANAGE_PLATFORM}),
            tenant_id=None,
            acting_tenant_id=command.acting_tenant_id,
        )

        with self._unit_of_work.transaction():
            self._users.lock_access_changes(command.restaurant_id)
            owner, link = self._correct(command)

        # Depois do commit. O log diz quem mexeu em qual conta, sem os endereços.
        _log.info(
            "e-mail de dono pendente corrigido: ator=%s conta=%s restaurante=%s",
            command.actor_id,
            owner.id,
            command.restaurant_id,
        )
        deliver_invitation(
            self._email_sender, invitation_message(owner.email.value, link), owner.id
        )
        return to_user_result(owner, ())

    def _correct(self, command: CorrectOwnerEmailCommand) -> tuple[User, str]:
        """Decide e grava, já na vez do restaurante. Devolve a conta como ficou e o link novo."""
        account = self._users.find_by_id(command.user_id)
        if (
            account is None
            or account.tenant_id != command.restaurant_id
            or account.role is not Role.OWNER
        ):
            raise UserNotFoundError(command.user_id)

        now = self._clock.now()
        opened = self._tokens.invalidate_all_for_user(
            account.id, now, purpose=SetupTokenPurpose.INVITATION
        )
        if opened == 0 or not account.is_active:
            raise AccountNotPendingError()

        if command.email != account.email and self._users.exists_by_email(command.email):
            raise EmailAlreadyRegisteredError(command.email.value)
        corrected = account.change_email(command.email)
        self._users.update_email(corrected)

        self._tokens.invalidate_all_for_user(account.id, now)
        invitation = issue_setup_token(
            self._token_issuer,
            self._id_generator,
            user_id=account.id,
            purpose=SetupTokenPurpose.INVITATION,
            now=now,
            ttl=self._invitation_ttl,
            base_url=self._base_url,
        )
        self._tokens.add(invitation.record)
        return corrected, invitation.link
