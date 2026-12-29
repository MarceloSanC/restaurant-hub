"""Use case: o dono confirma o cadastro pelo link do e-mail, e o restaurante passa a existir.

**Público, sem ator.** É exclusão nomeada da regra "todo use case autoriza" (ADR 0.0.0020): a
autoridade é o link, que só chegou à caixa do dono.

**O teste é gravado antes do restaurante** (ADR 13.5.0001). São dois bounded contexts e nenhuma
transação os une (ADR 2.6.0002). Se a segunda parte falha, sobra o teste de um restaurante que não
existe, que ninguém lê, e o mesmo link completa o cadastro. Na ordem inversa sobraria um
restaurante sem prazo de teste, que nunca venceria.

**O que gasta o link é a conta criada.** Se o e-mail já tem conta, a recusa é a do link vencido; de
dois cliques simultâneos, identity só atende um.
"""

from restaurant_hub.features.billing.application.dtos.commands import ConfirmSignupCommand
from restaurant_hub.features.billing.application.dtos.results import ConfirmedSignupResult
from restaurant_hub.features.billing.application.errors import InvalidSignupLinkError
from restaurant_hub.features.billing.application.ports.out.owner_accounts import OwnerAccounts
from restaurant_hub.features.billing.application.ports.out.signup_link_issuer import (
    SignupLinkIssuer,
)
from restaurant_hub.features.billing.application.ports.out.signup_repository import (
    SignupRepository,
)
from restaurant_hub.features.billing.domain.entities.subscription import Subscription
from restaurant_hub.features.billing.domain.value_objects.billing_calendar import billing_date
from restaurant_hub.features.billing.domain.value_objects.plan import Plan
from restaurant_hub.shared.application.ports.out.clock import Clock


class ConfirmSignupUseCase:
    """Começa o teste, cria restaurante e dono, e entrega o link da senha."""

    def __init__(
        self,
        signups: SignupRepository,
        accounts: OwnerAccounts,
        link_issuer: SignupLinkIssuer,
        plan: Plan,
        clock: Clock,
    ) -> None:
        self._signups = signups
        self._accounts = accounts
        self._link_issuer = link_issuer
        self._plan = plan
        self._clock = clock

    def execute(self, command: ConfirmSignupCommand) -> ConfirmedSignupResult:
        """Confirma o cadastro; o teste conta a partir de hoje.

        Raises:
            InvalidSignupLinkError: link desconhecido, vencido ou já usado, ou e-mail que ganhou
                conta enquanto isso. Uma exceção para todos.
        """
        now = self._clock.now()
        signup = self._signups.find_by_fingerprint(self._link_issuer.fingerprint(command.token))
        if signup is None or not signup.is_open(now):
            raise InvalidSignupLinkError()
        if self._accounts.check_email(signup.owner_email).has_account:
            raise InvalidSignupLinkError()
        trial = Subscription.start_trial(
            signup.tenant_id, today=billing_date(now), trial_days=self._plan.trial_days
        )
        if not self._signups.confirm(signup.tenant_id, now, trial):
            raise InvalidSignupLinkError()
        return ConfirmedSignupResult(
            setup_link=self._accounts.open_restaurant(
                signup.tenant_id,
                name=signup.restaurant_name,
                owner_email=signup.owner_email,
                owner_name=signup.owner_name,
            )
        )
