"""O nome na conta: por onde entra, quem o troca e quem o guarda (issue #437, ADR 0.0.0039)."""

from collections.abc import Callable
from datetime import UTC, datetime, timedelta

import pytest

from restaurant_hub.features.identity.application.dtos.commands import (
    ChangeMyNameCommand,
    CreateUserCommand,
    GetMyAccountCommand,
    InviteOwnerCommand,
    InviteUserCommand,
    OpenRestaurantCommand,
    ProvisionAccountCommand,
    ProvisionRestaurantCommand,
)
from restaurant_hub.features.identity.application.dtos.identifiers import PasswordHash
from restaurant_hub.features.identity.application.errors import (
    InvalidAccessTokenError,
    TenantNotVisibleError,
)
from restaurant_hub.features.identity.application.use_cases.change_my_name import (
    ChangeMyNameUseCase,
)
from restaurant_hub.features.identity.application.use_cases.create_user import CreateUserUseCase
from restaurant_hub.features.identity.application.use_cases.get_my_account import (
    GetMyAccountUseCase,
)
from restaurant_hub.features.identity.application.use_cases.invite_owner import (
    InviteOwnerUseCase,
)
from restaurant_hub.features.identity.application.use_cases.invite_user import InviteUserUseCase
from restaurant_hub.features.identity.application.use_cases.open_restaurant import (
    OpenRestaurantUseCase,
)
from restaurant_hub.features.identity.application.use_cases.provision_account import (
    ProvisionAccountUseCase,
)
from restaurant_hub.features.identity.application.use_cases.provision_restaurant import (
    ProvisionRestaurantUseCase,
)
from restaurant_hub.features.identity.domain.entities.restaurant import Restaurant
from restaurant_hub.features.identity.domain.entities.user import User
from restaurant_hub.features.identity.domain.value_objects.email import Email
from restaurant_hub.features.identity.domain.value_objects.identifiers import (
    RestaurantId,
    UserId,
)
from restaurant_hub.features.identity.domain.value_objects.new_password import NewPassword
from restaurant_hub.features.identity.domain.value_objects.person_name import PersonName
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
from tests.fakes.features.identity.in_memory_unit_repository import InMemoryUnitRepository
from tests.fakes.features.identity.in_memory_user_repository import InMemoryUserRepository
from tests.fakes.features.identity.stub_action_authorizers import RecordingActionAuthorizer
from tests.fakes.shared.fake_clock import FakeClock
from tests.fakes.shared.fake_id_generator import FakeIdGenerator
from tests.fakes.shared.recording_email_sender import RecordingEmailSender

pytestmark = pytest.mark.unit

_AGORA = datetime(2026, 12, 29, 12, 0, tzinfo=UTC)
_A = RestaurantId("rest-a")
_ATOR = UserId("ator")
_NOVO = Email("novo@x.com")
_MARIA = PersonName("Maria")


class _Mundo:
    def __init__(self) -> None:
        self.users = InMemoryUserRepository()
        self.restaurants = InMemoryRestaurantRepository()
        self.units = InMemoryUnitRepository()
        self.emails = RecordingEmailSender()
        self.restaurants.add(Restaurant(id=_A, name="Cantina"))
        tokens = InMemoryPasswordSetupTokenRepository()
        comum: dict[str, object] = {
            "users": self.users,
            "restaurants": self.restaurants,
            "hasher": FakePasswordHasher(),
            "id_generator": FakeIdGenerator(),
        }
        autorizador: dict[str, object] = {"authorizer": RecordingActionAuthorizer()}
        emissao: dict[str, object] = {
            "tokens": tokens,
            "token_issuer": FakeSetupTokenIssuer(),
            "clock": FakeClock(_AGORA),
            "invitation_ttl": timedelta(hours=72),
            "base_url": "https://app.exemplo.com",
            "unit_of_work": InMemoryUnitOfWork(self.users, self.restaurants, tokens),
        }
        envio: dict[str, object] = {"email_sender": self.emails}
        unidades: dict[str, object] = {"units": self.units}
        self.portas = {
            CreateUserUseCase: comum | unidades | autorizador,
            InviteUserUseCase: comum | unidades | autorizador | emissao | envio,
            InviteOwnerUseCase: comum | autorizador | emissao | envio,
            ProvisionRestaurantUseCase: comum | autorizador | emissao | envio,
            OpenRestaurantUseCase: comum | emissao,
            ProvisionAccountUseCase: comum
            | unidades
            | emissao
            | {"handover_ttl": timedelta(hours=168)},
        }

    def conta(
        self, user_id: str = "ana", role: Role = Role.EMPLOYEE, tenant: RestaurantId | None = _A
    ) -> UserId:
        uid = UserId(user_id)
        self.users.add(
            User(id=uid, email=Email(f"{uid}@x.com"), role=role, tenant_id=tenant, name=_MARIA),
            PasswordHash("h"),
        )
        return uid

    def trocar(
        self,
        ator: UserId,
        name: PersonName | None,
        *,
        tenant: RestaurantId | None = _A,
        acting: RestaurantId | None = None,
    ) -> None:
        ChangeMyNameUseCase(self.users).execute(
            ChangeMyNameCommand(
                actor_id=ator, token_tenant_id=tenant, name=name, acting_tenant_id=acting
            )
        )


