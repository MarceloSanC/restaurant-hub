"""Use case: o dono pede a cobrança do próximo período e recebe a página de pagamento."""

from datetime import date, timedelta

from restaurant_hub.features.billing.application.dtos.commands import IssueChargeCommand
from restaurant_hub.features.billing.application.dtos.results import ChargeResult
from restaurant_hub.features.billing.application.errors import (
    ChargeRefusedError,
    MonthlyAmountNotDefinedError,
    OnlinePaymentNotConfiguredError,
    PaymentProviderUnavailableError,
    RestaurantNotFoundError,
)
from restaurant_hub.features.billing.application.ports.out.access_guard import (
    PERMISSION_MANAGE_TENANT,
    AccessGuard,
)
from restaurant_hub.features.billing.application.ports.out.charge_repository import (
    ChargeRepository,
)
from restaurant_hub.features.billing.application.ports.out.payment_provider import (
    Charge,
    ChargeRequest,
    ChargeStatus,
    PaymentProvider,
)
from restaurant_hub.features.billing.application.ports.out.restaurant_directory import (
    RestaurantDirectory,
)
from restaurant_hub.features.billing.application.ports.out.subscription_repository import (
    SubscriptionRepository,
)
from restaurant_hub.features.billing.application.use_cases._charge_settlement import (
    settle_paid_charge,
)
from restaurant_hub.features.billing.application.use_cases._payer import to_payer
from restaurant_hub.features.billing.domain.entities.charge import SubscriptionCharge
from restaurant_hub.features.billing.domain.value_objects.billing_calendar import billing_date
from restaurant_hub.features.billing.domain.value_objects.identifiers import TenantId
from restaurant_hub.features.billing.domain.value_objects.money import Money
from restaurant_hub.features.billing.domain.value_objects.plan import Plan
from restaurant_hub.shared.application.ports.out.clock import Clock
from restaurant_hub.shared.application.ports.out.id_generator import IdGenerator


