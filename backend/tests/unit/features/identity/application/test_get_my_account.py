"""`GetMyAccountUseCase` — a própria conta e as unidades que ela enxerga (issue #258).

ADR 0.0.0026. Os casos discriminantes, um por um: cada papel do restaurante com a
sua regra de visibilidade (o dono sem vínculo vê todas; o membro só as dos vínculos),
o `platform_admin` sem tenant, a unidade de outro tenant que nunca aparece (nem para
o dono), o vínculo de terceiro que o port pode devolver, a ordem por nome e id, e os
dois fatos do token que negam — sujeito sumido (401) e tenant divergente (403).
"""

import pytest

from restaurant_hub.features.identity.application.dtos.commands import GetMyAccountCommand
from restaurant_hub.features.identity.application.dtos.identifiers import PasswordHash
from restaurant_hub.features.identity.application.dtos.results import (
    MyAccountResult,
    UnitResult,
)
from restaurant_hub.features.identity.application.errors import (
    InvalidAccessTokenError,
    TenantNotVisibleError,
)
from restaurant_hub.features.identity.application.use_cases.get_my_account import (
    GetMyAccountUseCase,
)
from restaurant_hub.features.identity.domain.entities.restaurant import Restaurant
from restaurant_hub.features.identity.domain.entities.unit import Unit
from restaurant_hub.features.identity.domain.entities.user import User
from restaurant_hub.features.identity.domain.value_objects.email import Email
from restaurant_hub.features.identity.domain.value_objects.identifiers import (
    RestaurantId,
    UnitId,
    UserId,
)
from restaurant_hub.features.identity.domain.value_objects.role import Role
from restaurant_hub.features.identity.domain.value_objects.unit_membership import (
    UnitMembership,
)
from tests.fakes.features.identity.in_memory_restaurant_repository import (
    InMemoryRestaurantRepository,
)
from tests.fakes.features.identity.in_memory_unit_repository import InMemoryUnitRepository
from tests.fakes.features.identity.in_memory_user_repository import InMemoryUserRepository

pytestmark = pytest.mark.unit

_A = RestaurantId("rest-a")
_B = RestaurantId("rest-b")
_HASH = PasswordHash("hash")


class _Mundo:
    """Dois restaurantes; A com três unidades (nomes fora de ordem e um empate), B com uma."""

    def __init__(self) -> None:
        self.users = InMemoryUserRepository()
        self.restaurants = InMemoryRestaurantRepository()
        self.units = InMemoryUnitRepository()
        self.restaurants.add(Restaurant(id=_A, name="Cantina"))
        self.restaurants.add(Restaurant(id=_B, name="Outra"))
        # Inseridas fora da ordem esperada; "u-1" e "u-2" empatam no nome e o id
        # desempata. O fake devolve em ordem inversa à de inserção — "u-2" antes de
        # "u-1" —, então ordenar só pelo nome (sort estável) reprovaria.
        for unit_id, name, tenant in (
            ("u-3", "Praia", _A),
            ("u-1", "Centro", _A),
            ("u-2", "Centro", _A),
            ("u-b", "Alheia", _B),
        ):
            self.units.add(
                Unit(id=UnitId(unit_id), restaurant_id=tenant, name=name, timezone="America/Manaus")
            )

    def usuario(
        self,
        user_id: str,
        role: Role,
        *,
        tenant: RestaurantId | None = _A,
        unidades: tuple[str, ...] = (),
    ) -> UserId:
        uid = UserId(user_id)
        self.users.add(
            User(id=uid, email=Email(f"{user_id}@x.com"), role=role, tenant_id=tenant),
            _HASH,
            tuple(UnitMembership(user_id=uid, unit_id=UnitId(u)) for u in unidades),
        )
        return uid

    def ler(self, actor: UserId, token_tenant: RestaurantId | None = _A) -> MyAccountResult:
        use_case = GetMyAccountUseCase(self.users, self.restaurants, self.units)
        return use_case.execute(GetMyAccountCommand(actor_id=actor, token_tenant_id=token_tenant))


def _unidade(unit_id: str, name: str) -> UnitResult:
    return UnitResult(id=UnitId(unit_id), restaurant_id=_A, name=name, timezone="America/Manaus")


def test_dono_sem_vinculo_enxerga_todas_as_unidades_do_tenant_em_ordem_de_nome_e_id() -> None:
    mundo = _Mundo()
    dono = mundo.usuario("dono", Role.OWNER)

    assert mundo.ler(dono) == MyAccountResult(
        user_id=dono,
        email=Email("dono@x.com"),
        role=Role.OWNER,
        restaurant_id=_A,
        restaurant_name="Cantina",
        units=(_unidade("u-1", "Centro"), _unidade("u-2", "Centro"), _unidade("u-3", "Praia")),
    )


@pytest.mark.parametrize("role", [Role.MANAGER, Role.HR, Role.EMPLOYEE])
def test_membro_enxerga_so_as_unidades_dos_seus_vinculos(role: Role) -> None:
    mundo = _Mundo()
    ator = mundo.usuario("ana", role, unidades=("u-3", "u-1"))

    resultado = mundo.ler(ator)

    assert resultado.role is role
    assert resultado.restaurant_name == "Cantina"
    assert resultado.units == (_unidade("u-1", "Centro"), _unidade("u-3", "Praia"))


