"""Testes do guard de autenticação e da composição de autorização.

Dois grupos importam mais que o resto:

- **As quatro formas de 401** (CA10, CA21) — porque cada uma é uma porta, e uma
  delas aberta vale por todas fechadas.
- **A derivação do conjunto de permissões** (CA14, CA20) — porque é o que impede
  um `manager` de fabricar um `owner`, e a regra tem de sair do mapa de papéis da
  2.1, não de uma segunda tabela.
"""

import ast
import inspect
import pathlib
import textwrap
from datetime import UTC, datetime, timedelta

import pytest
from starlette.datastructures import Headers
from starlette.requests import Request

from restaurant_hub.features.identity.adapters.inbound.http import dependencies
from restaurant_hub.features.identity.application.dtos.identifiers import (
    PasswordHash,
    SessionId,
)
from restaurant_hub.features.identity.application.dtos.tokens import AccessTokenClaims
from restaurant_hub.features.identity.application.errors import (
    InvalidAccessTokenError,
    PermissionDeniedError,
    UnitNotVisibleError,
    UnitScopeRequiredError,
)
from restaurant_hub.features.identity.application.facade import AccessPrincipal
from restaurant_hub.features.identity.application.ports.out.action_authorizer import (
    GRANTABLE_WITHOUT_HOLDING,
    required_permissions_for_role,
)
from restaurant_hub.features.identity.application.use_cases.authorize_action import (
    AuthorizeActionUseCase,
)
from restaurant_hub.features.identity.domain.entities.unit import Unit
from restaurant_hub.features.identity.domain.entities.user import User
from restaurant_hub.features.identity.domain.value_objects.email import Email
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
from tests.fakes.features.identity.fake_token_issuer import FakeTokenIssuer
from tests.fakes.features.identity.in_memory_unit_repository import InMemoryUnitRepository
from tests.fakes.features.identity.in_memory_user_repository import InMemoryUserRepository
from tests.fakes.shared.fake_clock import FakeClock

pytestmark = pytest.mark.unit

_NOW = datetime(2026, 7, 19, 12, 0, tzinfo=UTC)
_TENANT = RestaurantId("rest-1")
_OUTRO_TENANT = RestaurantId("rest-2")


def _request(headers: dict[str, str] | None = None) -> Request:
    """Request ASGI mínimo — só o que o guard lê."""
    scope = {
        "type": "http",
        "method": "POST",
        "path": "/api/v1/users",
        "headers": Headers(headers or {}).raw,
    }
    return Request(scope)


class _Fixture:
    def __init__(self) -> None:
        self.users = InMemoryUserRepository()
        self.units = InMemoryUnitRepository()
        self.clock = FakeClock(_NOW)
        self.issuer = FakeTokenIssuer(clock=self.clock)
        self.guard = dependencies.IdentityGuard(
            token_issuer=self.issuer,
            authorize_action=AuthorizeActionUseCase(users=self.users, units=self.units),
        )

    def com_usuario(
        self,
        *,
        user_id: str = "user-1",
        role: Role = Role.OWNER,
        tenant_id: RestaurantId | None = _TENANT,
        unidades_vinculadas: tuple[UnitId, ...] = (),
    ) -> User:
        user = User(
            id=UserId(user_id),
            email=Email(f"{user_id}@restaurante.com"),
            role=role,
            tenant_id=tenant_id,
        )
        memberships = tuple(
            user.link_to_unit(self.units.units[unit_id]) for unit_id in unidades_vinculadas
        )
        self.users.add(user, PasswordHash("hashed::x"), memberships)
        return user

    def com_unidade(self, unit_id: str, tenant_id: RestaurantId = _TENANT) -> UnitId:
        unit = Unit(id=UnitId(unit_id), restaurant_id=tenant_id, name="Unidade")
        self.units.add(unit)
        return unit.id

    def token_de(self, user: User, *, expira_em: timedelta = timedelta(minutes=15)) -> str:
        return self.issuer.issue_access_token(
            AccessTokenClaims(
                subject=user.id,
                role=user.role,
                tenant_id=user.tenant_id,
                session_id=SessionId("sess-1"),
                expires_at=_NOW + expira_em,
            )
        )

    def autenticar(self, token: str) -> object:
        return self.guard.authenticate(_request({"Authorization": f"Bearer {token}"}))

    def ator(self, user: User, *, expira_em: timedelta = timedelta(minutes=15)) -> object:
        return self.autenticar(self.token_de(user, expira_em=expira_em))