class IssueChargeUseCase:
    """Uma cobrança pendente por restaurante, reaproveitada enquanto servir.

    A cobrança é gravada **antes** de ser pedida ao provedor. Se a resposta se perder no caminho, o
    pedido seguinte retoma a mesma referência em vez de cobrar duas vezes.
    """

    def __init__(  # noqa: PLR0913 — os ports do fluxo, um por colaborador
        self,
        subscriptions: SubscriptionRepository,
        restaurants: RestaurantDirectory,
        plan: Plan,
        clock: Clock,
        guard: AccessGuard,
        charges: ChargeRepository,
        id_generator: IdGenerator,
        provider: PaymentProvider | None,
    ) -> None:
        self._subscriptions = subscriptions
        self._restaurants = restaurants
        self._plan = plan
        self._clock = clock
        self._guard = guard
        self._charges = charges
        self._id_generator = id_generator
        self._provider = provider

    def execute(self, command: IssueChargeCommand) -> ChargeResult:
        """A cobrança a pagar. Repetir o pedido devolve a mesma, enquanto não vencer.

        Outro meio, valor ou pagador cancela a anterior e cria outra. Se a anterior já foi paga e
        o aviso não chegou, ela é registrada aqui, e nada novo é cobrado.

        Raises:
            OnlinePaymentNotConfiguredError: a plataforma não tem provedor.
            RestaurantNotFoundError: identity não conhece o restaurante.
            MonthlyAmountNotDefinedError: não há valor a cobrar.
            InvalidPayerError, ChargeRefusedError: dados de quem paga, ou o provedor os recusou.
            ChargeInProgressError: outro pedido do restaurante em curso.
            PaymentProviderUnavailableError: o provedor não respondeu.
        """
        # Autorização do alvo antes de tudo (ADR 0.0.0020).
        scope = self._guard.authorize_tenant(
            command.actor, PERMISSION_MANAGE_TENANT, tenant_id=command.tenant_id
        )
        if self._provider is None:
            raise OnlinePaymentNotConfiguredError
        payer = to_payer(command.payer_name, command.payer_tax_id, command.payer_email)
        amount = self._monthly_amount(command.tenant_id)
        with self._charges.issuing(command.tenant_id):
            pending = self._charges.find_pending(command.tenant_id)
            current = None if pending is None else self._current(self._provider, pending)
            if pending is not None and current is not None and current.status is ChargeStatus.PAID:
                settle_paid_charge(self._charges, current, self._plan, self._clock.now())
                return _to_result(pending, current)
            payer_reference = self._provider.register_payer(command.tenant_id, payer)
            if pending is not None:
                if (
                    current is not None
                    and current.status is ChargeStatus.OPEN
                    and pending.asks_the_same(payer_reference, command.method, amount)
                ):
                    return _to_result(pending, current)
                self._discard(self._provider, pending, current)
            charge = SubscriptionCharge(
                reference=str(self._id_generator.next_id()),
                tenant_id=command.tenant_id,
                requested_by=scope.user_id,
                payer_reference=payer_reference,
                method=command.method,
                amount=amount,
                due_on=self._due_on(command.tenant_id),
                created_at=self._clock.now(),
            )
            self._charges.add(charge)
            return _to_result(charge, self._issue(self._provider, charge))

    def _monthly_amount(self, tenant_id: TenantId) -> Money:
        restaurant = self._restaurants.find_restaurant(tenant_id)
        if restaurant is None:
            raise RestaurantNotFoundError(tenant_id)
        monthly = self._plan.monthly_amount(restaurant.unit_count)
        if not monthly:
            raise MonthlyAmountNotDefinedError
        return Money(monthly)

    def _due_on(self, tenant_id: TenantId) -> date:
        """O começo do próximo período, ou amanhã se ele já começou."""
        today = billing_date(self._clock.now())
        period = self._subscriptions.find_by_tenant(tenant_id).next_period(
            today, grace_days=self._plan.overdue_grace_days
        )
        return max(period.starts_on, today + timedelta(days=1))

    def _current(self, provider: PaymentProvider, pending: SubscriptionCharge) -> Charge | None:
        """A pendente como está no provedor; retoma a que ficou sem resposta."""
        if pending.provider_reference is not None:
            return provider.find_charge(pending.provider_reference)
        try:
            return self._issue(provider, pending)
        except ChargeRefusedError:
            return None

    def _issue(self, provider: PaymentProvider, charge: SubscriptionCharge) -> Charge:
        """Pede a cobrança e guarda a identidade dela; a recusada se encerra na hora."""
        request = ChargeRequest(
            reference=charge.reference,
            payer_reference=charge.payer_reference,
            amount=charge.amount,
            due_on=charge.due_on,
            method=charge.method,
        )
        try:
            issued = provider.issue_charge(request)
        except ChargeRefusedError:
            self._charges.close(charge.reference, self._clock.now())
            raise
        self._charges.attach_provider_reference(charge.reference, issued.provider_reference)
        return issued

    def _discard(
        self, provider: PaymentProvider, pending: SubscriptionCharge, current: Charge | None
    ) -> None:
        """Cancela no provedor e encerra aqui, nesta ordem: a que ainda se paga não some."""
        if current is not None and current.status in (ChargeStatus.OPEN, ChargeStatus.OVERDUE):
            provider.cancel_charge(current.provider_reference)
        self._charges.close(pending.reference, self._clock.now())


def _to_result(charge: SubscriptionCharge, current: Charge) -> ChargeResult:
    paid = current.status is ChargeStatus.PAID
    if not paid and current.payment_page_url is None:
        raise PaymentProviderUnavailableError
    return ChargeResult(
        paid=paid,
        method=charge.method,
        amount=current.amount.amount,
        due_on=current.due_on,
        payment_page_url=None if paid else current.payment_page_url,
    )
