"""Testes de Role, Permission e do mapa RBAC (concept §5, regras 5-7)."""

import pytest

from restaurant_hub.features.identity.domain.exceptions.errors import InvalidRoleError
from restaurant_hub.features.identity.domain.value_objects.permission import (
    TENANT_WIDE_PERMISSIONS,
    Permission,
)
from restaurant_hub.features.identity.domain.value_objects.role import (
    _ROLE_PERMISSIONS,
    Role,
)

pytestmark = pytest.mark.unit

_RESTAURANT_ROLES = (Role.OWNER, Role.MANAGER, Role.HR, Role.EMPLOYEE)

# As duas capacidades que o BC `staff` introduziu no vocabulário (ADR 3.4.0006 §4).
_STAFF_PERMISSIONS = frozenset({Permission.MANAGE_STAFF, Permission.MANAGE_JOB_FUNCTIONS})

# As de escala: as quatro da Stage 4.5 (ADR 4.5.0001) e a leitura da configuração (issue #319).
_SCHEDULE_PERMISSIONS = frozenset(
    {
        Permission.VIEW_SCHEDULE,
        Permission.MANAGE_SCHEDULE,
        Permission.VIEW_OWN_SCHEDULE,
        Permission.MANAGE_SCHEDULE_SETTINGS,
        Permission.VIEW_SCHEDULE_SETTINGS,
    }
)


def test_role_e_conjunto_fechado_de_cinco_papeis() -> None:
    assert {r.value for r in Role} == {
        "platform_admin",
        "owner",
        "manager",
        "hr",
        "employee",
    }


def test_permission_e_conjunto_fechado() -> None:
    # Fixture de **fechamento de vocabulário**: existe para exigir atualização
    # consciente quando o conjunto cresce. Ela mudar é o teste funcionando —
    # a não-regressão de decisão de acesso é provada em `test_rbac_additivity.py`.
    assert {p.value for p in Permission} == {
        "manage_platform",
        "manage_tenant",
        "manage_users",
        "manage_staff",
        "manage_job_functions",
        "view_schedule",
        "manage_schedule",
        "view_own_schedule",
        "manage_schedule_settings",
        "view_schedule_settings",
        "view_users",
        "deactivate_users",
        "manage_products",
        "manage_stock",
        "manage_sales",
        "operate_menu",
        "manage_tables",
        "operate_ordering",
        "manage_attendance",
        "manage_deliveries",
        "view_module_settings",
        "manage_pos_connection",
        "view_hub",
    }


@pytest.mark.parametrize("valor", ["platform_admin", "owner", "manager", "hr", "employee"])
def test_from_string_aceita_papel_conhecido(valor: str) -> None:
    assert Role.from_string(valor).value == valor


@pytest.mark.parametrize("desconhecido", ["chef", "", "OWNER", "admin", "gerente"])
def test_from_string_rejeita_papel_desconhecido(desconhecido: str) -> None:
    with pytest.raises(InvalidRoleError, match="papel inválido"):
        Role.from_string(desconhecido)


def test_from_string_preserva_a_causa_original() -> None:
    # `raise ... from exc` mantém o ValueError do enum como causa, preservando
    # o rastro para depuração nas camadas de fora.
    with pytest.raises(InvalidRoleError) as excinfo:
        Role.from_string("chef")
    assert isinstance(excinfo.value.__cause__, ValueError)


def test_role_compara_por_valor() -> None:
    # VO: igualdade estrutural; StrEnum também compara com a própria string.
    assert Role.from_string("owner") == Role.OWNER
    assert Role.OWNER == "owner"


def test_mapa_de_permissoes_e_total_sobre_todos_os_papeis() -> None:
    # Asserção sobre as CHAVES, não sobre o tipo do retorno: se o acesso ao mapa
    # virasse `.get(role, frozenset())`, um papel sem entrada passaria a negar
    # tudo em silêncio e um assert de tipo não perceberia.
    assert set(_ROLE_PERMISSIONS) == set(Role)


