"""Port de saída: a decisão de acesso que os use cases de identity consomem (Stage 2.7).

Os use cases de identity que agem em nome de um ator autenticado autorizam o alvo do
próprio command **antes de qualquer outra instrução** (ADR 0.0.0020, ADR 2.7.0001).
Quem decide continua sendo um só: `AuthorizeActionUseCase`, que cumpre este port
estruturalmente. O use case **declara** o requisito; não o avalia.

**Um port de saída sem adapter — divergência declarada do LAYOUT §5** (ADR 2.7.0001
§Decision 2). A decisão de acesso é do próprio identity, então não há mundo externo
a adaptar; o port existe para que o use case dependa de interface e para que o teste
negue com um dublê (`tests/fakes/features/identity/stub_action_authorizers.py`).

**`required_permissions_for_role` mora aqui** pelo mesmo motivo que o vocabulário de
staff mora no módulo do port dele (ADR 3.7.0001 §Decision 5): o use case precisa da
regra e não pode importar o adapter HTTP, onde ela nasceu (Stage 2.4). A borda (o
router) a importa daqui, e o que ela decide continua igual.
"""

from typing import Protocol

from restaurant_hub.features.identity.application.dtos.commands import (
    AuthorizeActionCommand,
)
from restaurant_hub.features.identity.application.dtos.results import AuthorizedActor
from restaurant_hub.features.identity.domain.value_objects.permission import Permission
from restaurant_hub.features.identity.domain.value_objects.role import Role


class ActionAuthorizer(Protocol):
    """Autoriza um pedido de ação, ou levanta o erro da primeira checagem que falhar."""

    def execute(self, command: AuthorizeActionCommand) -> AuthorizedActor:
        """Mesmo contrato de `AuthorizeActionUseCase.execute` (ADR 2.2.0002)."""
        ...


# Permissões que quem cria um usuário pode conceder **sem detê-las** — as únicas exceções a
# "não se concede o que não se detém" (issue #269; ADR 4.5.0001 §Decision 6, revisão de
# 2026-12-02). Decisão do sponsor: o `hr` volta a criar e convidar `manager` sem ganhar
# `manage_schedule` — mexer na escala segue só do gerente e do dono (ADR 3.4.0006 §1).
#
# **Lista explícita, não família derivada.** Hoje isentar "as permissões de escala" em bloco
# daria a mesma matriz de quem cria quem; a diferença é o futuro, e é fail-closed. A família
# isentaria `manage_schedule_settings` (tenant-wide, só do `owner`): se a Stage 4.8 a
# alargasse ao `manager` — alargamento que exige decisão nova do sponsor (ADR 4.5.0001
# §Decision 5) —, o `hr` passaria a criar quem a detém sem que ninguém o decidisse, e o
# mesmo valeria para toda permissão de escala futura. Com a lista, essa mudança reprova a
# matriz congelada e volta à mesa. Cada membro é ato deliberado e revisado: há teste com a
# lista esperada explícita (mesmo precedente de `TENANT_WIDE_PERMISSIONS`, ADR 3.4.0008 §5).
#
# **Consequência da decisão, declarada:** quem cria a conta escolhe a senha (em `/users`)
# ou o e-mail (no convite), então o `hr` pode montar uma conta `manager` nas unidades de
# que é membro. O `hr` em si segue sem `manage_schedule`; o risco é o que a Alternativa B
# do ADR 4.5.0001 descrevia, e a decisão do sponsor de 2026-12-02 o assume (issue #269).
#
# **`deactivate_users` entrou pela issue #259 (ADR 0.0.0036) para a matriz não mudar.** O `hr` a
# detém e o `manager` não (decisão do dono do produto de 2026-12-28); sem a isenção, o `manager`
# deixaria de criar e editar `hr`. O que se gasta: um `manager` pode montar uma conta `hr`, que
# desativa `manager` e `employee` das unidades dele — contas que ele já pode rebaixar.
#
# **`manage_products` (Stage 9.1, ADR 9.1.0002)** entra pelo mesmo motivo: o `manager` a detém
# e o `hr` não, e sem a isenção o `hr` deixaria de criar `manager`. **Provisória:** a decisão
# de 2026-12-02 cobre só `manage_schedule`, e a pergunta está aberta ao sponsor. É tenant-wide
# e entra mesmo assim, por nome: a conta que o `hr` cria edita produtos do restaurante; não
# alcança conta, escala de outra unidade nem configuração.
#
# **`manage_stock` (Stage 9.2, ADR 9.2.0002 §3)** entra pelo mesmo motivo; é por unidade, como
# `manage_schedule`. Fora `manage_products`, permissão tenant-wide continua fora.
#
# **`manage_sales` (Stage 10.1, ADR 10.1.0003 §2)** entra pelo mesmo motivo, e é por unidade.
#
# **`manage_tables` (Stage 11.1, ADR 11.1.0002 §3)** entra pelo mesmo motivo, e é por unidade.
#
# **`manage_deliveries` (Stage 12.2, ADR 12.2.0001)** entra pelo mesmo motivo; é por unidade.
#
# **`view_hub` (Stage 8.2, ADR 8.2.0001)** entra pelo mesmo motivo, e é por unidade.
GRANTABLE_WITHOUT_HOLDING: frozenset[Permission] = frozenset(
    {
        Permission.MANAGE_SCHEDULE,
        Permission.DEACTIVATE_USERS,
        Permission.MANAGE_PRODUCTS,
        Permission.MANAGE_STOCK,
        Permission.MANAGE_SALES,
        Permission.MANAGE_TABLES,
        Permission.MANAGE_DELIVERIES,
        Permission.VIEW_HUB,
    }
)


def required_permissions_for_role(target_role: Role) -> frozenset[Permission]:
    """Permissões exigidas para **criar** um usuário do papel `target_role`.

    "Não se concede o que não se detém" (concept 2.4 §5 regra 4): quem cria precisa
    de `manage_users` **e** de tudo o que o papel criado passa a ter. Sem isso um
    `manager` (que tem `manage_users`) criaria um `owner` (que tem `manage_tenant`)
    e escalaria privilégio numa requisição. E como nenhum papel detém
    `manage_users` e `manage_platform` ao mesmo tempo, ninguém cria um
    `platform_admin` por este requisito (ADR 2.4.0003 §2b).

    **O conjunto é derivado do mapa de papéis da 2.1**, não de uma tabela nova.
    Duas fontes de verdade sobre o que cada papel pode divergiriam, e a divergência
    apareceria como escalada silenciosa. A única subtração é a isenção nomeada
    `GRANTABLE_WITHOUT_HOLDING` (issue #269): é ela que deixa o `hr` criar `manager`.
    """
    return frozenset({Permission.MANAGE_USERS}) | (
        target_role.permissions - GRANTABLE_WITHOUT_HOLDING
    )