# ---------------------------------------------------------------------------
# CA10 — as formas de 401
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("headers", "cenario"),
    [
        ({}, "header-ausente"),
        ({"Authorization": ""}, "header-vazio"),
        ({"Authorization": "Bearer"}, "sem-token"),
        ({"Authorization": "Bearer   "}, "token-em-branco"),
        ({"Authorization": "Basic dXNlcjpwYXNz"}, "esquema-basic"),
        ({"Authorization": "Token abc"}, "esquema-desconhecido"),
        ({"Authorization": "abc"}, "sem-esquema"),
    ],
)
def test_header_invalido_e_sempre_a_mesma_falha(headers: dict[str, str], cenario: str) -> None:
    """CA10 — sete formas de errar o header, uma só resposta.

    Distinguir "faltou o header" de "esquema errado" de "token vazio" diria ao
    cliente exatamente o que corrigir para avançar um passo — que é útil para
    quem está sondando e irrelevante para quem tem credencial.
    """
    with pytest.raises(InvalidAccessTokenError):
        dependencies.extract_bearer_token(_request(headers))


def test_esquema_bearer_e_case_insensitive() -> None:
    """RFC 7235: o esquema é case-insensitive. Recusar `bearer` quebraria clientes."""
    assert dependencies.extract_bearer_token(_request({"Authorization": "bearer abc"})) == "abc"
    assert dependencies.extract_bearer_token(_request({"Authorization": "BEARER abc"})) == "abc"


@pytest.mark.parametrize("separador", [" ", "   ", "\t", " \t "])
@pytest.mark.parametrize(
    "credencial",
    [
        "abc",
        "eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiJ1In0.c2ln",
        "com espaco",
        "varios  espacos\te tab",
        "Bearer repetido",
    ],
)
def test_credencial_e_todo_o_resto_depois_do_esquema(separador: str, credencial: str) -> None:
    """O esquema é a **primeira** palavra; a credencial é o resto, sem reinterpretação.

    O extrator só reconhece o esquema. Se a credencial vale é decisão do
    `TokenIssuer`, num lugar só: cortar a credencial no espaço (ou ler o esquema
    a partir do fim) recusaria aqui o que deveria ser recusado lá, e um token com
    espaço interno passaria a depender de qual dos dois o examinou primeiro
    (issue #155, mutantes `rsplit` e `maxsplit=2`).
    """
    header = f"Bearer{separador}{credencial}"

    assert dependencies.extract_bearer_token(_request({"Authorization": header})) == credencial


@pytest.mark.parametrize(
    "header",
    ["abc Bearer", "Token Bearer abc", "Basic Bearer abc", "x Bearer"],
)
def test_bearer_fora_da_primeira_posicao_nao_e_esquema(header: str) -> None:
    """`Bearer` só conta como esquema na primeira palavra do header."""
    with pytest.raises(InvalidAccessTokenError):
        dependencies.extract_bearer_token(_request({"Authorization": header}))


def test_token_nao_emitido_e_recusado() -> None:
    fixture = _Fixture()

    with pytest.raises(InvalidAccessTokenError):
        fixture.guard.authenticate(_request({"Authorization": "Bearer forjado"}))