@pytest.mark.parametrize(
    ("role", "esperado"),
    [
        (Role.PLATFORM_ADMIN, {Permission.MANAGE_PLATFORM}),
        (
            Role.OWNER,
            {
                Permission.MANAGE_TENANT,
                Permission.MANAGE_USERS,
                Permission.MANAGE_STAFF,
                Permission.MANAGE_JOB_FUNCTIONS,
                Permission.VIEW_SCHEDULE,
                Permission.MANAGE_SCHEDULE,
                Permission.VIEW_OWN_SCHEDULE,
                Permission.MANAGE_SCHEDULE_SETTINGS,
                Permission.VIEW_SCHEDULE_SETTINGS,
                Permission.VIEW_USERS,
                Permission.DEACTIVATE_USERS,
                Permission.MANAGE_PRODUCTS,
                Permission.MANAGE_STOCK,
                Permission.MANAGE_SALES,
                Permission.OPERATE_MENU,
                Permission.MANAGE_TABLES,
                Permission.OPERATE_ORDERING,
                Permission.MANAGE_ATTENDANCE,
                Permission.MANAGE_DELIVERIES,
                Permission.VIEW_MODULE_SETTINGS,
                Permission.MANAGE_POS_CONNECTION,
                Permission.VIEW_HUB,
            },
        ),
        (
            Role.MANAGER,
            {
                Permission.MANAGE_USERS,
                Permission.MANAGE_STAFF,
                Permission.MANAGE_JOB_FUNCTIONS,
                Permission.VIEW_SCHEDULE,
                Permission.MANAGE_SCHEDULE,
                Permission.VIEW_OWN_SCHEDULE,
                Permission.VIEW_SCHEDULE_SETTINGS,
                Permission.VIEW_USERS,
                Permission.MANAGE_PRODUCTS,
                Permission.MANAGE_STOCK,
                Permission.MANAGE_SALES,
                Permission.OPERATE_MENU,
                Permission.MANAGE_TABLES,
                Permission.OPERATE_ORDERING,
                Permission.MANAGE_ATTENDANCE,
                Permission.MANAGE_DELIVERIES,
                Permission.VIEW_MODULE_SETTINGS,
                Permission.VIEW_HUB,
            },
        ),
        (
            Role.HR,
            {
                Permission.MANAGE_USERS,
                Permission.MANAGE_STAFF,
                Permission.MANAGE_JOB_FUNCTIONS,
                Permission.VIEW_SCHEDULE,
                Permission.VIEW_OWN_SCHEDULE,
                Permission.VIEW_SCHEDULE_SETTINGS,
                Permission.VIEW_USERS,
                Permission.DEACTIVATE_USERS,
                Permission.OPERATE_MENU,
                Permission.OPERATE_ORDERING,
                Permission.MANAGE_ATTENDANCE,
                Permission.VIEW_MODULE_SETTINGS,
            },
        ),
        (
            Role.EMPLOYEE,
            {
                Permission.VIEW_OWN_SCHEDULE,
                Permission.VIEW_SCHEDULE_SETTINGS,
                Permission.OPERATE_MENU,
                Permission.OPERATE_ORDERING,
                Permission.VIEW_MODULE_SETTINGS,
            },
        ),
    ],
)
def test_conteudo_exato_do_mapa_por_papel(role: Role, esperado: set[Permission]) -> None:
    assert role.permissions == frozenset(esperado)


def test_platform_admin_nao_tem_permissao_operacional_de_restaurante() -> None:
    # concept §5 regra 7: acesso de plataforma != acesso de restaurante.
    assert Permission.MANAGE_TENANT not in Role.PLATFORM_ADMIN.permissions
    assert Permission.MANAGE_USERS not in Role.PLATFORM_ADMIN.permissions


@pytest.mark.parametrize("role", _RESTAURANT_ROLES)
def test_nenhum_papel_de_restaurante_gerencia_a_plataforma(role: Role) -> None:
    assert Permission.MANAGE_PLATFORM not in role.permissions


