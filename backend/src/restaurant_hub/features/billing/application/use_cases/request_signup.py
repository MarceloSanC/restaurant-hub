"""Use case: alguém pede para cadastrar o restaurante.

**Público, sem ator.** É exclusão nomeada da regra "todo use case autoriza" (ADR 0.0.0020): não há
quem autorizar. O que o protege é o limite de tentativas e o fato de que ele **não cria conta nem
restaurante**, só um cadastro à espera do e-mail (ADR 13.5.0001).

**O mesmo trabalho com e-mail livre e com e-mail usado** (ADR 13.5.0002): a mesma consulta, a
mesma gravação, um e-mail enviado. Só o texto muda, e só o dono da caixa o lê. O cadastro gravado
para um e-mail que já tem conta nunca se confirma, porque o link dele não sai daqui; some no prazo.

**A falha do envio é absorvida** e registrada só pelo tipo, sem o endereço, como no pedido de
redefinição de senha: a mensagem do provedor pode repetir o destinatário ou o link.
"""

import logging
from datetime import timedelta

from restaurant_hub.features.billing.application.dtos.commands import RequestSignupCommand
from restaurant_hub.features.billing.application.errors import (
    TermsVersionOutdatedError,
    TooManySignupsError,
)
from restaurant_hub.features.billing.application.ports.out.owner_accounts import OwnerAccounts
from restaurant_hub.features.billing.application.ports.out.signup_link_issuer import (
    SignupLinkIssuer,
)
from restaurant_hub.features.billing.application.ports.out.signup_repository import (
    SignupRepository,
)
from restaurant_hub.features.billing.application.use_cases._signup_messages import (
    account_exists_message,
    confirmation_message,
)
from restaurant_hub.features.billing.domain.entities.signup import Signup
from restaurant_hub.features.billing.domain.value_objects.identifiers import TenantId
from restaurant_hub.features.billing.domain.value_objects.signup_limits import SignupLimits
from restaurant_hub.shared.application.ports.out.clock import Clock
from restaurant_hub.shared.application.ports.out.email_sender import EmailMessage, EmailSender
from restaurant_hub.shared.application.ports.out.id_generator import IdGenerator

_log = logging.getLogger(__name__)


class RequestSignupUseCase:
    """Grava o cadastro pendente e envia um e-mail, sem dizer a quem pediu o que encontrou."""

    def __init__(  # noqa: PLR0913 — grafo de dependências, não parâmetros de chamada
        self,
        signups: SignupRepository,
        accounts: OwnerAccounts,
        link_issuer: SignupLinkIssuer,
        email_sender: EmailSender,
        id_generator: IdGenerator,
        clock: Clock,
        limits: SignupLimits,
        link_ttl: timedelta,
        terms_version: str,
        base_url: str,
    ) -> None:
        self._signups = signups
        self._accounts = accounts
        self._link_issuer = link_issuer
        self._email_sender = email_sender
        self._id_generator = id_generator
        self._clock = clock
        self._limits = limits
        self._link_ttl = link_ttl
        self._terms_version = terms_version
        self._base_url = base_url

    def execute(self, command: RequestSignupCommand) -> None:
        """Registra o pedido. Não devolve nada, e nenhuma recusa depende de haver conta.

        Raises:
            TermsVersionOutdatedError: a versão aceita não é a que está em vigor.
            InvalidSignupError: nome ou e-mail inválido.
            TooManySignupsError: a origem ou o e-mail passou do limite.
        """
        if command.accepted_terms_version != self._terms_version:
            raise TermsVersionOutdatedError()
        email = self._accounts.check_email(command.owner_email)
        link = self._link_issuer.issue()
        now = self._clock.now()
        signup = Signup(
            tenant_id=TenantId(str(self._id_generator.next_id())),
            restaurant_name=command.restaurant_name,
            owner_name=command.owner_name,
            owner_email=email.address,
            terms_version=self._terms_version,
            accepted_at=now,
            link_fingerprint=link.fingerprint,
            expires_at=now + self._link_ttl,
        )
        if not self._signups.register(signup, origin=command.origin, limits=self._limits):
            raise TooManySignupsError()
        self._send(
            account_exists_message(email.address, self._base_url)
            if email.has_account
            else confirmation_message(email.address, self._base_url, link.value),
            signup,
        )

    def _send(self, message: EmailMessage, signup: Signup) -> None:
        try:
            self._email_sender.send(message)
        except Exception as exc:  # o port não fixa o tipo da falha: é do adapter
            failure = type(exc)
            _log.error(
                "e-mail de cadastro não enviado (falha absorvida): cadastro=%s erro=%s",
                signup.tenant_id,
                f"{failure.__module__}.{failure.__qualname__}",
            )
