"""A conta vista e editada por outra: `can_view_account`, `change_role`, `loses_access` (#328)."""

import pytest

from restaurant_hub.features.identity.domain.entities.user import User
from restaurant_hub.features.identity.domain.exceptions.errors import PlatformAdminTenantError
from restaurant_hub.features.identity.domain.value_objects.email import Email
from restaurant_hub.features.identity.domain.value_objects.identifiers import (
    RestaurantId,
    UnitId,
    UserId,
)
from restaurant_hub.features.identity.domain.value_objects.role import Role
from restaurant_hub.features.identity.domain.value_objects.unit_membership import UnitMembership

pytestmark = pytest.mark.unit

_ESCOPADOS = [Role.MANAGER, Role.HR, Role.EMPLOYEE]


def _conta(user_id: str, role: Role, tenant: str | None = "rA") -> User:
    return User(
        id=UserId(user_id),
        email=Email(f"{user_id}@x.com"),
        role=role,
        tenant_id=RestaurantId(tenant) if tenant is not None else None,
    )


def _vinculos(user_id: str, *unidades: str) -> list[UnitMembership]:
    return [UnitMembership(UserId(user_id), UnitId(u)) for u in unidades]


# --- can_view_account -------------------------------------------------------


@pytest.mark.parametrize("papel_da_conta", [Role.OWNER, *_ESCOPADOS])
def test_o_dono_ve_toda_conta_do_seu_restaurante_mesmo_sem_unidade(papel_da_conta: Role) -> None:
    assert _conta("dono", Role.OWNER).can_view_account(_conta("c", papel_da_conta), [], [])


@pytest.mark.parametrize("papel", [Role.OWNER, *_ESCOPADOS])
def test_ninguem_ve_conta_de_outro_restaurante(papel: Role) -> None:
    """Nem com um vínculo em comum, que só um repositório corrompido devolveria."""
    ator, alheia = _conta("ator", papel), _conta("c", Role.EMPLOYEE, "rB")

    assert not ator.can_view_account(alheia, _vinculos("ator", "u1"), _vinculos("c", "u1"))


def test_sem_restaurante_nao_ha_conta_a_ver() -> None:
    """O admin sem acesso como dono, inclusive diante de outra conta sem restaurante."""
    admin = _conta("adm", Role.PLATFORM_ADMIN, None)

    assert not admin.can_view_account(_conta("c", Role.OWNER), [], [])
    assert not admin.can_view_account(_conta("adm-2", Role.PLATFORM_ADMIN, None), [], [])


@pytest.mark.parametrize("papel", _ESCOPADOS)
def test_o_escopado_ve_quem_divide_unidade_com_ele_e_a_propria_conta(papel: Role) -> None:
    ator, conta = _conta("ator", papel), _conta("c", Role.EMPLOYEE)
    meus = _vinculos("ator", "u1", "u2")

    assert ator.can_view_account(conta, meus, _vinculos("c", "u2", "u3"))
    assert not ator.can_view_account(conta, meus, _vinculos("c", "u3"))
    assert not ator.can_view_account(conta, meus, [])
    assert not ator.can_view_account(conta, [], [])
    assert ator.can_view_account(ator, [], [])


def test_vinculo_de_terceiro_nao_concede_visibilidade() -> None:
    """Cada vínculo é casado com o seu dono, dos dois lados."""
    ator, conta = _conta("ator", Role.MANAGER), _conta("c", Role.EMPLOYEE)

    assert not ator.can_view_account(conta, _vinculos("outro", "u1"), _vinculos("c", "u1"))
    assert not ator.can_view_account(conta, _vinculos("ator", "u1"), _vinculos("outro", "u1"))


# --- change_role ------------------------------------------------------------


def test_change_role_troca_so_o_papel_e_nao_muda_a_original() -> None:
    conta = _conta("c", Role.EMPLOYEE)

    mudada = conta.change_role(Role.HR)

    assert (mudada.id, mudada.email, mudada.role, mudada.tenant_id) == (
        conta.id,
        conta.email,
        Role.HR,
        conta.tenant_id,
    )
    assert conta.role is Role.EMPLOYEE


def test_change_role_revalida_a_conta() -> None:
    with pytest.raises(PlatformAdminTenantError):
        _conta("c", Role.OWNER).change_role(Role.PLATFORM_ADMIN)


# --- loses_access -----------------------------------------------------------


@pytest.mark.parametrize(
    ("antes", "depois", "perde"),
    [
        pytest.param((Role.HR, "u1"), (Role.EMPLOYEE, "u1"), True, id="papel-menor"),
        pytest.param((Role.MANAGER, "u1"), (Role.HR, "u1"), True, id="gerente-para-rh"),
        pytest.param((Role.EMPLOYEE, "u1"), (Role.HR, "u1"), False, id="papel-maior"),
        pytest.param((Role.HR, "u1", "u2"), (Role.HR, "u1"), True, id="perde-unidade"),
        pytest.param((Role.HR, "u1"), (Role.HR, "u1", "u2"), False, id="ganha-unidade"),
        pytest.param((Role.HR, "u1"), (Role.HR, "u2"), True, id="troca-unidade"),
        pytest.param((Role.EMPLOYEE, "u1", "u2"), (Role.HR, "u1"), True, id="sobe-e-perde-unidade"),
        pytest.param((Role.HR, "u1"), (Role.HR, "u1"), False, id="nada-muda"),
        pytest.param((Role.MANAGER, "u1"), (Role.OWNER,), False, id="vira-dono-sem-vinculo"),
        pytest.param((Role.OWNER,), (Role.MANAGER, "u1"), True, id="deixa-de-ser-dono"),
        pytest.param((Role.OWNER, "u1"), (Role.OWNER,), False, id="dono-perde-vinculo-inocuo"),
    ],
)
def test_perde_acesso_quem_perde_permissao_ou_unidade(
    antes: tuple[Role, *tuple[str, ...]], depois: tuple[Role, *tuple[str, ...]], perde: bool
) -> None:
    papel_antes, *unidades_antes = antes
    papel_depois, *unidades_depois = depois

    assert (
        _conta("c", papel_antes).loses_access(
            _conta("c", papel_depois),
            _vinculos("c", *unidades_antes),
            _vinculos("c", *unidades_depois),
        )
        is perde
    )


# --- deactivate / reactivate (issue #259) -----------------------------------


def test_desativar_e_reativar_mudam_so_a_situacao() -> None:
    conta = _conta("c", Role.HR)

    desativada = conta.deactivate()

    assert conta.is_active
    assert not desativada.is_active
    assert (desativada.id, desativada.email, desativada.role, desativada.tenant_id) == (
        conta.id,
        conta.email,
        conta.role,
        conta.tenant_id,
    )
    assert desativada.reactivate().is_active
    # Mudar o papel de uma conta desativada não a reativa.
    assert not desativada.change_role(Role.EMPLOYEE).is_active
