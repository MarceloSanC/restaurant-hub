"""Use case: autorizar uma ação — o guard de acesso do BC identity.

Compõe os dois eixos ortogonais que a Stage 2.1 modelou, **sem colapsá-los**:
RBAC ("o que o papel pode fazer") e visibilidade de unidade ("o que o usuário
enxerga"), mais a checagem de escopo de tenant que o domínio não expressa
sozinho. Cada checagem tem a sua própria exceção — é isso que torna a
ortogonalidade observável em teste: não dá para fundir duas delas sem quebrar a
suíte (ADR 2.2.0002).

**A ordem dos passos é contrato** (concept §5.6). Quem falha em mais de uma
checagem recebe o erro da mais alta, e há teste dedicado fixando isso — do
contrário uma reordenação silenciosa passaria batida.

**Duas checagens são exigências, não filtros.** Um teste que só roda quando o
chamador se lembra de passar o parâmetro não é regra imposta: omitir vira o
caminho de escalada. Por isso quem pertence a um tenant **precisa** declarar o
tenant alvo, e quem não faz bypass de unidade **precisa** declarar a unidade
alvo. Negar por ausência é o que mantém o guard fail-closed.

**A única dispensa é por permissão.** Uma permissão cujo alvo é o restaurante e
não a unidade — as de `TENANT_WIDE_PERMISSIONS` — não tem unidade a nomear, e
exigi-la tornaria o recurso inalcançável para papel unit-scoped. A dispensa
remove uma *exigência de nomear unidade*; não remove nenhuma checagem: os passos
3 e 5 seguem intactos (ADR 3.4.0008 §2 e §4).

Nada de `can_view_unit` é reimplementado aqui: a regra de bypass e o casamento
`user_id`+`unit_id` vivem no domínio, e duplicá-los criaria duas fontes de
verdade capazes de divergir.
"""

from collections.abc import Sequence

from restaurant_hub.features.identity.application.dtos.commands import (
    AuthorizeActionCommand,
    AuthorizeSystemActionCommand,
)
from restaurant_hub.features.identity.application.dtos.results import AuthorizedActor
from restaurant_hub.features.identity.application.errors import (
    InvalidAccessTokenError,
    PermissionDeniedError,
    TenantNotVisibleError,
    TenantScopeRequiredError,
    UnitNotFoundError,
    UnitNotVisibleError,
    UnitScopeRequiredError,
    UserNotFoundError,
)
from restaurant_hub.features.identity.application.ports.out.action_authorizer import (
    ActionAuthorizer,
)
from restaurant_hub.features.identity.application.ports.out.unit_repository import (
    UnitRepository,
)
from restaurant_hub.features.identity.application.ports.out.user_repository import (
    UserRepository,
)
from restaurant_hub.features.identity.application.use_cases._owner_access import (
    effective_actor,
)
from restaurant_hub.features.identity.domain.entities.user import User
from restaurant_hub.features.identity.domain.value_objects.identifiers import (
    RestaurantId,
    UnitId,
    UserId,
)
from restaurant_hub.features.identity.domain.value_objects.permission import (
    TENANT_WIDE_PERMISSIONS,
    Permission,
)
from restaurant_hub.features.identity.domain.value_objects.role import Role