def test_token_expirado_e_recusado() -> None:
    """A expiração é verificada em `authenticate`, que é onde o token é decodificado.

    O guard não a reimplementa — delega ao `TokenIssuer`. O que este teste
    garante é que ele não a **engole**: um `authenticate` que ignorasse a exceção
    do issuer faria o TTL de 15 minutos, que é a janela de revogação inteira do
    produto, virar decoração.
    """
    fixture = _Fixture()
    token = fixture.token_de(fixture.com_usuario(), expira_em=timedelta(minutes=15))
    assert fixture.autenticar(token) is not None

    fixture.clock.advance(timedelta(minutes=15))

    with pytest.raises(InvalidAccessTokenError):
        fixture.autenticar(token)


def test_ator_removido_do_banco_vira_401_e_nao_404() -> None:
    """CA21 — inversão deliberada do mapa global (concept §6).

    `UserNotFoundError` vale 404 quando o usuário é **alvo**. Vindo do guard, ele
    só pode ser o **ator** — e um token cujo sujeito sumiu é credencial inválida.
    Um 404 aqui responderia "restaurante não encontrado" a um problema de sessão.
    """
    fixture = _Fixture()
    user = fixture.com_usuario()
    ator = fixture.ator(user)
    fixture.users.users.clear()

    with pytest.raises(InvalidAccessTokenError):
        fixture.guard.authorize(ator, Permission.MANAGE_USERS, tenant_id=_TENANT)


# ---------------------------------------------------------------------------
# Issue #26 — o ator autenticado fica anotado para o log do handler
# ---------------------------------------------------------------------------


def test_authenticate_anota_o_sujeito_do_token_na_requisicao() -> None:
    """O handler de erros lê o ator daqui para registrar a causa do 401/403."""
    fixture = _Fixture()
    user = fixture.com_usuario(user_id="user-anotado")
    request = _request({"Authorization": f"Bearer {fixture.token_de(user)}"})

    fixture.guard.authenticate(request)

    assert dependencies.authenticated_actor_id(request) == "user-anotado"


def test_requisicao_sem_autenticacao_nao_tem_ator() -> None:
    assert dependencies.authenticated_actor_id(_request()) is None


def test_token_recusado_nao_deixa_ator_anotado() -> None:
    """A anotação vem **depois** da verificação: token recusado não vira ator.

    Anotar antes atribuiria no log a tentativa a quem o token forjado alega ser.
    """
    fixture = _Fixture()
    user = fixture.com_usuario()
    token = fixture.token_de(user)
    fixture.clock.advance(timedelta(minutes=15))
    request = _request({"Authorization": f"Bearer {token}"})

    with pytest.raises(InvalidAccessTokenError):
        fixture.guard.authenticate(request)

    assert dependencies.authenticated_actor_id(request) is None


def test_anotacao_que_nao_e_texto_e_ignorada() -> None:
    """Só um `str` vale como ator — qualquer outra coisa no estado vira `None`."""
    request = _request()
    request.state.identity_actor_id = 42

    assert dependencies.authenticated_actor_id(request) is None


# ---------------------------------------------------------------------------
# CA22 — o oráculo de enumeração cross-tenant
# ---------------------------------------------------------------------------


def test_unidade_inexistente_vira_unit_not_visible() -> None:
    """CA22 — 404 viraria oráculo de existência atravessando tenant.

    `UnitRepository.find_by_id` não filtra por tenant (por desenho: quem casa
    tenant e vínculo é o domínio). Sem esta tradução, um `manager` itera ids e lê
    404 = "não existe em lugar nenhum" contra 403 = "existe, em algum tenant".
    """
    fixture = _Fixture()
    unidade = fixture.com_unidade("unit-1")
    user = fixture.com_usuario(role=Role.MANAGER, unidades_vinculadas=(unidade,))
    ator = fixture.ator(user)

    with pytest.raises(UnitNotVisibleError):
        fixture.guard.authorize(
            ator,
            Permission.MANAGE_USERS,
            tenant_id=_TENANT,
            unit_id=UnitId("unidade-que-nao-existe"),
        )


