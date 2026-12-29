"""As leis L-TG1 a L-TG6 provadas contra o fake; o adapter tem o seu módulo."""

from types import SimpleNamespace

import pytest

from restaurant_hub.features.timeclock.application.ports.out.access_guard import (
    PERMISSION_MANAGE_ATTENDANCE,
    PERMISSION_MANAGE_TENANT,
    TENANT_WIDE_PERMISSIONS,
)
from tests.fakes.features.timeclock.in_memory_access_guard import (
    FakeAuthenticationRejected,
    FakeAuthorizationRejected,
    InMemoryAccessGuard,
)

pytestmark = pytest.mark.unit


@pytest.fixture
def guard() -> InMemoryAccessGuard:
    guard = InMemoryAccessGuard()
    guard.grant(PERMISSION_MANAGE_ATTENDANCE, tenant_id="t1", unit_id="u1")
    guard.grant_tenant(PERMISSION_MANAGE_TENANT, tenant_id="t1")
    return guard


@pytest.mark.parametrize("tenant", ["t1", None])
def test_l_tg2_l_tg4_l_tg5_o_escopo_e_o_alvo_com_o_sujeito_do_ator(
    guard: InMemoryAccessGuard, tenant: str | None
) -> None:
    actor = guard.issue("ana", "t1")

    unit = guard.authorize(actor, PERMISSION_MANAGE_ATTENDANCE, tenant_id=tenant, unit_id="u1")
    whole = guard.authorize_tenant(actor, PERMISSION_MANAGE_TENANT, tenant_id=tenant)

    assert (unit.tenant_id, unit.unit_id, unit.user_id) == ("t1", "u1", "ana")
    assert (whole.tenant_id, whole.user_id) == ("t1", "ana")


@pytest.mark.parametrize(
    ("user", "actor_tenant", "permission", "tenant", "unit"),
    [
        ("ana", "t1", PERMISSION_MANAGE_ATTENDANCE, "t1", "u2"),
        ("ana", "t1", PERMISSION_MANAGE_TENANT, "t1", "u1"),
        ("ana", "t2", PERMISSION_MANAGE_ATTENDANCE, "t1", "u1"),
        ("ana", "t1", PERMISSION_MANAGE_ATTENDANCE, "t2", "u1"),
        ("ana", "t1", PERMISSION_MANAGE_ATTENDANCE, "", "u1"),
        ("ana", "t1", PERMISSION_MANAGE_ATTENDANCE, "t1", ""),
        ("adm", None, PERMISSION_MANAGE_ATTENDANCE, None, "u1"),
        (" ", "t1", PERMISSION_MANAGE_ATTENDANCE, "t1", "u1"),
    ],
)
def test_l_tg2_l_tg3_l_tg5_o_que_nao_foi_concedido_e_negado(  # noqa: PLR0913 — o alvo e o ator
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


def test_l_tg6_so_permissao_do_restaurante_inteiro(guard: InMemoryAccessGuard) -> None:
    actor = guard.issue("ana", "t1")

    assert frozenset({"manage_tenant"}) == TENANT_WIDE_PERMISSIONS
    with pytest.raises(ValueError, match="manage_attendance"):
        guard.authorize_tenant(actor, PERMISSION_MANAGE_ATTENDANCE)
    with pytest.raises(FakeAuthorizationRejected):
        guard.authorize_tenant(actor, PERMISSION_MANAGE_TENANT, tenant_id="t2")
    with pytest.raises(FakeAuthorizationRejected):
        guard.authorize_tenant(guard.issue("adm", None), PERMISSION_MANAGE_TENANT)


def test_l_tg1_autentica_so_o_ator_emitido(guard: InMemoryAccessGuard) -> None:
    actor = guard.issue("ana", "t1")

    assert guard.authenticate(SimpleNamespace(headers={"authorization": "Bearer ana"})) is actor
    for headers in ({}, {"authorization": "Bearer bia"}, {"authorization": "ana"}):
        with pytest.raises(FakeAuthenticationRejected):
            guard.authenticate(SimpleNamespace(headers=headers))
    with pytest.raises(FakeAuthorizationRejected):
        guard.authorize(object(), PERMISSION_MANAGE_ATTENDANCE, unit_id="u1")
