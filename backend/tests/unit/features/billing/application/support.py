"""O mundo dos testes de billing: os use cases reais sobre os fakes."""

from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal

from restaurant_hub.features.billing.application.dtos.commands import (
    HandlePaymentNoticeCommand,
    IssueChargeCommand,
    RecordPaymentCommand,
)
from restaurant_hub.features.billing.application.dtos.queries import (
    GetSubscriptionQuery,
    ListSubscriptionsQuery,
)
from restaurant_hub.features.billing.application.dtos.results import (
    ChargeResult,
    SubscriptionResult,
)
from restaurant_hub.features.billing.application.facade import BillingReadFacade
from restaurant_hub.features.billing.application.ports.out.restaurant_directory import (
    RestaurantEntry,
)
from restaurant_hub.features.billing.application.use_cases.get_subscription import (
    GetSubscriptionUseCase,
)
from restaurant_hub.features.billing.application.use_cases.handle_payment_notice import (
    HandlePaymentNoticeUseCase,
)
from restaurant_hub.features.billing.application.use_cases.issue_charge import IssueChargeUseCase
from restaurant_hub.features.billing.application.use_cases.list_subscriptions import (
    ListSubscriptionsUseCase,
)
from restaurant_hub.features.billing.application.use_cases.record_payment import (
    RecordPaymentUseCase,
)
from restaurant_hub.features.billing.domain.value_objects.identifiers import TenantId
from restaurant_hub.features.billing.domain.value_objects.money import Money
from restaurant_hub.features.billing.domain.value_objects.payment_method import PaymentMethod
from restaurant_hub.features.billing.domain.value_objects.plan import Plan
from tests.fakes.features.billing.in_memory_access_guard import FakeActor, InMemoryAccessGuard
from tests.fakes.features.billing.in_memory_charge_repository import InMemoryChargeRepository
from tests.fakes.features.billing.in_memory_payment_provider import InMemoryPaymentProvider
from tests.fakes.features.billing.in_memory_restaurant_directory import (
    InMemoryRestaurantDirectory,
)
from tests.fakes.features.billing.in_memory_subscription_repository import (
    InMemorySubscriptionRepository,
)
from tests.fakes.shared.fake_clock import FakeClock
from tests.fakes.shared.fake_id_generator import FakeIdGenerator

T1 = TenantId("t1")
T2 = TenantId("t2")
HOJE = date(2027, 1, 10)
CNPJ = "00.000.000/0001-91"


def _directory() -> InMemoryRestaurantDirectory:
    return InMemoryRestaurantDirectory(
        RestaurantEntry(T1, "Cantina", 2), RestaurantEntry(T2, "Bistrô", 1)
    )


@dataclass
class World:
    """Dois restaurantes, o dono de cada um e um admin; hoje é `HOJE`, meio-dia UTC."""

    plan: Plan = field(
        default_factory=lambda: Plan(Money(Decimal("10.00")), trial_days=14, overdue_grace_days=7)
    )
    guard: InMemoryAccessGuard = field(default_factory=InMemoryAccessGuard)
    subscriptions: InMemorySubscriptionRepository = field(
        default_factory=InMemorySubscriptionRepository
    )
    restaurants: InMemoryRestaurantDirectory = field(default_factory=_directory)
    clock: FakeClock = field(
        default_factory=lambda: FakeClock(datetime(2027, 1, 10, 12, tzinfo=UTC))
    )

    # Stage 13.3 — a cobrança pelo provedor.
    provider: InMemoryPaymentProvider = field(default_factory=InMemoryPaymentProvider)
    ids: FakeIdGenerator = field(default_factory=FakeIdGenerator)
    online: bool = True

    def __post_init__(self) -> None:
        self.owner = self.guard.issue("dono-1", T1)
        self.other_owner = self.guard.issue("dono-2", T2)
        self.admin = self.guard.issue_admin("admin-1")
        partes = (self.subscriptions, self.restaurants, self.plan, self.clock, self.guard)
        self.get = GetSubscriptionUseCase(*partes)
        self.list = ListSubscriptionsUseCase(*partes)
        self.record = RecordPaymentUseCase(*partes)
        self.facade = BillingReadFacade(self.subscriptions, self.plan, self.clock)
        self.charges = InMemoryChargeRepository(self.subscriptions)
        self.issue = IssueChargeUseCase(
            *partes, self.charges, self.ids, self.provider if self.online else None
        )
        self.notice = HandlePaymentNoticeUseCase(self.charges, self.provider, self.plan, self.clock)

    def seen(self) -> SubscriptionResult:
        """A assinatura de t1, como o dono a vê."""
        return self.get.execute(GetSubscriptionQuery(self.owner, T1))

    def listed(self) -> tuple[SubscriptionResult, ...]:
        """O que o admin vê."""
        return self.list.execute(ListSubscriptionsQuery(self.admin))

    def pay(
        self,
        starts_on: date = HOJE,
        *,
        amount: str = "20.00",
        received_on: date = HOJE,
        tenant: TenantId = T1,
        by: FakeActor | None = None,
    ) -> SubscriptionResult:
        """O admin marca o pagamento."""
        return self.record.execute(
            RecordPaymentCommand(by or self.admin, tenant, starts_on, Decimal(amount), received_on)
        )

    def after(self, days: int) -> None:
        """O tempo passa, e ninguém faz nada."""
        self.clock.advance(timedelta(days=days))

    # ---- a cobrança pelo provedor (Stage 13.3) ----------------------------------

    def charge(
        self,
        method: PaymentMethod = PaymentMethod.PIX,
        *,
        tax_id: str = CNPJ,
        tenant: TenantId = T1,
        by: object = None,
    ) -> ChargeResult:
        """O dono pede a cobrança."""
        return self.issue.execute(
            IssueChargeCommand(
                by or (self.owner if tenant == T1 else self.other_owner),
                tenant,
                method,
                "Cantina Ltda",
                tax_id,
                "financeiro@cantina.com",
            )
        )

    def notify(self, provider_reference: str = "charge-1") -> None:
        """O provedor avisa que a cobrança mudou."""
        self.notice.execute(HandlePaymentNoticeCommand(provider_reference))