def test_membro_sem_vinculo_nao_enxerga_unidade_nenhuma() -> None:
    mundo = _Mundo()
    ator = mundo.usuario("sem", Role.EMPLOYEE)

    assert mundo.ler(ator).units == ()


def test_vinculo_de_terceiro_devolvido_pelo_port_nao_concede_unidade() -> None:
    """O port de usuários não promete o filtro por dono (`leak_foreign_memberships`)."""
    mundo = _Mundo()
    mundo.usuario("outro", Role.EMPLOYEE, unidades=("u-2",))
    ator = mundo.usuario("ana", Role.EMPLOYEE, unidades=("u-3",))
    mundo.users.leak_foreign_memberships = True

    assert mundo.ler(ator).units == (_unidade("u-3", "Praia"),)


def test_vinculo_a_unidade_de_outro_tenant_nao_aparece() -> None:
    """Semeado à força (o domínio o recusa): nem assim a unidade de B entra na lista de A."""
    mundo = _Mundo()
    ator = mundo.usuario("ana", Role.EMPLOYEE, unidades=("u-1",))
    mundo.users.seed_membership(UnitMembership(user_id=ator, unit_id=UnitId("u-b")))

    assert mundo.ler(ator).units == (_unidade("u-1", "Centro"),)


def test_platform_admin_nao_tem_restaurante_nem_unidade() -> None:
    mundo = _Mundo()
    admin = mundo.usuario("admin", Role.PLATFORM_ADMIN, tenant=None)

    resultado = mundo.ler(admin, token_tenant=None)

    assert resultado.restaurant_id is None
    assert resultado.restaurant_name is None
    assert resultado.units == ()


def test_sujeito_que_nao_existe_mais_e_credencial_invalida() -> None:
    mundo = _Mundo()

    with pytest.raises(InvalidAccessTokenError):
        mundo.ler(UserId("fantasma"))


@pytest.mark.parametrize("token_tenant", [_B, None])
def test_tenant_do_token_diferente_do_gravado_e_negado(token_tenant: RestaurantId | None) -> None:
    mundo = _Mundo()
    dono = mundo.usuario("dono", Role.OWNER)

    with pytest.raises(TenantNotVisibleError):
        mundo.ler(dono, token_tenant=token_tenant)


def test_platform_admin_com_tenant_no_token_e_negado() -> None:
    mundo = _Mundo()
    admin = mundo.usuario("admin", Role.PLATFORM_ADMIN, tenant=None)

    with pytest.raises(TenantNotVisibleError):
        mundo.ler(admin, token_tenant=_A)


# Issue #282 (ADR 0.0.0029) — a sessão de acesso do admin como dono.
def _ler_acesso(mundo: _Mundo, actor: UserId, acting: RestaurantId) -> MyAccountResult:
    use_case = GetMyAccountUseCase(mundo.users, mundo.restaurants, mundo.units)
    return use_case.execute(
        GetMyAccountCommand(actor_id=actor, token_tenant_id=acting, acting_tenant_id=acting)
    )


def test_acesso_como_dono_ve_o_restaurante_e_todas_as_unidades_com_o_admin() -> None:
    mundo = _Mundo()
    admin = mundo.usuario("admin", Role.PLATFORM_ADMIN, tenant=None)

    assert _ler_acesso(mundo, admin, _A) == MyAccountResult(
        user_id=admin,
        email=Email("admin@x.com"),
        role=Role.OWNER,
        restaurant_id=_A,
        restaurant_name="Cantina",
        units=(_unidade("u-1", "Centro"), _unidade("u-2", "Centro"), _unidade("u-3", "Praia")),
        impersonated_by_user_id=admin,
        impersonated_by_email=Email("admin@x.com"),
    )


def test_acesso_como_dono_de_outro_restaurante_ve_so_as_unidades_dele() -> None:
    mundo = _Mundo()
    admin = mundo.usuario("admin", Role.PLATFORM_ADMIN, tenant=None)

    resultado = _ler_acesso(mundo, admin, _B)

    assert resultado.restaurant_name == "Outra"
    assert [u.id for u in resultado.units] == ["u-b"]


def test_sessao_normal_nao_tem_impersonated_by() -> None:
    mundo = _Mundo()
    dono = mundo.usuario("dono", Role.OWNER)

    resultado = mundo.ler(dono)

    assert resultado.impersonated_by_user_id is None
    assert resultado.impersonated_by_email is None


def test_acesso_como_dono_de_conta_que_nao_e_admin_e_credencial_invalida() -> None:
    mundo = _Mundo()
    dono = mundo.usuario("dono", Role.OWNER)

    with pytest.raises(InvalidAccessTokenError):
        _ler_acesso(mundo, dono, _A)


def test_conta_desativada_e_credencial_invalida() -> None:
    """Issue #259 (ADR 0.0.0036) — o access token ainda não venceu, e já não vale."""
    mundo = _Mundo()
    ana = mundo.usuario("ana", Role.EMPLOYEE, unidades=("u-1",))
    mundo.users.update_active(mundo.users.users[ana].deactivate())

    with pytest.raises(InvalidAccessTokenError):
        mundo.ler(ana)
