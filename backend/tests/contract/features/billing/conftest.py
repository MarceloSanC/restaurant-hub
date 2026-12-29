"""As implementações dos ports de billing, para as leis.

O provedor de pagamento só tem o fake; o adapter da Stage 13.3 entra como segundo ramo de
`provider`, com quem gera e paga as cobranças no ambiente de testes dele.
"""

import pytest
from sqlalchemy import Engine

from restaurant_hub.features.billing.adapters.out.postgres.subscription_repository import (
    PostgresSubscriptionRepository,
)
from restaurant_hub.features.billing.application.ports.out.subscription_repository import (
    SubscriptionRepository,
)
from tests.conftest import truncar_tudo
from tests.fakes.features.billing.in_memory_payment_provider import InMemoryPaymentProvider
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
