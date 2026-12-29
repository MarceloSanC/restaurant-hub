"""O restaurante do cadastro público: três escritas ou nenhuma, dono pendente (ADR 13.5.0001)."""

from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta

import pytest

from restaurant_hub.features.identity.application.dtos.commands import (
    CheckEmailRegisteredCommand,
    OpenRestaurantCommand,
)
from restaurant_hub.features.identity.application.dtos.setup_tokens import SetupTokenPurpose
from restaurant_hub.features.identity.application.errors import (
    EmailAlreadyRegisteredError,
    RestaurantAlreadyExistsError,
)
from restaurant_hub.features.identity.application.use_cases.check_email_registered import (
    CheckEmailRegisteredUseCase,
)
from restaurant_hub.features.identity.application.use_cases.open_restaurant import (
    OpenRestaurantUseCase,
)
from restaurant_hub.features.identity.domain.exceptions.errors import InvalidNameError
from restaurant_hub.features.identity.domain.value_objects.email import Email
from restaurant_hub.features.identity.domain.value_objects.identifiers import RestaurantId
from restaurant_hub.features.identity.domain.value_objects.role import Role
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

_AGORA = datetime(2027, 1, 10, tzinfo=UTC)
_DONO = Email("ze@cantina.com")
_R1 = RestaurantId("r1")


@dataclass
class _Mundo:
    restaurants: InMemoryRestaurantRepository = field(default_factory=InMemoryRestaurantRepository)
    users: InMemoryUserRepository = field(default_factory=InMemoryUserRepository)
    tokens: InMemoryPasswordSetupTokenRepository = field(
        default_factory=InMemoryPasswordSetupTokenRepository
    )
    issuer: FakeSetupTokenIssuer = field(default_factory=FakeSetupTokenIssuer)

    def __post_init__(self) -> None:
        self.abre = OpenRestaurantUseCase(
            restaurants=self.restaurants,
            users=self.users,
            hasher=FakePasswordHasher(),
            tokens=self.tokens,
            token_issuer=self.issuer,
            id_generator=FakeIdGenerator(),
            clock=FakeClock(_AGORA),
            invitation_ttl=timedelta(hours=72),
            base_url="https://app.test",
            unit_of_work=InMemoryUnitOfWork(self.restaurants, self.users, self.tokens),
        )
        self.consulta = CheckEmailRegisteredUseCase(self.users)


def test_nascem_o_restaurante_com_o_id_pedido_o_dono_pendente_e_o_convite() -> None:
    mundo = _Mundo()

    resultado = mundo.abre.execute(OpenRestaurantCommand(_R1, "Cantina", _DONO))

    restaurante = mundo.restaurants.find_by_id(_R1)
    assert restaurante is not None
    assert restaurante.name == "Cantina"
    credenciais = mundo.users.find_credentials_by_email(_DONO)
    assert credenciais is not None
    dono = credenciais.user
    assert (dono.id, dono.role, dono.tenant_id) == (resultado.owner_id, Role.OWNER, _R1)
    assert credenciais.password_hash == FakePasswordHasher().unusable_hash()
    valor = resultado.setup_link.removeprefix("https://app.test/definir-senha?token=")
    token = mundo.tokens.find_by_fingerprint(mundo.issuer.fingerprint(valor))
    assert token is not None
    assert (token.user_id, token.purpose) == (dono.id, SetupTokenPurpose.INVITATION)
    assert token.expires_at == _AGORA + timedelta(hours=72)
    assert resultado.setup_link not in repr(resultado)


def test_o_email_tomado_desfaz_o_restaurante() -> None:
    mundo = _Mundo()
    mundo.abre.execute(OpenRestaurantCommand(_R1, "Cantina", _DONO))
    r2 = RestaurantId("r2")

    with pytest.raises(EmailAlreadyRegisteredError):
        mundo.abre.execute(OpenRestaurantCommand(r2, "Outra", _DONO))

    assert mundo.restaurants.find_by_id(r2) is None


def test_o_mesmo_id_nao_abre_outro_restaurante() -> None:
    mundo = _Mundo()
    mundo.abre.execute(OpenRestaurantCommand(_R1, "Cantina", _DONO))
    outro = Email("outro@x.com")

    with pytest.raises(RestaurantAlreadyExistsError):
        mundo.abre.execute(OpenRestaurantCommand(_R1, "Outra", outro))

    assert not mundo.consulta.execute(CheckEmailRegisteredCommand(outro))


def test_nome_vazio_nao_grava_nada() -> None:
    mundo = _Mundo()

    with pytest.raises(InvalidNameError):
        mundo.abre.execute(OpenRestaurantCommand(_R1, " ", _DONO))

    assert not mundo.consulta.execute(CheckEmailRegisteredCommand(_DONO))


def test_a_consulta_ve_a_conta_pendente_em_qualquer_restaurante() -> None:
    mundo = _Mundo()
    assert not mundo.consulta.execute(CheckEmailRegisteredCommand(_DONO))

    mundo.abre.execute(OpenRestaurantCommand(_R1, "Cantina", _DONO))

    assert mundo.consulta.execute(CheckEmailRegisteredCommand(_DONO))