def test_employee_nao_tem_capacidade_de_gestao() -> None:
    """O `employee` lê a própria escala (ADR 4.5.0001), a configuração dela (issue #319) e os
    módulos (Stage 13.6), marca o que esgotou (ADR 11.3.0002) e opera a mesa (ADR 11.1.0002)."""
    assert Role.EMPLOYEE.permissions == frozenset(
        {
            Permission.VIEW_OWN_SCHEDULE,
            Permission.VIEW_SCHEDULE_SETTINGS,
            Permission.VIEW_MODULE_SETTINGS,
            Permission.OPERATE_MENU,
            Permission.OPERATE_ORDERING,
        }
    )
    assert not any(p.value.startswith("manage_") for p in Role.EMPLOYEE.permissions)


# --------------------------------------------------------------------------
# Stage 4.5 (CA11) — as permissões de escala no mapa de papéis (+ a leitura da configuração, #319)
# --------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("role", "esperado"),
    [
        (Role.OWNER, set(_SCHEDULE_PERMISSIONS)),
        (
            Role.MANAGER,
            {
                Permission.VIEW_SCHEDULE,
                Permission.MANAGE_SCHEDULE,
                Permission.VIEW_OWN_SCHEDULE,
                Permission.VIEW_SCHEDULE_SETTINGS,
            },
        ),
        (
            Role.HR,
            {
                Permission.VIEW_SCHEDULE,
                Permission.VIEW_OWN_SCHEDULE,
                Permission.VIEW_SCHEDULE_SETTINGS,
            },
        ),
        (Role.EMPLOYEE, {Permission.VIEW_OWN_SCHEDULE, Permission.VIEW_SCHEDULE_SETTINGS}),
        (Role.PLATFORM_ADMIN, set()),
    ],
)
def test_subconjunto_de_escala_por_papel(role: Role, esperado: set[Permission]) -> None:
    """ADR 4.5.0001 §Decision 3 — o mapa de escala, papel a papel."""
    assert role.permissions & _SCHEDULE_PERMISSIONS == frozenset(esperado)


def test_hr_nao_mexe_na_escala() -> None:
    """ADR 3.4.0006 §3 (mantido pelos ADRs 4.1.0004 e 4.5.0001): `hr` lê, não gerencia."""
    assert Permission.MANAGE_SCHEDULE not in Role.HR.permissions
    assert Permission.MANAGE_SCHEDULE_SETTINGS not in Role.HR.permissions


def test_so_o_owner_detem_a_configuracao_de_escala() -> None:
    """ADR 4.5.0001 §Decision 5 — tenant-wide, só do dono."""
    assert [r for r in Role if Permission.MANAGE_SCHEDULE_SETTINGS in r.permissions] == [Role.OWNER]


def test_so_quem_gerencia_contas_as_lista() -> None:
    """Issue #328 (ADR 0.0.0035) — quem convida vê quem já aceitou; o `employee`, não."""
    assert {r for r in Role if Permission.VIEW_USERS in r.permissions} == {
        r for r in Role if Permission.MANAGE_USERS in r.permissions
    }
    assert Permission.VIEW_USERS not in Role.EMPLOYEE.permissions


def test_so_dono_e_rh_desativam_conta_e_cada_um_alcanca_os_seus_papeis() -> None:
    """Issue #259 (ADR 0.0.0036), decisão do dono do produto de 2026-12-28 — a matriz inteira:
    o RH alcança gerente e funcionário; o gerente, ninguém."""
    alcance = {ator: {alvo for alvo in Role if ator.can_deactivate(alvo)} for ator in Role}

    assert alcance == {
        Role.PLATFORM_ADMIN: set(),
        Role.OWNER: {Role.OWNER, Role.MANAGER, Role.HR, Role.EMPLOYEE},
        Role.MANAGER: set(),
        Role.HR: {Role.MANAGER, Role.EMPLOYEE},
        Role.EMPLOYEE: set(),
    }
    # As duas metades concordam: quem alcança alguém é quem detém a permissão.
    assert {r for r in Role if alcance[r]} == {
        r for r in Role if Permission.DEACTIVATE_USERS in r.permissions
    }
    assert Permission.DEACTIVATE_USERS not in TENANT_WIDE_PERMISSIONS