def test_unidade_de_outro_tenant_tambem_e_recusada() -> None:
    """A outra metade do par: existe, mas não é sua.

    O status é o mesmo (403) e o corpo é constante (error_handlers), então as duas
    respostas são indistinguíveis — que é a propriedade que fecha o oráculo.
    """
    fixture = _Fixture()
    unidade_propria = fixture.com_unidade("unit-1")
    unidade_alheia = fixture.com_unidade("unit-de-outro", tenant_id=_OUTRO_TENANT)
    user = fixture.com_usuario(role=Role.MANAGER, unidades_vinculadas=(unidade_propria,))
    ator = fixture.ator(user)

    with pytest.raises(Exception) as excinfo:
        fixture.guard.authorize(
            ator, Permission.MANAGE_USERS, tenant_id=_TENANT, unit_id=unidade_alheia
        )

    # Faixa 403 nos dois casos — o corpo constante faz o resto (CA26).
    assert type(excinfo.value).__name__ in {"TenantNotVisibleError", "UnitNotVisibleError"}


# ---------------------------------------------------------------------------
# CA14 / CA20 — "não se concede o que não se detém"
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("papel_alvo", "esperado"),
    [
        (
            Role.EMPLOYEE,
            {
                Permission.MANAGE_USERS,
                Permission.VIEW_OWN_SCHEDULE,
                Permission.VIEW_SCHEDULE_SETTINGS,
                Permission.OPERATE_MENU,
                Permission.OPERATE_ORDERING,
                Permission.VIEW_MODULE_SETTINGS,
            },
        ),
        (
            Role.MANAGER,
            {
                Permission.MANAGE_USERS,
                Permission.MANAGE_STAFF,
                Permission.MANAGE_JOB_FUNCTIONS,
                Permission.VIEW_SCHEDULE,
                Permission.VIEW_OWN_SCHEDULE,
                Permission.VIEW_SCHEDULE_SETTINGS,
                Permission.OPERATE_MENU,
                Permission.OPERATE_ORDERING,
                Permission.VIEW_MODULE_SETTINGS,
                Permission.VIEW_USERS,
                Permission.MANAGE_ATTENDANCE,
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
                Permission.OPERATE_MENU,
                Permission.OPERATE_ORDERING,
                Permission.VIEW_MODULE_SETTINGS,
                Permission.VIEW_USERS,
                Permission.MANAGE_ATTENDANCE,
            },
        ),
        (
            Role.OWNER,
            {
                Permission.MANAGE_USERS,
                Permission.MANAGE_TENANT,
                Permission.MANAGE_STAFF,
                Permission.MANAGE_JOB_FUNCTIONS,
                Permission.VIEW_SCHEDULE,
                Permission.VIEW_OWN_SCHEDULE,
                Permission.MANAGE_SCHEDULE_SETTINGS,
                Permission.VIEW_SCHEDULE_SETTINGS,
                Permission.OPERATE_MENU,
                Permission.OPERATE_ORDERING,
                Permission.VIEW_MODULE_SETTINGS,
                Permission.VIEW_USERS,
                Permission.MANAGE_ATTENDANCE,
                Permission.MANAGE_POS_CONNECTION,
            },
        ),
        (Role.PLATFORM_ADMIN, {Permission.MANAGE_USERS, Permission.MANAGE_PLATFORM}),
    ],
)
def test_conjunto_de_permissoes_exigidas_por_papel_alvo(
    papel_alvo: Role, esperado: set[Permission]
) -> None:
    """A regra sai do mapa da 2.1, papel a papel — os cinco, sem exceção.

    **Terceira fixture de fechamento de vocabulário** (as duas primeiras estão em
    `test_role_permission.py`): o conjunto é **derivado** do mapa de papéis, então
    ele cresce sozinho toda vez que uma Stage estende o vocabulário — aqui, com as
    duas permissões de equipe da 3.4. Ele crescer é a derivação funcionando: "não
    se concede o que não se detém" passa a cobrir as capacidades novas sem que
    ninguém precise lembrar de uma segunda tabela.

    A não-regressão de **decisão de acesso** é provada logo abaixo, em
    `test_matriz_de_quem_cria_quem_nao_regride`.

    Desde a issue #269, `manage_schedule` fica fora do conjunto de `manager` e `owner`: é a
    isenção nomeada `GRANTABLE_WITHOUT_HOLDING`. Desde a #259, `deactivate_users` também, no de
    `hr` e `owner`: sem ela o `manager` deixaria de criar `hr` (matriz abaixo). Desde a Stage
    9.1, `manage_products`, no de `manager` e `owner`.
    """
    assert required_permissions_for_role(papel_alvo) == esperado


