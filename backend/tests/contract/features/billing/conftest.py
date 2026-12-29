"""As implementações dos ports de billing, para as leis.

O provedor roda no fake e no adapter do Asaas, este contra um servidor falso em loopback que só
faz o que a documentação pública afirma. Nenhum teste fala com o Asaas.
"""

from collections.abc import Callable, Iterator
from dataclasses import dataclass
from datetime import date
from typing import Protocol

import pytest
from sqlalchemy import Engine

from restaurant_hub.features.billing.adapters.out.asaas import asaas_client
from restaurant_hub.features.billing.adapters.out.asaas.asaas_client import AsaasClient
from restaurant_hub.features.billing.adapters.out.asaas.asaas_payment_provider import (
    AsaasPaymentProvider,
)
from restaurant_hub.features.billing.adapters.out.postgres import mappers
from restaurant_hub.features.billing.adapters.out.postgres.charge_repository import (
    PostgresChargeRepository,
)
from restaurant_hub.features.billing.adapters.out.postgres.signup_repository import (
    PostgresSignupRepository,
)
from restaurant_hub.features.billing.adapters.out.postgres.subscription_repository import (
    PostgresSubscriptionRepository,
)
from restaurant_hub.features.billing.adapters.out.postgres.tables import (
    subscriptions as subscriptions_table,
)
from restaurant_hub.features.billing.application.ports.out.charge_repository import (
    ChargeRepository,
)
from restaurant_hub.features.billing.application.ports.out.payment_provider import PaymentProvider
from restaurant_hub.features.billing.application.ports.out.signup_repository import (
    SignupRepository,
)
from restaurant_hub.features.billing.application.ports.out.subscription_repository import (
    SubscriptionRepository,
)
from restaurant_hub.features.billing.domain.entities.subscription import Subscription
from tests.conftest import truncar_tudo
from tests.fakes.features.billing.asaas_server import API_KEY, AsaasState, asaas_server
from tests.fakes.features.billing.in_memory_charge_repository import InMemoryChargeRepository
from tests.fakes.features.billing.in_memory_payment_provider import InMemoryPaymentProvider
from tests.fakes.features.billing.in_memory_signup_repository import InMemorySignupRepository
from tests.fakes.features.billing.in_memory_subscription_repository import (
    InMemorySubscriptionRepository,
)


class PayerSide(Protocol):
    """O que acontece do lado de quem paga, igual no fake e no servidor falso."""

    def pay(self, provider_reference: str, paid_on: date | None = None) -> None: ...
    def expire(self, provider_reference: str) -> None: ...
    def refund(self, provider_reference: str) -> None: ...


@dataclass(frozen=True)
class ProviderSetup:
    """O port e o lado de quem paga."""

    port: PaymentProvider
    payer_side: PayerSide


@pytest.fixture(params=("fake", "asaas"))
def provider(
    request: pytest.FixtureRequest, monkeypatch: pytest.MonkeyPatch
) -> Iterator[ProviderSetup]:
    """O provedor vazio."""
    if request.param == "fake":
        fake = InMemoryPaymentProvider()
        yield ProviderSetup(fake, fake)
        return
    with asaas_server(AsaasState()) as state:
        monkeypatch.setattr(asaas_client, "SANDBOX_URL", state.base_url)
        yield ProviderSetup(AsaasPaymentProvider(AsaasClient(API_KEY)), state)


@dataclass(frozen=True)
class ChargesSetup:
    """As cobranças e as assinaturas que elas estendem, sobre o mesmo armazenamento."""

    charges: ChargeRepository
    subscriptions: SubscriptionRepository


@pytest.fixture(params=("fake", "postgres"))
def store(request: pytest.FixtureRequest) -> ChargesSetup:
    """Os dois repositórios vazios."""
    if request.param == "fake":
        subscriptions = InMemorySubscriptionRepository()
        return ChargesSetup(InMemoryChargeRepository(subscriptions), subscriptions)
    engine: Engine = request.getfixturevalue("engine")
    truncar_tudo(engine)
    return ChargesSetup(PostgresChargeRepository(engine), PostgresSubscriptionRepository(engine))


@pytest.fixture(params=("fake", "postgres"))
def subscriptions(request: pytest.FixtureRequest) -> SubscriptionRepository:
    """O repositório vazio; o ramo `postgres` trunca no setup e falha alto sem banco."""
    if request.param == "fake":
        return InMemorySubscriptionRepository()
    if request.param == "postgres":
        engine: Engine = request.getfixturevalue("engine")
        truncar_tudo(engine)
        return PostgresSubscriptionRepository(engine)
    raise AssertionError(f"implementação desconhecida: {request.param!r}")


# --- Stage 13.5: cadastro público ---


@dataclass(frozen=True)
class Signups:
    """Os cadastros e as assinaturas que a confirmação grava, da mesma implementação."""

    repository: SignupRepository
    subscriptions: SubscriptionRepository
    seed: Callable[[Subscription], None]


@pytest.fixture(params=("fake", "postgres"))
def signups(request: pytest.FixtureRequest) -> Signups:
    """Tudo vazio; o ramo `postgres` trunca no setup e falha alto sem banco."""
    if request.param == "fake":
        memory = InMemorySubscriptionRepository()
        return Signups(InMemorySignupRepository(memory), memory, memory.seed)
    engine: Engine = request.getfixturevalue("engine")
    truncar_tudo(engine)

    def seed(subscription: Subscription) -> None:
        with engine.begin() as connection:
            connection.execute(
                subscriptions_table.insert().values(mappers.subscription_to_row(subscription))
            )

    return Signups(PostgresSignupRepository(engine), PostgresSubscriptionRepository(engine), seed)
