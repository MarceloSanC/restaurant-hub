"""As leis L-DG1 a L-DG5 provadas contra o fake; o adapter tem o seu módulo."""

from types import SimpleNamespace

import pytest

from restaurant_hub.features.delivery.application.ports.out.access_guard import (
    PERMISSION_MANAGE_DELIVERIES,
)
from tests.fakes.features.delivery.in_memory_access_guard import (
    FakeAuthenticationRejected,
    FakeAuthorizationRejected,
    InMemoryAccessGuard,
)

pytestmark = pytest.mark.unit


@pytest.fixture
def guard() -> InMemoryAccessGuard:
    guard = InMemoryAccessGuard()
    guard.grant(PERMISSION_MANAGE_DELIVERIES, tenant_id="t1", unit_id="u1")
    return guard


@pytest.mark.parametrize("tenant", ["t1", None])
def test_l_dg2_l_dg4_l_dg5_o_escopo_e_o_alvo_com_o_sujeito_do_ator(
    guard: InMemoryAccessGuard, tenant: str | None
) -> None:
    actor = guard.issue("ana", "t1")

    unit = guard.authorize(actor, PERMISSION_MANAGE_DELIVERIES, tenant_id=tenant, unit_id="u1")

    assert (unit.tenant_id, unit.unit_id, unit.user_id) == ("t1", "u1", "ana")


@pytest.mark.parametrize(
    ("user", "actor_tenant", "permission", "tenant", "unit"),
    [
        ("ana", "t1", PERMISSION_MANAGE_DELIVERIES, "t1", "u2"),
        ("ana", "t1", "manage_stock", "t1", "u1"),
        ("ana", "t2", PERMISSION_MANAGE_DELIVERIES, "t1", "u1"),
        ("ana", "t1", PERMISSION_MANAGE_DELIVERIES, "t2", "u1"),
        ("ana", "t1", PERMISSION_MANAGE_DELIVERIES, "", "u1"),
        ("ana", "t1", PERMISSION_MANAGE_DELIVERIES, "t1", ""),
        ("adm", None, PERMISSION_MANAGE_DELIVERIES, None, "u1"),
        (" ", "t1", PERMISSION_MANAGE_DELIVERIES, "t1", "u1"),
    ],
)
def test_l_dg2_l_dg3_l_dg5_o_que_nao_foi_concedido_e_negado(  # noqa: PLR0913 — o alvo e o ator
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


def test_l_dg1_autentica_so_o_ator_emitido(guard: InMemoryAccessGuard) -> None:
    actor = guard.issue("ana", "t1")

    assert guard.authenticate(SimpleNamespace(headers={"authorization": "Bearer ana"})) is actor
    for headers in ({}, {"authorization": "Bearer bia"}, {"authorization": "ana"}):
        with pytest.raises(FakeAuthenticationRejected):
            guard.authenticate(SimpleNamespace(headers=headers))
    with pytest.raises(FakeAuthorizationRejected):
        guard.authorize(object(), PERMISSION_MANAGE_DELIVERIES, unit_id="u1")
