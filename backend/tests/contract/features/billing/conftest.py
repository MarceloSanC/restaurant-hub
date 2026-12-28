"""As implementações dos ports de billing, para as leis.

O provedor de pagamento só tem o fake; o adapter da Stage 13.3 entra como segundo ramo de
`provider`, com quem gera e paga as cobranças no ambiente de testes dele.
"""

import pytest

from tests.fakes.features.billing.in_memory_payment_provider import InMemoryPaymentProvider


@pytest.fixture
def provider() -> InMemoryPaymentProvider:
    """O provedor vazio."""
    return InMemoryPaymentProvider()