def test_so_dono_e_gerente_mexem_nos_produtos() -> None:
    """Stage 9.1 (ADR 9.1.0002) — RH, funcionário e `platform_admin` ficam sem acesso."""
    assert [r for r in Role if Permission.MANAGE_PRODUCTS in r.permissions] == [
        Role.OWNER,
        Role.MANAGER,
    ]


def test_estoque_e_do_dono_e_do_gerente_e_por_unidade() -> None:
    """ADR 9.2.0002 — RH e funcionário não veem estoque; o gerente, só nas unidades dele."""
    assert [r for r in Role if Permission.MANAGE_STOCK in r.permissions] == [
        Role.OWNER,
        Role.MANAGER,
    ]
    assert Permission.MANAGE_STOCK not in TENANT_WIDE_PERMISSIONS


def test_faturamento_e_do_dono_e_do_gerente_e_por_unidade() -> None:
    """ADR 10.1.0003 — RH e funcionário não veem a venda; o gerente, só nas unidades dele."""
    assert [r for r in Role if Permission.MANAGE_SALES in r.permissions] == [
        Role.OWNER,
        Role.MANAGER,
    ]
    assert Permission.MANAGE_SALES not in TENANT_WIDE_PERMISSIONS


def test_todo_papel_do_restaurante_opera_o_cardapio_da_sua_unidade() -> None:
    """ADR 11.3.0002 — por unidade: quem não é membro não marca esgotado nela."""
    assert [r for r in Role if Permission.OPERATE_MENU in r.permissions] == list(_RESTAURANT_ROLES)
    assert Permission.OPERATE_MENU not in TENANT_WIDE_PERMISSIONS


def test_pedido_em_mesa_todo_papel_opera_e_so_dono_e_gerente_cadastram_mesa() -> None:
    """ADR 11.1.0002 — as duas por unidade; o `platform_admin` não tem nenhuma."""
    assert [r for r in Role if Permission.OPERATE_ORDERING in r.permissions] == list(
        _RESTAURANT_ROLES
    )
    assert [r for r in Role if Permission.MANAGE_TABLES in r.permissions] == [
        Role.OWNER,
        Role.MANAGER,
    ]
    assert not {Permission.OPERATE_ORDERING, Permission.MANAGE_TABLES} & TENANT_WIDE_PERMISSIONS


def test_ponto_e_do_dono_do_gerente_e_do_rh_e_por_unidade() -> None:
    """ADR 7.4.0002 — o funcionário consulta o próprio ponto no sistema oficial."""
    assert [r for r in Role if Permission.MANAGE_ATTENDANCE in r.permissions] == [
        Role.OWNER,
        Role.MANAGER,
        Role.HR,
    ]
    assert Permission.MANAGE_ATTENDANCE not in TENANT_WIDE_PERMISSIONS


def test_entregas_sao_do_dono_e_do_gerente_e_por_unidade() -> None:
    """ADR 12.2.0001 — RH e funcionário não veem entrega; o gerente, só nas unidades dele."""
    assert [r for r in Role if Permission.MANAGE_DELIVERIES in r.permissions] == [
        Role.OWNER,
        Role.MANAGER,
    ]
    assert Permission.MANAGE_DELIVERIES not in TENANT_WIDE_PERMISSIONS


def test_o_hub_e_do_dono_e_do_gerente_que_tambem_veem_o_ponto() -> None:
    """ADR 8.2.0001 — por unidade; quem vê o hub detém o que o ponto exige para ler."""
    who = [r for r in Role if Permission.VIEW_HUB in r.permissions]

    assert who == [Role.OWNER, Role.MANAGER]
    assert all(Permission.MANAGE_ATTENDANCE in role.permissions for role in who)
    assert Permission.VIEW_HUB not in TENANT_WIDE_PERMISSIONS