def test_a_isencao_da_regra_e_a_lista_explicita_decidida() -> None:
    """Só o que `GRANTABLE_WITHOUT_HOLDING` nomeia se concede sem deter (#269, #259, 9.1 e 9.2).

    Lista esperada **explícita**, de propósito (precedente: `TENANT_WIDE_PERMISSIONS`, ADR
    3.4.0008 §5): pôr um membro novo na isenção é decisão revisada, não diff de uma palavra.
    Em especial, `manage_schedule_settings` (tenant-wide, só do `owner`) fica fora — alargá-la
    exige decisão nova do sponsor (ADR 4.5.0001 §Decision 5).
    """
    esperada = frozenset(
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
    assert esperada == GRANTABLE_WITHOUT_HOLDING


def test_a_isencao_nao_se_estende_ao_que_a_regra_protege() -> None:
    """A isenção não toca o que fecha escalada de identity nem permissão tenant-wide.

    A única tenant-wide isenta é `manage_products`, por nome e provisória (ADR 9.1.0002): sem
    ela, o `hr` perderia de novo a criação de `manager` que a issue #269 devolveu.

    Redundante com a lista explícita hoje; existe para que quem amplie a lista leia, no
    teste que reprova, **por que** estes membros não podem entrar.
    """
    protegidas = {
        Permission.MANAGE_PLATFORM,
        Permission.MANAGE_TENANT,
        Permission.MANAGE_USERS,
        Permission.MANAGE_STAFF,
    }
    tenant_wide = TENANT_WIDE_PERMISSIONS - {Permission.MANAGE_PRODUCTS}
    assert not GRANTABLE_WITHOUT_HOLDING & (protegidas | tenant_wide)


# O requisito da rota R17 de staff (concept 3.5 §5.3): `manage_staff` e `manage_users`.
_REQUISITO_DE_R17 = frozenset({Permission.MANAGE_STAFF, Permission.MANAGE_USERS})


def _papeis_que_r17_deixaria_escalar(
    mapa: dict[Role, frozenset[Permission]], exigido_para_employee: frozenset[Permission]
) -> list[Role]:
    """Papéis que passam no requisito de R17 sem deter o que um `employee` detém.

    Isolada para que o caso plantado a exercite sem gravar em `src/` um mapa que
    escala privilégio.
    """
    return [
        papel
        for papel, permissoes in mapa.items()
        if permissoes >= _REQUISITO_DE_R17 and not exigido_para_employee <= permissoes
    ]


def test_r17_nao_provisiona_o_que_o_criador_nao_detem() -> None:
    """Pino de R17 (Stage 3.5, concept §5.3), reescrito como propriedade na Stage 4.5.

    A rota de staff exige `manage_staff` e `manage_users` e provisiona pela fachada,
    que não aplica `required_permissions_for_role` (ADR 2.7.0001 §Decision 5). Até a
    4.5 o pino era de igualdade ("criar `employee` exige só `manage_users`"); desde
    que o `employee` detém `view_own_schedule` (ADR 4.5.0001), a garantia é esta:
    **todo** papel que passa no requisito de R17 detém o que o `employee` detém —
    senão R17 seria uma porta que concede o que o criador não tem.

    **Regra nova (issue #269):** "o que o `employee` detém" é medido pelo mesmo requisito
    das rotas de identity, `required_permissions_for_role(EMPLOYEE)` — com a isenção
    `GRANTABLE_WITHOUT_HOLDING` inclusa. R17 não pode ser mais frouxa que `/users`, e
    também não mais estrita: as duas entradas de "criar conta" decidem igual.
    """
    mapa = {papel: papel.permissions for papel in Role}
    assert (
        _papeis_que_r17_deixaria_escalar(mapa, required_permissions_for_role(Role.EMPLOYEE)) == []
    )


def test_o_detector_do_pino_de_r17_reprova_um_mapa_plantado() -> None:
    """O detector acha o papel com o requisito de R17 que não detém a permissão do `employee`."""
    plantado = {
        Role.MANAGER: frozenset({Permission.MANAGE_STAFF, Permission.MANAGE_USERS}),
        Role.EMPLOYEE: frozenset({Permission.VIEW_OWN_SCHEDULE}),
    }
    exigido = frozenset({Permission.MANAGE_USERS, Permission.VIEW_OWN_SCHEDULE})
    assert _papeis_que_r17_deixaria_escalar(plantado, exigido) == [Role.MANAGER]


# Matriz congelada de **decisão de acesso** — quem pode criar quem, medida antes
# da Stage 3.4. Ao contrário do conjunto exigido acima (que é derivado e cresce),
# esta matriz **não pode mudar**: ela é o comportamento observável da regra.
# Crescer o vocabulário só pode tornar a exigência mais estrita, e mais estrita
# sobre permissões que o próprio criador ganhou no mesmo ato é neutro.
#
# **Baseline restaurada — 2026-12-02, issue #269 (ADR 4.5.0001 §Decision 6, revisão).** A Stage
# 4.5 (2026-11-23, D-CREATE) tirou do `hr` a criação de `manager`: o `manager` passou a deter
# `manage_schedule`, que o `hr` não detém. O sponsor reverteu: o `hr` volta a criar e convidar
# `manager`, sem ganhar `manage_schedule` — `manage_schedule` é a única permissão que se concede
# sem deter (`GRANTABLE_WITHOUT_HOLDING`). Esta matriz é, de novo, a baseline da 3.4, célula a
# célula: nenhum papel cria acima do que criava antes da 4.5.
_BASELINE_QUEM_CRIA_QUEM: dict[Role, frozenset[Role]] = {
    Role.PLATFORM_ADMIN: frozenset(),
    Role.OWNER: frozenset({Role.EMPLOYEE, Role.MANAGER, Role.HR, Role.OWNER}),
    Role.MANAGER: frozenset({Role.EMPLOYEE, Role.MANAGER, Role.HR}),
    Role.HR: frozenset({Role.EMPLOYEE, Role.HR, Role.MANAGER}),
    Role.EMPLOYEE: frozenset(),
}


@pytest.mark.parametrize("criador", list(_BASELINE_QUEM_CRIA_QUEM))
def test_matriz_de_quem_cria_quem_nao_regride(criador: Role) -> None:
    """Nenhuma decisão de acesso muda quando o vocabulário cresce (CA20).

    A asserção é de **igualdade**, e de propósito: esta matriz é o resultado
    observável da regra, não um vocabulário. Se uma permissão nova fizer um papel
    ganhar ou perder a capacidade de criar outro, este teste falha — que é a
    regressão que a fixture derivada acima, sozinha, não detectaria.
    """
    alcance = frozenset(
        alvo for alvo in Role if required_permissions_for_role(alvo) <= criador.permissions
    )

    assert alcance == _BASELINE_QUEM_CRIA_QUEM[criador]


def test_nenhum_papel_pode_criar_platform_admin() -> None:
    """CA20 — a garantia fail-closed, verificada em vez de argumentada.

    Criar um `platform_admin` exigiria `manage_users` mais `manage_platform`, e o
    mapa da 2.1 não dá os dois a ninguém: `platform_admin` tem só
    `manage_platform` ("acesso de plataforma não é acesso de restaurante").
    """
    exigido = required_permissions_for_role(Role.PLATFORM_ADMIN)

    for papel in Role:
        assert not exigido.issubset(papel.permissions), (
            f"{papel.value} conseguiria criar um platform_admin"
        )


def test_manager_nao_cria_owner() -> None:
    """CA14 — a escalada concreta que a regra fecha, pelo caminho real do guard."""
    fixture = _Fixture()
    unidade = fixture.com_unidade("unit-1")
    manager = fixture.com_usuario(role=Role.MANAGER, unidades_vinculadas=(unidade,))
    ator = fixture.ator(manager)

    with pytest.raises(PermissionDeniedError):
        fixture.guard.authorize_all(
            ator,
            required_permissions_for_role(Role.OWNER),
            tenant_id=_TENANT,
            unit_ids=(unidade,),
        )


def test_owner_cria_manager() -> None:
    """O contra-exemplo: sem ele, um guard que negasse tudo passaria no teste acima."""
    fixture = _Fixture()
    owner = fixture.com_usuario(role=Role.OWNER)

    autorizado = fixture.guard.authorize_all(
        fixture.ator(owner),
        required_permissions_for_role(Role.MANAGER),
        tenant_id=_TENANT,
    )

    assert autorizado.actor_tenant_id == _TENANT


def test_hr_cria_manager_na_propria_unidade_sem_deter_manage_schedule() -> None:
    """Issue #269 — o `hr` cria `manager` pelo caminho real do guard, sem a permissão de escala.

    As duas metades importam: o requisito de criar `manager` passa para o `hr`, e o `hr`
    continua sem `manage_schedule` — o guard o nega se a escrita de escala for pedida.
    """
    fixture = _Fixture()
    unidade = fixture.com_unidade("unit-1")
    hr = fixture.com_usuario(role=Role.HR, unidades_vinculadas=(unidade,))
    ator = fixture.ator(hr)

    autorizado = fixture.guard.authorize_all(
        ator, required_permissions_for_role(Role.MANAGER), tenant_id=_TENANT, unit_ids=(unidade,)
    )
    assert autorizado.actor_tenant_id == _TENANT

    with pytest.raises(PermissionDeniedError):
        fixture.guard.authorize_all(
            ator,
            frozenset({Permission.MANAGE_SCHEDULE}),
            tenant_id=_TENANT,
            unit_ids=(unidade,),
        )


# ---------------------------------------------------------------------------
# Escopo de unidade — exigência, não filtro
# ---------------------------------------------------------------------------


def test_ator_escopado_sem_unidade_e_negado() -> None:
    """Omitir a unidade não promove ninguém (ADR 2.2.0002)."""
    fixture = _Fixture()
    unidade = fixture.com_unidade("unit-1")
    manager = fixture.com_usuario(role=Role.MANAGER, unidades_vinculadas=(unidade,))

    with pytest.raises(UnitScopeRequiredError):
        fixture.guard.authorize_all(
            fixture.ator(manager),
            frozenset({Permission.MANAGE_USERS}),
            tenant_id=_TENANT,
        )


def test_autoriza_uma_vez_por_unidade_requisitada() -> None:
    """Uma unidade visível não autoriza as outras — cada uma é checada.

    É o que impede um `manager` de criar um usuário vinculado à unidade que ele
    enxerga **e** a outra que ele não enxerga, na mesma requisição.
    """
    fixture = _Fixture()
    visivel = fixture.com_unidade("unit-visivel")
    invisivel = fixture.com_unidade("unit-invisivel")
    manager = fixture.com_usuario(role=Role.MANAGER, unidades_vinculadas=(visivel,))
    ator = fixture.ator(manager)

    with pytest.raises(UnitNotVisibleError):
        fixture.guard.authorize_all(
            ator,
            frozenset({Permission.MANAGE_USERS}),
            tenant_id=_TENANT,
            unit_ids=(visivel, invisivel),
        )


def test_guard_nao_tem_tabela_de_papeis_propria() -> None:
    """O adapter declara requisito; a política vive no domínio (ADR 2.4.0003).

    Uma segunda fonte de verdade sobre o que cada papel pode divergiria da
    primeira, e a divergência apareceria como escalada silenciosa. Este teste
    prova que a derivação é do mapa da 2.1 — mexer lá muda o resultado aqui.
    """
    esperado = frozenset({Permission.MANAGE_USERS}) | (
        Role.OWNER.permissions - GRANTABLE_WITHOUT_HOLDING
    )

    assert required_permissions_for_role(Role.OWNER) == esperado


def test_a_regra_de_composicao_mora_no_port_e_a_borda_nao_a_redefine() -> None:
    """CA09 (Stage 2.7) — uma casa para "não se concede o que não se detém".

    `required_permissions_for_role` desceu para o port `action_authorizer`, de onde
    os use cases a leem. Uma cópia de volta na borda divergiria em silêncio — e a
    borda e o use case passariam a exigir coisas diferentes para o mesmo pedido.
    Prova por AST: nenhum `def` com esse nome em `dependencies.py`.
    """
    arvore = ast.parse(pathlib.Path(inspect.getfile(dependencies)).read_text("utf-8"))
    definidas = {n.name for n in ast.walk(arvore) if isinstance(n, ast.FunctionDef)}

    assert "required_permissions_for_role" not in definidas


def test_authorize_all_delega_a_expansao_a_application() -> None:
    """CA09 (Stage 2.7) — a expansão permissão por unidade tem uma cópia só.

    `IdentityGuard.authorize_all` não itera: o corpo é uma chamada a
    `authorize_requirement`, a mesma que os use cases fazem como primeira
    instrução (ADR 2.7.0001 §Decision 3). Um laço próprio aqui reabriria a
    possibilidade de a borda e a application expandirem o requisito de jeitos
    diferentes.
    """
    fonte = inspect.getsource(dependencies.IdentityGuard.authorize_all)
    funcao = ast.parse(textwrap.dedent(fonte)).body[0]
    assert isinstance(funcao, ast.FunctionDef)
    lacos = [n for n in ast.walk(funcao) if isinstance(n, (ast.For, ast.comprehension))]
    chamadas = {
        n.func.id
        for n in ast.walk(funcao)
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Name)
    }

    assert lacos == []
    assert "authorize_requirement" in chamadas


