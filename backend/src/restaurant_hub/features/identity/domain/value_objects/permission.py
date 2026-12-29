"""Value object Permission — capacidades de acesso do BC identity.

É o **eixo A** do modelo de acesso: o que um papel *faz*. A **visibilidade de
unidade** (quais unidades um usuário enxerga) é o eixo B, resolvido por `User` a
partir do papel e das `UnitMembership` — "ver o tenant inteiro" **não** é uma
permissão, é bypass de escopo (concept §3, §5).

Semente enxuta do BC identity; as Stages/BCs seguintes (`staff`, `scheduling`)
estendem o vocabulário com as suas próprias capacidades.

**As permissões divergem no eixo de unidade**, e a divergência é declarada aqui:
`MANAGE_STAFF` é **unit-scoped** (o registro de funcionário mora numa unidade e
a ação tem de nomeá-la), enquanto `MANAGE_JOB_FUNCTIONS` é **tenant-wide** (o
catálogo de funções pertence ao restaurante — `workforce.md` §3.2 — e não tem
unidade a nomear). Uma permissão só não pode ser as duas coisas, e é por isso
que são duas (ADR 3.4.0006 §4).

**As de escala** (Stage 4.5, ADR 4.5.0001): `VIEW_SCHEDULE` (ler a escala e o calendário),
`MANAGE_SCHEDULE` (editar, avaliar, aceitar aviso e publicar — salvar é editar) e
`VIEW_OWN_SCHEDULE` ("minha escala") são **unit-scoped**: a escala é da unidade.
`MANAGE_SCHEDULE_SETTINGS` (a configuração de escala do restaurante, que a Stage 4.8 consome) é
**tenant-wide**, como `MANAGE_JOB_FUNCTIONS`. `VIEW_SCHEDULE_SETTINGS` (ler essa configuração,
issue #319) também é **tenant-wide**: a configuração não tem unidade a nomear, e
`VIEW_OWN_SCHEDULE`, que todo papel já detém, não serve — é unit-scoped, e uma permissão só não
pode ser as duas coisas.

`VIEW_USERS` (listar as contas do restaurante, issue #328) é **tenant-wide**: a pergunta é "quem
tem acesso aqui", sem unidade a nomear. Quais contas aparecem para quem é escopado por unidade é
do eixo B (`User.can_view_account`). Editar o acesso de uma conta segue `MANAGE_USERS`, que é
unit-scoped (ADR 0.0.0035).

`DEACTIVATE_USERS` (desativar e reativar conta, issue #259) é **unit-scoped**: quem é escopado
por unidade só desativa conta cujas unidades são todas suas. Quais papéis cada um alcança é de
`Role.can_deactivate` (ADR 0.0.0036).

`MANAGE_STOCK` (estoque de insumos, Stage 9.2, ADR 9.2.0002) é **unit-scoped**: o saldo é da
unidade.

`MANAGE_SALES` (ver o faturamento e importar a venda, Stage 10.1, ADR 10.1.0003) é
**unit-scoped**: a venda é da unidade.

`OPERATE_MENU` (cardápio, Stage 11.3, ADR 11.3.0002) é **unit-scoped**: ver o cardápio da unidade
e marcar nela o que esgotou.

**As de pedido em mesa** (Stage 11.1, ADR 11.1.0002) são **unit-scoped**: `MANAGE_TABLES`
(cadastrar mesa e trocar o código dela) e `OPERATE_ORDERING` (abrir e encerrar atendimento, lançar
pedido e tocar a fila da cozinha).

`MANAGE_ATTENDANCE` (ver o previsto contra o realizado e sincronizar o relógio de ponto, Stage 7.4,
ADR 7.4.0002) é **unit-scoped**: o relógio atende uma unidade.

`MANAGE_DELIVERIES` (entregadores e entregas próprias, Stage 12.2, ADR 12.2.0001) é
**unit-scoped**: entregador e entrega são da unidade.

`VIEW_MODULE_SETTINGS` (ler os módulos ligados, Stage 13.6, ADR 13.6.0001) é **tenant-wide**: a
configuração é do restaurante, e o menu de todo papel depende dela. Ligar e desligar é
`MANAGE_TENANT`.

`MANAGE_POS_CONNECTION` (as chaves do PDV e a loja de cada unidade, Stage 10.3, ADR 10.3.0002) é
**tenant-wide**: um par de chaves lê o restaurante inteiro.

`VIEW_HUB` (os painéis da operação, Stage 8.2, ADR 8.2.0001) é **unit-scoped**, também na Unidade
Geral: ela soma as unidades que a pessoa enxerga, autorizadas uma a uma.
"""

