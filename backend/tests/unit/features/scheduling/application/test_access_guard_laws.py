"""As leis L-SG1…L-SG6 do `AccessGuard` de scheduling, provadas contra o fake (CA21).

A 4.4/4.5 acrescentam o tradutor de produção à mesma prova.
"""

import pytest

from restaurant_hub.features.scheduling.application.ports.out.access_guard import (
    PERMISSION_MANAGE_SCHEDULE,
    PERMISSION_MANAGE_SCHEDULE_SETTINGS,
    PERMISSION_VIEW_OWN_SCHEDULE,
    PERMISSION_VIEW_SCHEDULE,
    PERMISSION_VIEW_SCHEDULE_SETTINGS,
    TENANT_WIDE_PERMISSIONS,
)
from tests.fakes.features.scheduling.in_memory_access_guard import (
    FakeActor,
    InMemoryAccessGuard,
)

pytestmark = pytest.mark.unit

_T, _U, _U2 = "t1", "u1", "u2"


def _guard() -> tuple[InMemoryAccessGuard, FakeActor]:
    guard = InMemoryAccessGuard()
    ator = guard.issue("user-1", _T)
    guard.grant(PERMISSION_MANAGE_SCHEDULE, tenant_id=_T, unit_id=_U)
    return guard, ator


def test_permissoes_sao_os_tres_valores_do_concept() -> None:
    assert (PERMISSION_VIEW_SCHEDULE, PERMISSION_MANAGE_SCHEDULE, PERMISSION_VIEW_OWN_SCHEDULE) == (
        "view_schedule",
        "manage_schedule",
        "view_own_schedule",
    )


def test_l_sg2_o_escopo_confirma_o_alvo_pedido() -> None:
    guard, ator = _guard()
    escopo = guard.authorize(ator, PERMISSION_MANAGE_SCHEDULE, tenant_id=_T, unit_id=_U)
    assert (escopo.tenant_id, escopo.unit_id) == (_T, _U)


def test_l_sg4_o_sujeito_e_o_do_ator() -> None:
    guard, ator = _guard()
    escopo = guard.authorize(ator, PERMISSION_MANAGE_SCHEDULE, tenant_id=_T, unit_id=_U)
    assert escopo.user_id == "user-1"


@pytest.mark.parametrize(
    ("permissao", "tenant", "unidade"),
    [
        (PERMISSION_MANAGE_SCHEDULE, _T, _U2),  # L-SG3 — outra unidade
        (PERMISSION_VIEW_SCHEDULE, _T, _U),  # L-SG3 — outra permissão
        (PERMISSION_MANAGE_SCHEDULE, "t2", _U),  # L-SG2 — outro tenant
    ],
)
def test_l_sg1_l_sg3_alvo_nao_concedido_levanta_a_sentinela_crua(
    permissao: str, tenant: str, unidade: str
) -> None:
    guard, ator = _guard()
    with pytest.raises(Exception) as excinfo:
        guard.authorize(ator, permissao, tenant_id=tenant, unit_id=unidade)
    assert excinfo.value is guard.authorization_error


@pytest.mark.parametrize(
    "ator_invalido",
    [None, FakeActor(user_id="user-1", tenant_id=_T)],  # nulo; forjado (não emitido)
)
def test_l_sg1_ator_nao_emitido_e_negado(ator_invalido: object) -> None:
    guard, _ = _guard()
    with pytest.raises(Exception) as excinfo:
        guard.authorize(ator_invalido, PERMISSION_MANAGE_SCHEDULE, tenant_id=_T, unit_id=_U)
    assert excinfo.value is guard.authorization_error


@pytest.mark.parametrize(("user_id", "tenant"), [("user-1", None), ("  ", _T), ("", _T)])
def test_l_sg2_l_sg4_ator_sem_tenant_ou_sem_sujeito_e_negado_mesmo_concedido(
    user_id: str, tenant: str | None
) -> None:
    guard, _ = _guard()
    ator = guard.issue(user_id, tenant)
    with pytest.raises(Exception) as excinfo:
        guard.authorize(ator, PERMISSION_MANAGE_SCHEDULE, tenant_id=_T, unit_id=_U)
    assert excinfo.value is guard.authorization_error


