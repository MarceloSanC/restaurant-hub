"""Value object Role — papel fixo de acesso (RBAC) e o seu conjunto de permissões.

Conjunto **fechado** de 5 papéis (overview §3; kickoff #10). Não confundir com
**função de trabalho** (cozinheiro, atendente…), que é 100% customizável por
restaurante e pertence ao BC `staff` (Step 3) — vocabulários distintos (overview §9).

O mapa `Role -> frozenset[Permission]` é fixo e **total**: todo papel tem entrada,
mesmo que vazia (concept §5, regra 6). A totalidade é guardada por teste — papel
novo sem entrada no mapa quebra a suíte em vez de falhar em silêncio.
"""

from enum import StrEnum

from restaurant_hub.features.identity.domain.exceptions.errors import InvalidRoleError
from restaurant_hub.features.identity.domain.value_objects.permission import Permission


class Role(StrEnum):
    """Papel fixo de acesso de um usuário dentro (ou fora) de um tenant."""

    PLATFORM_ADMIN = "platform_admin"
    OWNER = "owner"
    MANAGER = "manager"
    HR = "hr"
    EMPLOYEE = "employee"

    @classmethod
    def from_string(cls, value: str) -> "Role":
        """Converte texto em `Role`, com erro de domínio se o papel for desconhecido."""
        try:
            return cls(value)
        except ValueError as exc:
            raise InvalidRoleError(value) from exc

    @property
    def permissions(self) -> frozenset[Permission]:
        """Conjunto fixo de permissões deste papel."""
        return _ROLE_PERMISSIONS[self]

    def can_deactivate(self, target: "Role") -> bool:
        """True se este papel desativa e reativa contas do papel `target` (ADR 0.0.0036).

        É o alcance de `deactivate_users` por papel de conta, que o mapa de permissões não
        expressa. Papel fora da tabela não alcança ninguém.
        """
        return target in _DEACTIVATION_REACH.get(self, frozenset())


