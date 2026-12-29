"""As leis L-BG* do `AccessGuard` de billing contra o fake.

Contra o adapter de produção: `tests/unit/features/billing/adapters/test_local_access_guard.py`.
"""

import pytest

from restaurant_hub.features.billing.application.ports.out.access_guard import (
    PERMISSION_MANAGE_TENANT,
)
from tests.fakes.features.billing.in_memory_access_guard import FakeActor, InMemoryAccessGuard

pytestmark = pytest.mark.unit


@pytest.mark.parametrize("pedido", ["t1", None], ids=["nomeado", "omitido"])
def test_o_escopo_e_o_tenant_com_o_sujeito_do_token(pedido: str | None) -> None:
    guard = InMemoryAccessGuard()
    dono = guard.issue("dono-1", "t1")
    escopo = guard.authorize_tenant(dono, PERMISSION_MANAGE_TENANT, tenant_id=pedido)
    assert (escopo.tenant_id, escopo.user_id) == ("t1", "dono-1")


@pytest.mark.parametrize("pedido", ["t2", ""])
def test_outro_restaurante_ou_vazio_e_a_sentinela_crua(pedido: str) -> None:
    guard = InMemoryAccessGuard()
    dono = guard.issue("dono-1", "t1")
    with pytest.raises(Exception) as excinfo:
        guard.authorize_tenant(dono, PERMISSION_MANAGE_TENANT, tenant_id=pedido)
    assert excinfo.value is guard.authorization_error


@pytest.mark.parametrize("pedido", ["t1", None])
def test_o_admin_nao_tem_restaurante(pedido: str | None) -> None:
    guard = InMemoryAccessGuard()
    with pytest.raises(Exception) as excinfo:
        guard.authorize_tenant(guard.issue_admin("a"), PERMISSION_MANAGE_TENANT, tenant_id=pedido)
    assert excinfo.value is guard.authorization_error


def test_a_plataforma_e_so_do_admin_emitido() -> None:
    guard = InMemoryAccessGuard()
    assert guard.authorize_platform(guard.issue_admin("admin-1")).user_id == "admin-1"
    for negado in (guard.issue("dono-1", "t1"), FakeActor("admin-1", None), None):
        with pytest.raises(Exception) as excinfo:
            guard.authorize_platform(negado)
        assert excinfo.value is guard.authorization_error


def test_outra_permissao_e_defeito() -> None:
    guard = InMemoryAccessGuard()
    with pytest.raises(ValueError, match="'manage_platform'"):
        guard.authorize_tenant(guard.issue("dono-1", "t1"), "manage_platform")


def test_authenticate_le_o_sujeito_do_cabecalho() -> None:
    guard = InMemoryAccessGuard()
    dono = guard.issue("dono-1", "t1")
    assert guard.authenticate({"authorization": "Bearer dono-1"}) is dono
    for cabecalho in ({"authorization": "Bearer ninguem"}, {}):
        with pytest.raises(Exception) as excinfo:
            guard.authenticate(cabecalho)
        assert excinfo.value is guard.authentication_error