def test_l_sg2_ator_de_outro_tenant_e_negado_mesmo_com_o_alvo_concedido() -> None:
    guard, ator = _guard()
    guard.grant(PERMISSION_MANAGE_SCHEDULE, tenant_id="t2", unit_id=_U)
    with pytest.raises(Exception) as excinfo:
        guard.authorize(ator, PERMISSION_MANAGE_SCHEDULE, tenant_id="t2", unit_id=_U)
    assert excinfo.value is guard.authorization_error


@pytest.mark.parametrize(("tenant", "unidade"), [(_T, ""), (_T, "  "), ("", _U)])
def test_l_sg2_alvo_vazio_nunca_vira_escopo_mesmo_concedido(tenant: str, unidade: str) -> None:
    """Inclui o tenant `""` **explícito** com o alvo do ator concedido: só a ausência (`None`)
    é resolvida para o tenant do ator (L-SG5) — a mesma régua do adapter."""
    guard, ator = _guard()
    guard.grant(PERMISSION_MANAGE_SCHEDULE, tenant_id=tenant, unit_id=unidade)
    with pytest.raises(Exception) as excinfo:
        guard.authorize(ator, PERMISSION_MANAGE_SCHEDULE, tenant_id=tenant, unit_id=unidade)
    assert excinfo.value is guard.authorization_error


def test_l_sg3_cada_alvo_e_uma_chamada_registrada() -> None:
    guard, ator = _guard()
    guard.grant(PERMISSION_MANAGE_SCHEDULE, tenant_id=_T, unit_id=_U2)
    guard.authorize(ator, PERMISSION_MANAGE_SCHEDULE, tenant_id=_T, unit_id=_U)
    guard.authorize(ator, PERMISSION_MANAGE_SCHEDULE, tenant_id=_T, unit_id=_U2)
    assert guard.calls == [
        f"authorize({PERMISSION_MANAGE_SCHEDULE},{_T},{_U})",
        f"authorize({PERMISSION_MANAGE_SCHEDULE},{_T},{_U2})",
    ]


# ---------------------------------------------------------------------------
# Stage 4.5 — L-SG5 (tenant omitido) e `authenticate` (ADR 4.5.0003)
# ---------------------------------------------------------------------------


def test_l_sg5_tenant_omitido_e_o_do_ator() -> None:
    guard, ator = _guard()
    escopo = guard.authorize(ator, PERMISSION_MANAGE_SCHEDULE, unit_id=_U)
    assert (escopo.tenant_id, escopo.unit_id, escopo.user_id) == (_T, _U, "user-1")


def test_l_sg5_tenant_omitido_registra_a_chamada_sem_tenant() -> None:
    guard, ator = _guard()
    guard.authorize(ator, PERMISSION_MANAGE_SCHEDULE, unit_id=_U)
    assert guard.calls == [f"authorize({PERMISSION_MANAGE_SCHEDULE},None,{_U})"]


def test_l_sg5_ator_sem_tenant_e_negado_com_o_tenant_omitido() -> None:
    guard, _ = _guard()
    administrador = guard.issue("admin-1", None)
    guard.grant(PERMISSION_MANAGE_SCHEDULE, tenant_id="", unit_id=_U)
    with pytest.raises(Exception) as excinfo:
        guard.authorize(administrador, PERMISSION_MANAGE_SCHEDULE, unit_id=_U)
    assert excinfo.value is guard.authorization_error


def test_l_sg3_tenant_omitido_nao_alcanca_unidade_nao_concedida() -> None:
    guard, ator = _guard()
    with pytest.raises(Exception) as excinfo:
        guard.authorize(ator, PERMISSION_MANAGE_SCHEDULE, unit_id=_U2)
    assert excinfo.value is guard.authorization_error


def test_authenticate_devolve_o_ator_emitido_pelo_sujeito_do_cabecalho() -> None:
    guard, ator = _guard()
    assert guard.authenticate({"authorization": "Bearer user-1"}) is ator