def test_so_o_dono_mexe_na_ligacao_com_o_pdv() -> None:
    """Issue #372, ADR 10.3.0002 — as chaves do PDV leem o restaurante inteiro."""
    assert [r for r in Role if Permission.MANAGE_POS_CONNECTION in r.permissions] == [Role.OWNER]


def test_todo_papel_do_restaurante_le_a_configuracao_de_escala() -> None:
    """Issue #319 — todo papel do restaurante lê a configuração; o `platform_admin`, não."""
    assert [r for r in Role if Permission.VIEW_SCHEDULE_SETTINGS in r.permissions] == list(
        _RESTAURANT_ROLES
    )


def test_todo_papel_do_restaurante_le_os_modulos_ligados() -> None:
    """Stage 13.6 (ADR 13.6.0001) — o menu de cada papel depende deles; o `platform_admin`, não."""
    assert [r for r in Role if Permission.VIEW_MODULE_SETTINGS in r.permissions] == list(
        _RESTAURANT_ROLES
    )


# --------------------------------------------------------------------------
# CA2, CA3 — as duas permissões de staff no mapa de papéis
# --------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("role", "esperado"),
    [
        (Role.OWNER, _STAFF_PERMISSIONS),
        (Role.MANAGER, _STAFF_PERMISSIONS),
        (Role.HR, _STAFF_PERMISSIONS),
        (Role.EMPLOYEE, frozenset()),
        (Role.PLATFORM_ADMIN, frozenset()),
    ],
)
def test_subconjunto_de_staff_por_papel(role: Role, esperado: frozenset[Permission]) -> None:
    """CA2 — `owner`, `manager` e `hr` detêm as duas; os outros dois, nenhuma."""
    assert role.permissions & _STAFF_PERMISSIONS == esperado


def test_hr_e_manager_tem_conjuntos_de_staff_identicos() -> None:
    """CA3 — dentro de staff, `hr` ≡ `manager` (ADR 3.4.0006 §2).

    A divergência hr/manager é por **família de operação** (escala, no Step 4),
    não por alcance. Este teste falha se alguém os separar aqui sem ADR novo.
    """
    assert Role.HR.permissions & _STAFF_PERMISSIONS == Role.MANAGER.permissions & _STAFF_PERMISSIONS


# --------------------------------------------------------------------------
# CA6, CA7 — TENANT_WIDE_PERMISSIONS
# --------------------------------------------------------------------------


def test_tenant_wide_permissions_e_a_lista_esperada_explicita() -> None:
    """CA6 — totalidade é teste (ADR 3.4.0008 §5).

    Asserção sobre o conjunto **exato**: acrescentar membro passa a ser ato
    deliberado e revisado, e não um diff de uma palavra que nada observa.
    """
    assert set(TENANT_WIDE_PERMISSIONS) == {
        Permission.MANAGE_JOB_FUNCTIONS,
        Permission.MANAGE_SCHEDULE_SETTINGS,
        Permission.VIEW_SCHEDULE_SETTINGS,
        Permission.VIEW_USERS,
        Permission.MANAGE_PRODUCTS,
        Permission.VIEW_MODULE_SETTINGS,
        Permission.MANAGE_POS_CONNECTION,
    }


@pytest.mark.parametrize(
    "permissao",
    [Permission.VIEW_SCHEDULE, Permission.MANAGE_SCHEDULE, Permission.VIEW_OWN_SCHEDULE],
)
def test_permissoes_de_escala_da_unidade_nao_sao_tenant_wide(permissao: Permission) -> None:
    """A escala mora numa unidade (ADR 4.1.0004 §1): ler, gerenciar e a própria são unit-scoped."""
    assert permissao not in TENANT_WIDE_PERMISSIONS


def test_manage_staff_nao_e_tenant_wide() -> None:
    """CA7 — mata a mutação que daria alcance cross-unidade sobre registros.

    `MANAGE_STAFF` é unit-scoped por desenho: registro de funcionário mora numa
    unidade. Pô-lo no conjunto dispensaria a unidade para todo papel unit-scoped.
    """
    assert Permission.MANAGE_STAFF not in TENANT_WIDE_PERMISSIONS
