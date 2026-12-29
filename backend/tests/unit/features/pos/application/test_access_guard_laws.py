"""As leis L-PG1 a L-PG5 provadas contra o fake; o adapter tem o seu módulo."""

from types import SimpleNamespace

import pytest

from restaurant_hub.features.pos.application.ports.out.access_guard import (
    PERMISSION_MANAGE_POS_CONNECTION,
    PERMISSION_MANAGE_SALES,
    TENANT_WIDE_PERMISSIONS,
)
from tests.fakes.features.pos.in_memory_access_guard import (
    FakeAuthenticationRejected,
    FakeAuthorizationRejected,
    InMemoryAccessGuard,
)

pytestmark = pytest.mark.unit


@pytest.fixture
def guard() -> InMemoryAccessGuard:
    guard = InMemoryAccessGuard()
    guard.grant(PERMISSION_MANAGE_SALES, tenant_id="t1", unit_id="u1")
    guard.grant_tenant(PERMISSION_MANAGE_POS_CONNECTION, tenant_id="t1")
    return guard


@pytest.mark.parametrize("tenant", ["t1", None])
def test_l_pg2_l_pg4_l_pg5_o_escopo_e_o_alvo_com_o_sujeito_do_ator(
    guard: InMemoryAccessGuard, tenant: str | None
) -> None:
    scope = guard.authorize(
        guard.issue("ana", "t1"), PERMISSION_MANAGE_SALES, tenant_id=tenant, unit_id="u1"
    )

    assert (scope.tenant_id, scope.unit_id, scope.user_id) == ("t1", "u1", "ana")


@pytest.mark.parametrize(
    ("user", "actor_tenant", "permission", "tenant", "unit"),
    [
        ("ana", "t1", PERMISSION_MANAGE_SALES, "t1", "u2"),
        ("ana", "t1", "manage_stock", "t1", "u1"),
        ("ana", "t2", PERMISSION_MANAGE_SALES, "t1", "u1"),
        ("ana", "t1", PERMISSION_MANAGE_SALES, "t2", "u1"),
        ("ana", "t1", PERMISSION_MANAGE_SALES, "", "u1"),
        ("ana", "t1", PERMISSION_MANAGE_SALES, "t1", ""),
        ("adm", None, PERMISSION_MANAGE_SALES, None, "u1"),
        (" ", "t1", PERMISSION_MANAGE_SALES, "t1", "u1"),
    ],
)
def test_l_pg2_l_pg3_l_pg5_o_que_nao_foi_concedido_e_negado(  # noqa: PLR0913 — o alvo e o ator
    guard: InMemoryAccessGuard,
    user: str,
    actor_tenant: str | None,
    permission: str,
    tenant: str | None,
    unit: str,
) -> None:
    actor = guard.issue(user, actor_tenant)

    with pytest.raises(FakeAuthorizationRejected) as excinfo:
        guard.authorize(actor, permission, tenant_id=tenant, unit_id=unit)
    assert excinfo.value is guard.authorization_error


def test_l_pg1_autentica_so_o_ator_emitido(guard: InMemoryAccessGuard) -> None:
    actor = guard.issue("ana", "t1")

    assert guard.authenticate(SimpleNamespace(headers={"authorization": "Bearer ana"})) is actor
    for headers in ({}, {"authorization": "Bearer bia"}, {"authorization": "ana"}):
        with pytest.raises(FakeAuthenticationRejected):
            guard.authenticate(SimpleNamespace(headers=headers))
    with pytest.raises(FakeAuthorizationRejected):
        guard.authorize(object(), PERMISSION_MANAGE_SALES, unit_id="u1")


@pytest.mark.parametrize("tenant", ["t1", None])
def test_l_pg2_l_pg5_o_restaurante_inteiro(guard: InMemoryAccessGuard, tenant: str | None) -> None:
    scope = guard.authorize_tenant(
        guard.issue("dona", "t1"), PERMISSION_MANAGE_POS_CONNECTION, tenant_id=tenant
    )

    assert (scope.tenant_id, scope.user_id) == ("t1", "dona")


@pytest.mark.parametrize(
    ("actor_tenant", "tenant"), [("t2", None), ("t2", "t1"), ("t1", "t2"), ("t1", ""), (None, None)]
)
def test_l_pg2_l_pg5_outro_restaurante_e_negado(
    guard: InMemoryAccessGuard, actor_tenant: str | None, tenant: str | None
) -> None:
    actor = guard.issue("dona", actor_tenant)

    with pytest.raises(FakeAuthorizationRejected):
        guard.authorize_tenant(actor, PERMISSION_MANAGE_POS_CONNECTION, tenant_id=tenant)


def test_l_pg6_permissao_por_unidade_nao_vale_para_o_restaurante(
    guard: InMemoryAccessGuard,
) -> None:
    assert frozenset({"manage_pos_connection"}) == TENANT_WIDE_PERMISSIONS
    with pytest.raises(ValueError, match="manage_sales"):
        guard.authorize_tenant(guard.issue("ana", "t1"), PERMISSION_MANAGE_SALES)
