"""As leis L-CG* do `AccessGuard` de catalog contra o fake.

Contra o adapter de produção: `tests/unit/features/catalog/adapters/test_local_access_guard.py`.
"""

import pytest

from restaurant_hub.features.catalog.application.ports.out.access_guard import (
    PERMISSION_MANAGE_PRODUCTS,
    PERMISSION_OPERATE_MENU,
    TENANT_WIDE_PERMISSIONS,
)
from tests.fakes.features.catalog.in_memory_access_guard import FakeActor, InMemoryAccessGuard

pytestmark = pytest.mark.unit


def _guard() -> tuple[InMemoryAccessGuard, FakeActor]:
    guard = InMemoryAccessGuard()
    guard.grant_tenant(PERMISSION_MANAGE_PRODUCTS, tenant_id="t1")
    guard.grant_tenant(PERMISSION_MANAGE_PRODUCTS, tenant_id="t2")
    return guard, guard.issue("dono-1", "t1")


def test_so_manage_products_e_tenant_wide() -> None:
    assert frozenset({"manage_products"}) == TENANT_WIDE_PERMISSIONS
    assert PERMISSION_OPERATE_MENU == "operate_menu"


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


# --- L-CG6: uma unidade ----------------------------------------------------


@pytest.mark.parametrize("pedido", ["t1", None], ids=["nomeado", "omitido"])
def test_a_unidade_autorizada_e_a_pedida(pedido: str | None) -> None:
    guard, ator = _guard()
    guard.grant_unit(PERMISSION_OPERATE_MENU, tenant_id="t1", unit_id="u1")
    escopo = guard.authorize(ator, PERMISSION_OPERATE_MENU, tenant_id=pedido, unit_id="u1")
    assert (escopo.tenant_id, escopo.unit_id, escopo.user_id) == ("t1", "u1", "dono-1")


@pytest.mark.parametrize(
    ("ator", "permissao", "tenant", "unidade"),
    [
        ("emitido", PERMISSION_OPERATE_MENU, "t1", "u2"),  # outra unidade
        ("emitido", PERMISSION_MANAGE_PRODUCTS, "t1", "u1"),  # outra permissão
        ("emitido", PERMISSION_OPERATE_MENU, "t2", "u1"),  # outro restaurante, concedido
        ("sem-tenant", PERMISSION_OPERATE_MENU, "t1", "u1"),
        (None, PERMISSION_OPERATE_MENU, "t1", "u1"),
    ],
)
def test_a_recusa_por_unidade_e_a_sentinela_crua(
    ator: str | None, permissao: str, tenant: str, unidade: str
) -> None:
    guard, emitido = _guard()
    for alvo in ("t1", "t2"):
        guard.grant_unit(PERMISSION_OPERATE_MENU, tenant_id=alvo, unit_id="u1")
    atores = {"emitido": emitido, "sem-tenant": guard.issue("admin", None), None: None}
    with pytest.raises(Exception) as excinfo:
        guard.authorize(atores[ator], permissao, tenant_id=tenant, unit_id=unidade)
    assert excinfo.value is guard.authorization_error