@pytest.mark.parametrize(
    "pedido",
    [{}, {"authorization": "user-1"}, {"authorization": "Bearer desconhecido"}, None],
    ids=["sem-cabecalho", "sem-bearer", "sujeito-nao-emitido", "pedido-nulo"],
)
def test_l_sg1_authenticate_sem_credencial_levanta_a_sentinela_crua(pedido: object) -> None:
    guard, _ = _guard()
    with pytest.raises(Exception) as excinfo:
        guard.authenticate(pedido)
    assert excinfo.value is guard.authentication_error


# ---------------------------------------------------------------------------
# Stage 4.8 — L-SG6: o restaurante inteiro (ADR 4.8.0001 §4)
# ---------------------------------------------------------------------------

_CONFIG = PERMISSION_MANAGE_SCHEDULE_SETTINGS


def _guard_do_dono() -> tuple[InMemoryAccessGuard, FakeActor]:
    guard = InMemoryAccessGuard()
    dono = guard.issue("dono-1", _T)
    guard.grant_tenant(_CONFIG, tenant_id=_T)
    return guard, dono


def test_l_sg6_as_permissoes_tenant_wide_sao_so_as_da_configuracao() -> None:
    """Gravar (Stage 4.8) e ler (issue #319) a configuração; nenhuma outra."""
    assert (
        frozenset({"manage_schedule_settings", "view_schedule_settings"})
        == TENANT_WIDE_PERMISSIONS
        == frozenset({PERMISSION_MANAGE_SCHEDULE_SETTINGS, PERMISSION_VIEW_SCHEDULE_SETTINGS})
    )


@pytest.mark.parametrize("pedido", [_T, None], ids=["tenant-nomeado", "tenant-omitido"])
def test_l_sg6_o_escopo_e_o_tenant_com_o_sujeito(pedido: str | None) -> None:
    guard, dono = _guard_do_dono()
    escopo = guard.authorize_tenant(dono, _CONFIG, tenant_id=pedido)
    assert (escopo.tenant_id, escopo.user_id) == (_T, "dono-1")
    assert guard.calls == [f"authorize_tenant({_CONFIG},{pedido})"]


@pytest.mark.parametrize(
    "permissao",
    [PERMISSION_MANAGE_SCHEDULE, PERMISSION_VIEW_SCHEDULE, PERMISSION_VIEW_OWN_SCHEDULE],
)
def test_l_sg6_permissao_da_unidade_no_alvo_restaurante_e_defeito(permissao: str) -> None:
    guard, dono = _guard_do_dono()
    with pytest.raises(ValueError, match="tenant-wide"):
        guard.authorize_tenant(dono, permissao)


def test_l_sg6_concessao_de_unidade_nao_concede_o_restaurante() -> None:
    guard, ator = _guard()
    guard.grant(_CONFIG, tenant_id=_T, unit_id=_U)
    with pytest.raises(Exception) as excinfo:
        guard.authorize_tenant(ator, _CONFIG)
    assert excinfo.value is guard.authorization_error


@pytest.mark.parametrize(
    ("user_id", "tenant_do_ator", "pedido"),
    [
        ("dono-2", None, None),  # sem tenant, omitido (L-SG5)
        ("dono-2", None, _T),  # sem tenant, nomeado (L-SG2)
        ("  ", _T, None),  # sem sujeito (L-SG4)
        ("dono-2", "t2", _T),  # outro tenant (L-SG2)
        ("dono-2", _T, ""),  # alvo vazio explícito (L-SG2)
    ],
)
def test_l_sg6_ator_ou_alvo_invalido_e_negado_mesmo_concedido(
    user_id: str, tenant_do_ator: str | None, pedido: str | None
) -> None:
    guard, _ = _guard_do_dono()
    guard.grant_tenant(_CONFIG, tenant_id="")
    guard.grant_tenant(_CONFIG, tenant_id="t2")
    ator = guard.issue(user_id, tenant_do_ator)
    with pytest.raises(Exception) as excinfo:
        guard.authorize_tenant(ator, _CONFIG, tenant_id=pedido)
    assert excinfo.value is guard.authorization_error


def test_l_sg6_ator_nao_emitido_e_negado() -> None:
    guard, _ = _guard_do_dono()
    with pytest.raises(Exception) as excinfo:
        guard.authorize_tenant(FakeActor(user_id="dono-1", tenant_id=_T), _CONFIG)
    assert excinfo.value is guard.authorization_error