# Mapa total papel -> permissões. `platform_admin` fica restrito a MANAGE_PLATFORM:
# acesso de plataforma não é acesso de restaurante (concept §5, regra 7).
#
# `manager` e `hr` coincidem nas permissões de identity e de staff — **dentro do BC
# `staff` eles são equivalentes**: as mesmas duas permissões de equipe, com o mesmo alcance
# (as unidades de que são membros) — e **divergem na escala e nos produtos vendidos**.
# O eixo real da divergência é **família de operação**, não alcance: RH mexe no cadastro do
# funcionário; mexer na escala é do gerente e do dono (ADR 3.4.0006 §1 e §2).
#
# **Restrição vinculante (ADR 3.4.0006 §3, superado em parte pelos ADRs 4.1.0004 e
# 4.5.0001):** `hr` **não recebe permissão de escrita sobre a escala** (`manage_schedule`);
# `hr` **lê** a escala das unidades de que é membro e vê a própria. Nisso consiste a
# divergência hr/manager na escala — arquivo lido por quem estende o mapa. Na criação de usuário ela
# não pesa: `hr` cria e convida `manager`, porque `manage_schedule` se concede sem deter
# (`GRANTABLE_WITHOUT_HOLDING`, no port `action_authorizer`; issue #269, decisão do sponsor
# de 2026-12-02).
#
# `view_own_schedule` ("minha escala") é de **todo** papel do restaurante: quem trabalha na
# escala pode ter vínculo de login seja qual for o papel (Stage 3.10), e quem cria `employee`
# precisa deter o que ele detém (ADR 4.5.0001 §Decision 4). `manage_schedule_settings`,
# tenant-wide, é só do `owner` (§Decision 5). Ler a configuração, `view_schedule_settings`
# (tenant-wide), é de **todo** papel do restaurante (issue #319, decisão do dono do produto de
# 2026-12-27): as telas de escala de todo papel calculam a semana por ela. Ela vale para o
# restaurante inteiro, sem vínculo de unidade — inclusive para quem não é membro de nenhuma.
#
# `view_users` (listar as contas, issue #328) acompanha `manage_users`: quem convida vê quem já
# aceitou. É tenant-wide, e quem é escopado por unidade recebe só as contas das suas unidades
# (`User.can_view_account`, ADR 0.0.0035).
#
# `deactivate_users` (issue #259, decisão do dono do produto de 2026-12-28) é do `owner` e do
# `hr`, e **não** do `manager`: em identity, é onde os dois divergem. O `manager` segue criando
# e editando `hr` pela isenção nomeada do port `action_authorizer` (ADR 0.0.0036).
#
# `manage_products` (Stage 9.1, tenant-wide) é ler e editar os produtos vendidos: dono e
# gerente. `hr` e `employee` não têm acesso (ADR 9.1.0002); o `hr` segue criando `manager`
# pela mesma isenção, aqui provisória.
#
# `manage_stock` (estoque de insumos, Stage 9.2) é do dono e do gerente, nas unidades deles; RH e
# funcionário não têm acesso (ADR 9.2.0002).
#
# `manage_sales` (ver o faturamento e importar a venda, Stage 10.1) é do dono e do gerente, nas
# unidades deles; RH e funcionário não têm acesso (ADR 10.1.0003).
#
# `operate_menu` (Stage 11.3) é de **todo** papel do restaurante, nas unidades de que é membro:
# quem está no salão ou na cozinha é quem vê o prato acabar. Preço e ordem do cardápio seguem em
# `manage_products` (ADR 11.3.0002).
#
# Pedido em mesa (Stage 11.1, ADR 11.1.0002): `operate_ordering` é de **todo** papel do restaurante,
# nas unidades de que é membro, porque quem atende e quem cozinha têm login de funcionário.
# `manage_tables` é do dono e do gerente.
#
# `manage_attendance` (ponto, Stage 7.4) é do dono, do gerente e do RH, nas unidades deles; o
# funcionário consulta o próprio ponto no sistema oficial (ADR 7.4.0002).
#
# `manage_deliveries` (entregas próprias, Stage 12.2) segue a mesma regra (ADR 12.2.0001).
#
# `view_module_settings` (Stage 13.6, tenant-wide) é de **todo** papel do restaurante: o menu de
# cada um depende dos módulos ligados (ADR 13.6.0001).
#
# `manage_pos_connection` (as chaves do PDV e a loja de cada unidade, Stage 10.3, tenant-wide) é só
# do dono (ADR 10.3.0002). Não se concede sem deter.
#
# `view_hub` (os painéis da operação, Stage 8.2) é do dono e do gerente, nas unidades deles; RH e
# funcionário não têm acesso (ADR 8.2.0001).
_ROLE_PERMISSIONS: dict[Role, frozenset[Permission]] = {
    Role.PLATFORM_ADMIN: frozenset({Permission.MANAGE_PLATFORM}),
    Role.OWNER: frozenset(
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
        }
    ),
    Role.MANAGER: frozenset(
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
        }
    ),
    Role.HR: frozenset(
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
        }
    ),
    Role.EMPLOYEE: frozenset(
        {
            Permission.VIEW_OWN_SCHEDULE,
            Permission.VIEW_SCHEDULE_SETTINGS,
            Permission.OPERATE_MENU,
            Permission.OPERATE_ORDERING,
            Permission.VIEW_MODULE_SETTINGS,
        }
    ),
}

# De que papéis cada papel desativa e reativa a conta (issue #259, ADR 0.0.0036). O `hr` alcança
# `manager` e `employee`: nem o dono, nem outro `hr`.
_DEACTIVATION_REACH: dict[Role, frozenset[Role]] = {
    Role.OWNER: frozenset({Role.OWNER, Role.MANAGER, Role.HR, Role.EMPLOYEE}),
    Role.HR: frozenset({Role.MANAGER, Role.EMPLOYEE}),
}