# Os seis caminhos que criam conta, cada um com o command sem o nome e o campo em que ele vai.
_CAMINHOS: dict[type, tuple[Callable[..., object], str]] = {
    CreateUserUseCase: (
        lambda **nome: CreateUserCommand(
            actor_id=_ATOR,
            email=_NOVO,
            new_password=NewPassword("s3nha-de-teste"),
            role=Role.OWNER,
            tenant_id=_A,
            **nome,
        ),
        "name",
    ),
    InviteUserUseCase: (
        lambda **nome: InviteUserCommand(
            actor_id=_ATOR, email=_NOVO, role=Role.OWNER, tenant_id=_A, **nome
        ),
        "name",
    ),
    InviteOwnerUseCase: (
        lambda **nome: InviteOwnerCommand(actor_id=_ATOR, email=_NOVO, tenant_id=_A, **nome),
        "name",
    ),
    ProvisionRestaurantUseCase: (
        lambda **nome: ProvisionRestaurantCommand(
            actor_id=_ATOR, name="Bistrô", owner_email=_NOVO, **nome
        ),
        "owner_name",
    ),
    OpenRestaurantUseCase: (
        lambda **nome: OpenRestaurantCommand(
            restaurant_id=RestaurantId("rest-n"), name="Bistrô", owner_email=_NOVO, **nome
        ),
        "owner_name",
    ),
    ProvisionAccountUseCase: (
        lambda **nome: ProvisionAccountCommand(
            email=_NOVO,
            role=Role.EMPLOYEE,
            tenant_id=_A,
            unit_ids=(),
            handed_over=True,
            **nome,
        ),
        "name",
    ),
}


@pytest.mark.parametrize("nome", [_MARIA, None], ids=["com-nome", "sem-nome"])
@pytest.mark.parametrize("classe", _CAMINHOS, ids=lambda c: c.__name__)
def test_todo_caminho_que_cria_conta_grava_o_nome_e_aceita_a_falta_dele(
    classe: type, nome: PersonName | None
) -> None:
    mundo = _Mundo()
    command, campo = _CAMINHOS[classe]

    classe(**mundo.portas[classe]).execute(command(**({} if nome is None else {campo: nome})))

    criada = mundo.users.find_credentials_by_email(_NOVO)
    assert criada is not None
    assert criada.user.name == nome
    # O nome não vai no convite: o corpo do e-mail é o de sempre.
    assert all("Maria" not in m.body_text + m.subject for m in mundo.emails.sent)


@pytest.mark.parametrize("nome", [PersonName("Ana"), None])
def test_a_pessoa_troca_ou_apaga_o_proprio_nome_e_so_o_dela(nome: PersonName | None) -> None:
    mundo = _Mundo()
    ana, bia = mundo.conta("ana"), mundo.conta("bia")

    mundo.trocar(ana, nome)

    assert mundo.users.users[ana].name == nome
    assert mundo.users.users[bia].name == _MARIA


def test_a_leitura_da_conta_traz_o_nome_tambem_no_acesso_como_dono() -> None:
    """No acesso como dono a conta é a do admin, e o nome é o dele, na leitura e na troca."""
    mundo = _Mundo()
    admin = mundo.conta("adm", Role.PLATFORM_ADMIN, None)
    mundo.trocar(admin, PersonName("Suporte"), acting=_A)

    lida = GetMyAccountUseCase(mundo.users, mundo.restaurants, mundo.units).execute(
        GetMyAccountCommand(actor_id=admin, token_tenant_id=_A, acting_tenant_id=_A)
    )

    assert (lida.name, lida.role) == (PersonName("Suporte"), Role.OWNER)


@pytest.mark.parametrize(
    ("ator", "tenant", "acting", "recusa"),
    [
        ("fantasma", _A, None, InvalidAccessTokenError),
        ("fora", _A, None, InvalidAccessTokenError),
        ("ana", _A, _A, InvalidAccessTokenError),
        ("ana", RestaurantId("rest-b"), None, TenantNotVisibleError),
        ("ana", None, None, TenantNotVisibleError),
    ],
    ids=["sumiu", "desativada", "dono-falso", "outro-tenant", "sem-tenant"],
)
def test_token_que_nao_bate_com_a_conta_nao_grava(
    ator: str,
    tenant: RestaurantId | None,
    acting: RestaurantId | None,
    recusa: type[Exception],
) -> None:
    mundo = _Mundo()
    mundo.conta("ana")
    mundo.users.update_active(mundo.users.users[mundo.conta("fora")].deactivate())

    with pytest.raises(recusa):
        mundo.trocar(UserId(ator), PersonName("Outro"), tenant=tenant, acting=acting)

    assert {conta.name for conta in mundo.users.users.values()} == {_MARIA}


def test_trocar_papel_ou_desativar_guarda_o_nome() -> None:
    """O histórico continua dizendo quem lançou depois que a pessoa sai (ADR 0.0.0039)."""
    mundo = _Mundo()
    conta = mundo.users.users[mundo.conta()]

    assert conta.change_role(Role.MANAGER).name == _MARIA
    assert conta.deactivate().name == conta.deactivate().reactivate().name == _MARIA