from enum import StrEnum


class Permission(StrEnum):
    """Capacidade de acesso concedida por um papel."""

    MANAGE_PLATFORM = "manage_platform"
    MANAGE_TENANT = "manage_tenant"
    MANAGE_USERS = "manage_users"
    MANAGE_STAFF = "manage_staff"
    MANAGE_JOB_FUNCTIONS = "manage_job_functions"
    VIEW_SCHEDULE = "view_schedule"
    MANAGE_SCHEDULE = "manage_schedule"
    VIEW_OWN_SCHEDULE = "view_own_schedule"
    MANAGE_SCHEDULE_SETTINGS = "manage_schedule_settings"
    VIEW_SCHEDULE_SETTINGS = "view_schedule_settings"
    VIEW_USERS = "view_users"
    DEACTIVATE_USERS = "deactivate_users"
    MANAGE_PRODUCTS = "manage_products"
    MANAGE_STOCK = "manage_stock"
    MANAGE_SALES = "manage_sales"
    OPERATE_MENU = "operate_menu"
    MANAGE_TABLES = "manage_tables"
    OPERATE_ORDERING = "operate_ordering"
    MANAGE_ATTENDANCE = "manage_attendance"
    MANAGE_DELIVERIES = "manage_deliveries"
    VIEW_MODULE_SETTINGS = "view_module_settings"
    MANAGE_POS_CONNECTION = "manage_pos_connection"
    VIEW_HUB = "view_hub"


# Permissões cujo alvo é o **restaurante**, não a unidade — o critério de entrada
# neste conjunto e o único. Quem exerce uma delas fica dispensado de declarar a
# unidade alvo no passo 4 de `AuthorizeActionUseCase` (ADR 3.4.0008 §1 e §2).
#
# A dispensa é **por permissão, nunca por papel**: um papel unit-scoped continua
# unit-scoped para todo o resto que detém. Por isso `MANAGE_STAFF` está fora
# **de propósito** — registro de funcionário mora numa unidade, e pô-lo aqui
# daria alcance cross-unidade sobre cadastros (ADR 3.4.0008 §3).
#
# Acrescentar membro aqui é ato deliberado e revisado: há teste com lista
# esperada explícita, então a entrada nova não passa como diff de uma palavra
# (ADR 3.4.0008 §5).
#
# `MANAGE_SCHEDULE_SETTINGS` entra pelo mesmo critério: o alvo é a configuração do
# **restaurante** (ADR 4.5.0001 §Decision 1). As outras três de escala ficam fora — a escala
# mora numa unidade. `VIEW_SCHEDULE_SETTINGS` (issue #319) entra pelo mesmo critério: lê a
# mesma configuração do restaurante. `VIEW_USERS` (issue #328) entra porque a listagem de contas
# é do restaurante; ela só **lê**, e a visibilidade filtra o que volta (ADR 0.0.0035).
# `MANAGE_PRODUCTS` (Stage 9.1) entra porque o produto vendido é do restaurante, não da unidade
# (ADR 9.1.0002).
# `VIEW_MODULE_SETTINGS` (Stage 13.6) entra porque os módulos ligados são do restaurante.
# `MANAGE_POS_CONNECTION` (Stage 10.3) entra porque as chaves do PDV são do restaurante, e só o dono
# a detém (ADR 10.3.0002).
TENANT_WIDE_PERMISSIONS: frozenset[Permission] = frozenset(
    {
        Permission.MANAGE_JOB_FUNCTIONS,
        Permission.MANAGE_SCHEDULE_SETTINGS,
        Permission.VIEW_SCHEDULE_SETTINGS,
        Permission.VIEW_USERS,
        Permission.MANAGE_PRODUCTS,
        Permission.VIEW_MODULE_SETTINGS,
        Permission.MANAGE_POS_CONNECTION,
    }
)