class AuthorizeActionUseCase:
    """Decide se um ator pode executar uma ação sobre um escopo."""

    def __init__(self, users: UserRepository, units: UnitRepository) -> None:
        self._users = users
        self._units = units

    def execute(self, command: AuthorizeActionCommand) -> AuthorizedActor:
        """Autoriza a ação ou levanta o erro da primeira checagem que falhar.

        Raises:
            UserNotFoundError: ator inexistente.
            InvalidAccessTokenError: a conta do ator está desativada (ADR 0.0.0036), ou o
                comando diz agir como dono (sessão de acesso) e ela não é mais
                `platform_admin`.
            PermissionDeniedError: papel não concede a permissão (eixo RBAC).
            TenantScopeRequiredError: ator de tenant não declarou o tenant alvo.
            TenantNotVisibleError: tenant alvo não é o do ator, ou o par
                `tenant_id`/`unit_id` é incoerente.
            UnitScopeRequiredError: ator escopado por unidade não declarou a
                unidade, e a permissão exercida não é tenant-wide.
            UnitNotFoundError: unidade alvo inexistente.
            UnitNotVisibleError: ator não enxerga a unidade (eixo visibilidade).
        """
        # 1. Ator — na sessão de acesso, o admin como dono do restaurante escolhido
        # (ADR 0.0.0029). A conta gravada ainda precisa ser admin; daqui em diante
        # todas as checagens rodam sobre o principal efetivo, sem caminho próprio.
        stored = self._users.find_by_id(command.actor_id)
        if stored is None:
            raise UserNotFoundError(command.actor_id)
        user = effective_actor(stored, command.acting_tenant_id)

        # 2. Eixo RBAC
        if not user.has_permission(command.permission):
            raise PermissionDeniedError(user.role.value, command.permission.value)

        # 3. Escopo de tenant (pulado para platform_admin, que não tem tenant)
        self._assert_tenant_scope(user, command)

        # 4. Exigência de escopo de unidade, dispensada para permissão tenant-wide.
        # A dispensa é **por permissão, nunca por papel**: pôr `manager`/`hr` em
        # `_UNIT_SCOPE_BYPASS_ROLES` lhes daria alcance tenant-wide sobre TODAS as
        # permissões que detêm — inclusive `MANAGE_STAFF`, ou seja, todo registro
        # de funcionário do restaurante. Assim o raio de explosão de um engano fica
        # em uma capacidade, não em um ator (ADR 3.4.0008 §3).
        if (
            command.unit_id is None
            and not user.bypasses_unit_scope()
            and command.permission not in TENANT_WIDE_PERMISSIONS
        ):
            raise UnitScopeRequiredError(user.role.value)

        # 5. Eixo visibilidade
        if command.unit_id is not None:
            self._assert_unit_visibility(user, command, command.unit_id)

        return AuthorizedActor(
            user_id=user.id,
            role=user.role,
            actor_tenant_id=user.tenant_id,
            scope_tenant_id=command.tenant_id,
            scope_unit_id=command.unit_id,
        )

    def authorize_system(self, command: AuthorizeSystemActionCommand) -> None:
        """Autoriza a ação de um **ator de sistema**, ou levanta (ADR 0.0.0037).

        Os mesmos eixos e a mesma ordem de `execute`, sem conta a consultar: a permissão vem
        da finalidade, o alcance é o restaurante a que o ator está preso. Sem bypass nenhum —
        a unidade é exigida até de quem alcança todas as do restaurante, para que o comando
        diga em qual age.

        Raises:
            PermissionDeniedError: a finalidade não tem a permissão.
            TenantScopeRequiredError: o restaurante alvo não foi declarado.
            TenantNotVisibleError: o alvo é outro restaurante, ou unidade de outro.
            UnitScopeRequiredError: permissão por unidade, sem unidade.
            UnitNotVisibleError: a unidade não existe — a mesma faixa da alheia, como em
                `authorize_at_boundary`.
        """
        actor = f"system:{command.purpose.value}"
        if command.permission not in command.purpose.permissions:
            raise PermissionDeniedError(actor, command.permission.value)
        if command.tenant_id is None:
            raise TenantScopeRequiredError(actor)
        if command.tenant_id != command.actor_tenant_id:
            raise TenantNotVisibleError(command.actor_tenant_id, command.tenant_id)
        if command.unit_id is None:
            if command.permission not in TENANT_WIDE_PERMISSIONS:
                raise UnitScopeRequiredError(actor)
            return
        unit = self._units.find_by_id(command.unit_id)
        if unit is None:
            raise UnitNotVisibleError(actor, command.unit_id)
        if unit.tenant_id != command.tenant_id:
            raise TenantNotVisibleError(command.actor_tenant_id, unit.tenant_id)

    def _assert_tenant_scope(self, user: User, command: AuthorizeActionCommand) -> None:
        """Passo 3 — o ator só age dentro do próprio tenant.

        Existe porque o domínio só compara tenants **dentro** de `can_view_unit`,
        isto é, apenas quando há unidade alvo. Sem este passo, uma ação
        tenant-wide não teria nenhuma barreira de tenant.
        """
        if user.role is Role.PLATFORM_ADMIN:
            return
        if command.tenant_id is None:
            raise TenantScopeRequiredError(user.role.value)
        if command.tenant_id != user.tenant_id:
            raise TenantNotVisibleError(user.tenant_id, command.tenant_id)

    def _assert_unit_visibility(
        self,
        user: User,
        command: AuthorizeActionCommand,
        unit_id: UnitId,
    ) -> None:
        """Passo 5 — resolve a unidade e delega a visibilidade ao domínio.

        `unit_id` vem como parâmetro já estreitado pelo chamador: aceitar
        `UnitId | None` aqui exigiria um `return` inalcançável só para o
        type-checker, e código morto num guard de segurança é ruído que esconde.
        """
        unit = self._units.find_by_id(unit_id)
        if unit is None:
            raise UnitNotFoundError(unit_id)

        # Coerência do par alvo: vale inclusive para platform_admin, que pulou o
        # passo 3 — declarar o tenant B e mirar unidade do tenant C é incoerente.
        if command.tenant_id is not None and unit.tenant_id != command.tenant_id:
            raise TenantNotVisibleError(user.tenant_id, unit.tenant_id)

        # Sem filtrar o resultado: o domínio casa user_id E unit_id, então um
        # repositório permissivo não concede visibilidade indevida.
        if not user.can_view_unit(unit, self._users.list_memberships(user.id)):
            raise UnitNotVisibleError(user.id, unit.id)