# ---------------------------------------------------------------------------
# `authenticate_principal` — a autenticação publicada para staff (issue #47)
# ---------------------------------------------------------------------------


def test_authenticate_principal_devolve_sujeito_e_tenant_do_token_em_texto() -> None:
    """O mesmo caminho de `authenticate`, convertido para o tipo da fachada."""
    fixture = _Fixture()
    user = fixture.com_usuario(user_id="gerente-1", role=Role.MANAGER)
    request = _request({"Authorization": f"Bearer {fixture.token_de(user)}"})

    principal = fixture.guard.authenticate_principal(request)

    assert principal == AccessPrincipal(user_id="gerente-1", tenant_id=_TENANT)
    # A anotação do ator para o log (#26) acontece aqui também — é o motivo de
    # a autenticação de staff passar por este guard, e não por uma cópia.
    assert dependencies.authenticated_actor_id(request) == "gerente-1"


def test_authenticate_principal_de_platform_admin_vem_sem_tenant() -> None:
    fixture = _Fixture()
    user = fixture.com_usuario(user_id="admin", role=Role.PLATFORM_ADMIN, tenant_id=None)
    request = _request({"Authorization": f"Bearer {fixture.token_de(user)}"})

    assert fixture.guard.authenticate_principal(request).tenant_id is None


def test_authenticate_principal_sem_credencial_e_o_mesmo_401() -> None:
    """L-AG1 começa aqui: a exceção é a de `authenticate`, sem tradução."""
    fixture = _Fixture()
    request = _request()

    with pytest.raises(InvalidAccessTokenError):
        fixture.guard.authenticate_principal(request)

    assert dependencies.authenticated_actor_id(request) is None


def test_authenticate_principal_recusa_o_que_nao_e_requisicao_http() -> None:
    """`object` no tipo, por causa do port de staff — e fechado no runtime."""
    with pytest.raises(InvalidAccessTokenError):
        _Fixture().guard.authenticate_principal(object())
