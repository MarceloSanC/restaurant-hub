"""As implementações dos ports de billing, para as leis.

O provedor de pagamento só tem o fake; o adapter da Stage 13.3 entra como segundo ramo de
`provider`, com quem gera e paga as cobranças no ambiente de testes dele.
"""

from collections.abc import Callable
from dataclasses import dataclass

import pytest
from sqlalchemy import Engine

from restaurant_hub.features.billing.adapters.out.postgres import mappers
from restaurant_hub.features.billing.adapters.out.postgres.signup_repository import (
    PostgresSignupRepository,
)
from restaurant_hub.features.billing.adapters.out.postgres.subscription_repository import (
    PostgresSubscriptionRepository,
)
from restaurant_hub.features.billing.adapters.out.postgres.tables import (
    subscriptions as subscriptions_table,
)
from restaurant_hub.features.billing.application.ports.out.signup_repository import (
    SignupRepository,
)
from restaurant_hub.features.billing.application.ports.out.subscription_repository import (
    SubscriptionRepository,
)
from restaurant_hub.features.billing.domain.entities.subscription import Subscription
from tests.conftest import truncar_tudo
from tests.fakes.features.billing.in_memory_payment_provider import InMemoryPaymentProvider
from tests.fakes.features.billing.in_memory_signup_repository import InMemorySignupRepository
from tests.fakes.features.billing.in_memory_subscription_repository import (
    InMemorySubscriptionRepository,
)


@pytest.fixture
def provider() -> InMemoryPaymentProvider:
    """O provedor vazio."""
    return InMemoryPaymentProvider()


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
