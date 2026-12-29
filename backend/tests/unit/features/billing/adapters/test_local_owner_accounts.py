"""O `OwnerAccounts` real sobre a fachada e os use cases reais de identity, com fakes embaixo."""

from datetime import UTC, datetime, timedelta

import pytest

from restaurant_hub.features.billing.adapters.out.identity.local_owner_accounts import (
    LocalOwnerAccounts,
)
from restaurant_hub.features.billing.application.errors import InvalidSignupLinkError
from restaurant_hub.features.billing.application.ports.out.owner_accounts import (
    OwnerAccounts,
    OwnerEmail,
)
from restaurant_hub.features.billing.domain.exceptions.errors import InvalidSignupError
from restaurant_hub.features.billing.domain.value_objects.identifiers import TenantId
from restaurant_hub.features.identity.application.facade import IdentitySignupFacade
from restaurant_hub.features.identity.application.use_cases.check_email_registered import (
    CheckEmailRegisteredUseCase,
)
from restaurant_hub.features.identity.application.use_cases.open_restaurant import (
    OpenRestaurantUseCase,
)
from tests.fakes.features.identity.fake_password_hasher import FakePasswordHasher
from tests.fakes.features.identity.fake_setup_token_issuer import FakeSetupTokenIssuer
from tests.fakes.features.identity.in_memory_password_setup_token_repository import (
    InMemoryPasswordSetupTokenRepository,
)
from tests.fakes.features.identity.in_memory_restaurant_repository import (
    InMemoryRestaurantRepository,
)
from tests.fakes.features.identity.in_memory_unit_of_work import InMemoryUnitOfWork
from tests.fakes.features.identity.in_memory_user_repository import InMemoryUserRepository
from tests.fakes.shared.fake_clock import FakeClock
from tests.fakes.shared.fake_id_generator import FakeIdGenerator

pytestmark = pytest.mark.unit

T1, T2 = TenantId("t1"), TenantId("t2")


@pytest.fixture
def accounts() -> OwnerAccounts:
    users, restaurants = InMemoryUserRepository(), InMemoryRestaurantRepository()
    tokens = InMemoryPasswordSetupTokenRepository()
    return LocalOwnerAccounts(
        IdentitySignupFacade(
            CheckEmailRegisteredUseCase(users),
            OpenRestaurantUseCase(
                restaurants=restaurants,
                users=users,
                hasher=FakePasswordHasher(),
                tokens=tokens,
                token_issuer=FakeSetupTokenIssuer(),
                id_generator=FakeIdGenerator(),
                clock=FakeClock(datetime(2027, 1, 10, tzinfo=UTC)),
                invitation_ttl=timedelta(hours=72),
                base_url="https://app.test",
                unit_of_work=InMemoryUnitOfWork(restaurants, users, tokens),
            ),
        )
    )


def test_o_email_volta_normalizado_e_passa_a_ter_conta(accounts: OwnerAccounts) -> None:
    assert accounts.check_email(" Ze@Cantina.com") == OwnerEmail("ze@cantina.com", False)

    link = accounts.open_restaurant(
        T1, name="Cantina", owner_email="ze@cantina.com", owner_name="Zé"
    )

    assert link.startswith("https://app.test/definir-senha?token=")
    assert accounts.check_email("ZE@cantina.com") == OwnerEmail("ze@cantina.com", True)


@pytest.mark.parametrize("raw", ["", "sem-arroba", "a\x00@x.com", "a\ud800@x.com"])
def test_email_malformado_vira_erro_de_billing(accounts: OwnerAccounts, raw: str) -> None:
    with pytest.raises(InvalidSignupError):
        accounts.check_email(raw)


@pytest.mark.parametrize(
    ("tenant_id", "email"), [(T1, "outro@x.com"), (T2, "ze@x.com"), (T1, "ze@x.com")]
)
def test_restaurante_ou_conta_repetida_e_o_link_invalido(
    accounts: OwnerAccounts, tenant_id: TenantId, email: str
) -> None:
    """Dois cliques no mesmo link param no id do restaurante, não no e-mail (L-OA3)."""
    accounts.open_restaurant(T1, name="Cantina", owner_email="ze@x.com", owner_name="Zé")

    with pytest.raises(InvalidSignupLinkError) as recusa:
        accounts.open_restaurant(tenant_id, name="Outra", owner_email=email, owner_name="Ana")
    assert "t1" not in str(recusa.value)