def authorize_at_boundary(
    authorize_action: ActionAuthorizer,
    command: AuthorizeActionCommand,
) -> AuthorizedActor:
    """Autoriza o pedido de quem age **por um ator**, fechando os dois oráculos.

    É a mesma decisão de `AuthorizeActionUseCase.execute`, com as duas traduções
    que se devem a quem pergunta (concept 2.4 §6). Nasceram dentro do
    `IdentityGuard` do adapter HTTP e moram aqui desde a issue #47, porque
    passaram a ter mais de um consumidor — o guard HTTP, a fachada de acesso
    (`facade.IdentityAccessFacade`) que staff consome e, desde a Stage 2.7, os
    use cases de identity que agem por um ator, via `authorize_requirement`
    (ADR 2.7.0001 §Decision 3). Uma regra de vazamento tem uma cópia só (ADR
    0.0.0016 §Decision 2):

    - `UserNotFoundError` só pode se referir ao **ator** (é o único usuário do
      command), e um token cujo sujeito sumiu é credencial inválida, não recurso
      ausente → `InvalidAccessTokenError` (401).
    - `UnitNotFoundError` vira `UnitNotVisibleError` (403): para quem não
      enxerga a unidade, "não existe" e "existe e não é sua" precisam ser a
      mesma resposta — é o fechamento do oráculo de enumeração cross-tenant
      (ADR 2.4.0001 §5).

    Toda outra exceção sobe crua.
    """
    try:
        return authorize_action.execute(command)
    except UserNotFoundError as exc:
        # O ator do token sumiu. Credencial inválida, não recurso ausente.
        raise InvalidAccessTokenError() from exc
    except UnitNotFoundError as exc:
        # A mensagem construída aqui nunca chega ao cliente: a faixa 403 tem
        # corpo constante (error_handlers). Ela existe para o log, que o
        # handler grava junto com a causa encadeada (`from exc`). A unidade vem da
        # exceção, não de `command.unit_id`: o passo 5 só roda com unidade
        # declarada, e o `or "<sem unidade>"` que estreitava o `None` para o
        # type-checker só rotulava, em runtime, o id vazio (issue #155).
        raise UnitNotVisibleError(command.actor_id, exc.unit_id) from exc


# PLR0913: os três primeiros são o pedido; os três nomeados, o alvo e o acesso como
# dono (ADR 0.0.0029) — todos só por nome, nenhum trocável por posição.
def authorize_requirement(  # noqa: PLR0913
    authorizer: ActionAuthorizer,
    actor_id: UserId,
    permissions: frozenset[Permission],
    *,
    tenant_id: RestaurantId | None,
    unit_ids: Sequence[UnitId] = (),
    acting_tenant_id: RestaurantId | None = None,
) -> AuthorizedActor:
    """Autoriza **cada** permissão exigida contra **cada** unidade requisitada.

    É a expansão de um requisito declarado em pedidos a `AuthorizeActionUseCase`,
    numa cópia só para os dois chamadores (ADR 2.7.0001 §Decision 3): o guard da
    borda HTTP (`IdentityGuard.authorize_all`) e os use cases de identity que agem
    por um ator, cuja primeira instrução é uma chamada a esta função.

    - **Permissões em `sorted`, por fora; unidades na ordem dada, por dentro.** A
      ordem decide qual erro sai quando o ator falha em mais de uma checagem, e
      uma ordem de iteração de `frozenset` deixaria a precedência intermitente.
    - **Sem deduplicar as unidades.** A deduplicação é do use case, depois
      (`_unit_links.link_units`); aqui cada unidade pedida é autorizada como veio.
    - **Sem unidade, um pedido com `unit_id=None` por permissão** — e um ator
      escopado por unidade é negado por `UnitScopeRequiredError`: omitir a unidade
      não é caminho de escalada (ADR 2.2.0002).
    - **`acting_tenant_id` vai a todo pedido**: na sessão de acesso, o admin age
      como dono do restaurante do token (ADR 0.0.0029).
    - **Cada pedido passa por `authorize_at_boundary`**: ator inexistente vira
      `InvalidAccessTokenError`; unidade inexistente vira `UnitNotVisibleError`.

    Devolve o `AuthorizedActor` do primeiro pedido; todos validam o mesmo ator.
    """
    targets: tuple[UnitId | None, ...] = tuple(unit_ids) or (None,)
    results = [
        authorize_at_boundary(
            authorizer,
            AuthorizeActionCommand(
                actor_id=actor_id,
                permission=permission,
                tenant_id=tenant_id,
                unit_id=unit_id,
                acting_tenant_id=acting_tenant_id,
            ),
        )
        for permission in sorted(permissions)
        for unit_id in targets
    ]
    return results[0]
