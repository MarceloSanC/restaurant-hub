"""As leis L-CG* do `AccessGuard` de catalog contra o fake.

Contra o adapter de produção: `tests/unit/features/catalog/adapters/test_local_access_guard.py`.
"""

import pytest

from restaurant_hub.features.catalog.application.ports.out.access_guard import (
    PERMISSION_MANAGE_PRODUCTS,
    TENANT_WIDE_PERMISSIONS,
)
from tests.fakes.features.catalog.in_memory_access_guard import FakeActor, InMemoryAccessGuard

pytestmark = pytest.mark.unit


def _guard() -> tuple[InMemoryAccessGuard, FakeActor]:
    guard = InMemoryAccessGuard()
    guard.grant_tenant(PERMISSION_MANAGE_PRODUCTS, tenant_id="t1")
    guard.grant_tenant(PERMISSION_MANAGE_PRODUCTS, tenant_id="t2")
    return guard, guard.issue("dono-1", "t1")


def test_a_permissao_do_bc_e_uma_e_tenant_wide() -> None:
    assert frozenset({"manage_products"}) == TENANT_WIDE_PERMISSIONS


@pytest.mark.parametrize("pedido", ["t1", None], ids=["nomeado", "omitido"])
def test_o_escopo_e_o_tenant_com_o_sujeito_do_token(pedido: str | None) -> None:
    guard, ator = _guard()
    escopo = guard.authorize_tenant(ator, PERMISSION_MANAGE_PRODUCTS, tenant_id=pedido)
    assert (escopo.tenant_id, escopo.user_id) == ("t1", "dono-1")


@pytest.mark.parametrize(
    ("ator", "pedido"),
    [
        (FakeActor("dono-1", "t1"), None),  # não emitido por este guard
        (None, None),
        ("emitido", "t2"),  # outro restaurante, embora concedido
        ("emitido", ""),  # vazio explícito não é ausência
        ("sem-tenant", None),
        ("sem-tenant", "t1"),
    ],
)
def test_a_recusa_e_a_sentinela_crua(ator: object, pedido: str | None) -> None:
    guard, emitido = _guard()
    atores = {"emitido": emitido, "sem-tenant": guard.issue("admin", None)}
    alvo = atores[ator] if isinstance(ator, str) else ator
    with pytest.raises(Exception) as excinfo:
        guard.authorize_tenant(alvo, PERMISSION_MANAGE_PRODUCTS, tenant_id=pedido)
    assert excinfo.value is guard.authorization_error


def test_permissao_que_nao_e_do_restaurante_e_defeito() -> None:
    guard, ator = _guard()
    with pytest.raises(ValueError, match="tenant-wide"):
        guard.authorize_tenant(ator, "manage_schedule")


def test_authenticate_le_o_sujeito_do_cabecalho() -> None:
    guard, ator = _guard()
    assert guard.authenticate({"authorization": "Bearer dono-1"}) is ator
    with pytest.raises(Exception) as excinfo:
        guard.authenticate({"authorization": "Bearer ninguem"})
    assert excinfo.value is guard.authentication_error
