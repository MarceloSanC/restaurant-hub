"""Rotas HTTP do BC identity.

**Adapter fino.** Cada rota faz quatro coisas e nada mais: converte texto em value
object, declara o requisito de acesso, chama o use case, e mapeia o result para o
schema de resposta. Não há regra de negócio aqui, e não há decisão de acesso —
essa é do `AuthorizeActionUseCase`, alcançado pelo guard.

**Sobre os provedores `_get_*`.** As dependências são resolvidas por
`app.dependency_overrides`, preenchido pelo composition root: as funções abaixo
são apenas as **chaves** desse dicionário e, se alguma for chamada de verdade,
significa que o wiring não aconteceu — daí levantarem em vez de devolverem algo.
Falhar alto é melhor que servir um `None` que só quebra três camadas adiante.

**Conversão texto → value object acontece aqui**, e não no schema Pydantic: assim
um e-mail ou papel inválido levanta erro de **domínio**, que o mapa de
`error_handlers` classifica (422), em vez de virar um `RequestValidationError` do
FastAPI, que seguiria outro caminho e outro formato de corpo.
"""

from typing import Annotated, Never

from fastapi import APIRouter, Depends, Path, Request, Response, status

from restaurant_hub.features.identity.application.dtos.commands import (
    AuthenticateUserCommand,
    ChangeAccountStatusCommand,
    ChangeMyNameCommand,
    ChangeUnitTimezoneCommand,
    CorrectOwnerEmailCommand,
    CreateUnitCommand,
    CreateUserCommand,
    GetModuleSettingsCommand,
    GetMyAccountCommand,
    InviteOwnerCommand,
    InviteUserCommand,
    ListPlatformRestaurantsCommand,
    ListUsersCommand,
    ProvisionRestaurantCommand,
    RefreshSessionCommand,
    ReissueSetupLinkCommand,
    RequestPasswordResetCommand,
    RevokeSessionCommand,
    SetPasswordWithTokenCommand,
    StartImpersonationCommand,
    UpdateModuleSettingsCommand,
    UpdateUserAccessCommand,
)
from restaurant_hub.features.identity.application.dtos.results import (
    AuthenticationResult,
    ModuleSettingsResult,
    MyAccountResult,
    PlatformRestaurantResult,
    ProvisionedRestaurantResult,
    UnitResult,
    UserResult,
    UserSummaryResult,
)
from restaurant_hub.features.identity.application.ports.out.action_authorizer import (
    required_permissions_for_role,
)
from restaurant_hub.features.identity.application.use_cases.authenticate_user import (
    AuthenticateUserUseCase,
)
from restaurant_hub.features.identity.application.use_cases.change_account_status import (
    ChangeAccountStatusUseCase,
)
from restaurant_hub.features.identity.application.use_cases.change_my_name import (
    ChangeMyNameUseCase,
)
from restaurant_hub.features.identity.application.use_cases.change_unit_timezone import (
    ChangeUnitTimezoneUseCase,
)
from restaurant_hub.features.identity.application.use_cases.correct_owner_email import (
    CorrectOwnerEmailUseCase,
)
from restaurant_hub.features.identity.application.use_cases.create_unit import (
    CreateUnitUseCase,
)
from restaurant_hub.features.identity.application.use_cases.create_user import (
    CreateUserUseCase,
)
from restaurant_hub.features.identity.application.use_cases.get_module_settings import (
    GetModuleSettingsUseCase,
)
from restaurant_hub.features.identity.application.use_cases.get_my_account import (
    GetMyAccountUseCase,
)
from restaurant_hub.features.identity.application.use_cases.invite_owner import (
    InviteOwnerUseCase,
)
from restaurant_hub.features.identity.application.use_cases.invite_user import (
    InviteUserUseCase,
)
from restaurant_hub.features.identity.application.use_cases.list_platform_restaurants import (
    ListPlatformRestaurantsUseCase,
)
from restaurant_hub.features.identity.application.use_cases.list_users import (
    ListUsersUseCase,
)
from restaurant_hub.features.identity.application.use_cases.provision_restaurant import (
    ProvisionRestaurantUseCase,
)
from restaurant_hub.features.identity.application.use_cases.refresh_session import (
    RefreshSessionUseCase,
)
from restaurant_hub.features.identity.application.use_cases.reissue_setup_link import (
    ReissueSetupLinkUseCase,
)
from restaurant_hub.features.identity.application.use_cases.request_password_reset import (
    RequestPasswordResetUseCase,
)
from restaurant_hub.features.identity.application.use_cases.revoke_session import (
    RevokeSessionUseCase,
)
from restaurant_hub.features.identity.application.use_cases.set_password_with_token import (
    SetPasswordWithTokenUseCase,
)
from restaurant_hub.features.identity.application.use_cases.start_impersonation import (
    StartImpersonationUseCase,
)
from restaurant_hub.features.identity.application.use_cases.update_module_settings import (
    UpdateModuleSettingsUseCase,
)
from restaurant_hub.features.identity.application.use_cases.update_user_access import (
    UpdateUserAccessUseCase,
)
from restaurant_hub.features.identity.domain.value_objects.email import Email
from restaurant_hub.features.identity.domain.value_objects.identifiers import (
    RestaurantId,
    UnitId,
    UserId,
)
from restaurant_hub.features.identity.domain.value_objects.module_settings import ModuleSettings
from restaurant_hub.features.identity.domain.value_objects.new_password import NewPassword
from restaurant_hub.features.identity.domain.value_objects.permission import Permission
from restaurant_hub.features.identity.domain.value_objects.person_name import PersonName
from restaurant_hub.features.identity.domain.value_objects.role import Role
from restaurant_hub.shared.application.network_origin import network_origin

from .dependencies import AuthenticatedActor, IdentityGuard
from .schemas import (
    ChangeMyNameRequest,
    ChangeUnitTimezoneRequest,
    CorrectOwnerEmailRequest,
    CreateUnitRequest,
    CreateUserRequest,
    ImpersonationRequest,
    ImpersonatorResponse,
    InviteOwnerRequest,
    InviteUserRequest,
    LoginRequest,
    LogoutRequest,
    MeResponse,
    ModuleSettingsResponse,
    MyRestaurantResponse,
    MyUnitResponse,
    PlatformOwnerResponse,
    PlatformRestaurantResponse,
    PlatformUnitResponse,
    ProvisionedRestaurantResponse,
    ProvisionRestaurantRequest,
    RefreshRequest,
    RequestPasswordResetRequest,
    SetPasswordRequest,
    SetupLinkResponse,
    TokenResponse,
    UnitResponse,
    UpdateModuleSettingsRequest,
    UpdateUserAccessRequest,
    UserResponse,
    UserSummaryResponse,
)

router = APIRouter(tags=["identity"])

# Identificador do caminho, que vai ao banco como veio: o byte NUL é 422 aqui, não 500 lá.
PathId = Annotated[str, Path(pattern=r"^[^\x00]+$")]


def _not_wired(name: str) -> Never:
    raise RuntimeError(
        f"dependência {name!r} não foi conectada pelo composition root — "
        "veja wire_dependencies() e create_app()"
    )


def _get_authenticate_user() -> AuthenticateUserUseCase:
    _not_wired("authenticate_user")


def _get_refresh_session() -> RefreshSessionUseCase:
    _not_wired("refresh_session")


def _get_revoke_session() -> RevokeSessionUseCase:
    _not_wired("revoke_session")


def _get_provision_restaurant() -> ProvisionRestaurantUseCase:
    _not_wired("provision_restaurant")


def _get_create_unit() -> CreateUnitUseCase:
    _not_wired("create_unit")


def _get_change_unit_timezone() -> ChangeUnitTimezoneUseCase:
    _not_wired("change_unit_timezone")


def _get_create_user() -> CreateUserUseCase:
    _not_wired("create_user")


def _get_list_users() -> ListUsersUseCase:
    _not_wired("list_users")


def _get_update_user_access() -> UpdateUserAccessUseCase:
    _not_wired("update_user_access")


def _get_change_account_status() -> ChangeAccountStatusUseCase:
    _not_wired("change_account_status")


def _get_invite_user() -> InviteUserUseCase:
    _not_wired("invite_user")


def _get_invite_owner() -> InviteOwnerUseCase:
    _not_wired("invite_owner")


def _get_correct_owner_email() -> CorrectOwnerEmailUseCase:
    _not_wired("correct_owner_email")


def _get_reissue_setup_link() -> ReissueSetupLinkUseCase:
    _not_wired("reissue_setup_link")


def _get_request_password_reset() -> RequestPasswordResetUseCase:
    _not_wired("request_password_reset")


def _get_set_password_with_token() -> SetPasswordWithTokenUseCase:
    _not_wired("set_password_with_token")


def _get_get_my_account() -> GetMyAccountUseCase:
    _not_wired("get_my_account")


def _get_change_my_name() -> ChangeMyNameUseCase:
    _not_wired("change_my_name")


def _get_start_impersonation() -> StartImpersonationUseCase:
    _not_wired("start_impersonation")


def _get_list_platform_restaurants() -> ListPlatformRestaurantsUseCase:
    _not_wired("list_platform_restaurants")


def _get_get_module_settings() -> GetModuleSettingsUseCase:
    _not_wired("get_module_settings")


def _get_update_module_settings() -> UpdateModuleSettingsUseCase:
    _not_wired("update_module_settings")


def _get_guard() -> IdentityGuard:
    _not_wired("identity_guard")


def _request_origin(request: Request) -> str:
    """De onde veio o pedido, para o limite de tentativas (ADR 0.0.0038).

    O endereço que o servidor informa, nunca um cabeçalho lido aqui.
    """
    return network_origin(None if request.client is None else request.client.host)


def _authenticated_actor(
    request: Request,
    guard: Annotated[IdentityGuard, Depends(_get_guard)],
) -> AuthenticatedActor:
    """Autenticação como **dependência**, e não como chamada no corpo da rota.

    A diferença é observável: o FastAPI resolve as dependências **antes** de
    validar o corpo da requisição. Autenticando aqui, uma requisição sem
    credencial recebe 401 mesmo que o corpo esteja malformado; autenticando
    dentro da rota, o 422 da validação do corpo chegaria primeiro — e um cliente
    sem credencial nenhuma passaria a distinguir "meu corpo tem forma válida" de
    "não tem", sondando o schema de endpoints protegidos.

    É também o que o concept §7.5 declara: `Depends`, não middleware. Com
    `Depends`, uma rota **sem** o guard é visível na assinatura da função; com
    middleware global seria preciso manter uma allowlist de rotas públicas, que
    erra por omissão e **abre** rota sem querer.
    """
    return guard.authenticate(request)


def _person_name(raw: str | None) -> PersonName | None:
    return None if raw is None else PersonName(raw)


def _name_text(name: PersonName | None) -> str | None:
    return None if name is None else name.value


def _unit_response(result: UnitResult) -> UnitResponse:
    return UnitResponse(
        id=result.id,
        restaurant_id=result.restaurant_id,
        name=result.name,
        timezone=result.timezone,
    )


def _user_response(result: UserResult) -> UserResponse:
    return UserResponse(
        id=result.id,
        email=result.email.value,
        name=_name_text(result.name),
        role=result.role.value,
        tenant_id=result.tenant_id,
        unit_ids=list(result.unit_ids),
    )


def _user_summary_response(result: UserSummaryResult) -> UserSummaryResponse:
    return UserSummaryResponse(
        id=result.id,
        email=result.email.value,
        name=_name_text(result.name),
        role=result.role.value,
        tenant_id=result.tenant_id,
        unit_ids=list(result.unit_ids),
        status=result.status,
    )


def _me_response(result: MyAccountResult) -> MeResponse:
    restaurant = (
        MyRestaurantResponse(id=result.restaurant_id, name=result.restaurant_name)
        if result.restaurant_id is not None and result.restaurant_name is not None
        else None
    )
    return MeResponse(
        user_id=result.user_id,
        email=result.email.value,
        name=_name_text(result.name),
        role=result.role.value,
        restaurant=restaurant,
        units=[MyUnitResponse(id=u.id, name=u.name, timezone=u.timezone) for u in result.units],
        impersonated_by=(
            ImpersonatorResponse(
                user_id=result.impersonated_by_user_id, email=result.impersonated_by_email.value
            )
            if result.impersonated_by_user_id is not None
            and result.impersonated_by_email is not None
            else None
        ),
    )


def _platform_restaurant_response(result: PlatformRestaurantResult) -> PlatformRestaurantResponse:
    return PlatformRestaurantResponse(
        id=result.id,
        name=result.name,
        units=[
            PlatformUnitResponse(id=u.id, name=u.name, timezone=u.timezone) for u in result.units
        ],
        owners=[
            PlatformOwnerResponse(
                id=o.id, email=o.email.value, name=_name_text(o.name), status=o.status
            )
            for o in result.owners
        ],
    )


def _module_settings_response(result: ModuleSettingsResult) -> ModuleSettingsResponse:
    return ModuleSettingsResponse(modules=result.settings.choices(), version=result.version)


def _provisioned_restaurant_response(
    result: ProvisionedRestaurantResult,
) -> ProvisionedRestaurantResponse:
    return ProvisionedRestaurantResponse(
        id=result.id, name=result.name, owner=_user_response(result.owner)
    )


def _token_response(result: AuthenticationResult) -> TokenResponse:
    return TokenResponse(
        access_token=result.access_token,
        refresh_token=result.refresh_token,
        access_token_expires_at=result.access_token_expires_at,
        refresh_token_expires_at=result.refresh_token_expires_at,
    )


# ---------------------------------------------------------------------------
# Autenticação — as três rotas públicas
# ---------------------------------------------------------------------------


@router.post("/auth/login", response_model=TokenResponse)
def login(
    payload: LoginRequest,
    origin: Annotated[str, Depends(_request_origin)],
    use_case: Annotated[AuthenticateUserUseCase, Depends(_get_authenticate_user)],
) -> TokenResponse:
    """Autentica por e-mail e senha e abre uma sessão de refresh.

    Pública por definição. E-mail malformado levanta `InvalidEmailError` (422)
    antes de qualquer consulta — sem custo e sem tocar o banco. Tentativas demais no
    minuto são 429 com `Retry-After`, tenha o e-mail conta ou não.
    """
    result = use_case.execute(
        AuthenticateUserCommand(
            email=Email(payload.email),
            plain_password=payload.password.get_secret_value(),
            origin=origin,
        )
    )
    return _token_response(result)


@router.post("/auth/refresh", response_model=TokenResponse)
def refresh(
    payload: RefreshRequest,
    use_case: Annotated[RefreshSessionUseCase, Depends(_get_refresh_session)],
) -> TokenResponse:
    """Rotaciona o par de tokens.

    **Não exige access token**: a autoridade da operação é a posse do refresh —
    é justamente a rota que existe para quando o access já expirou. Reapresentar
    um refresh já rotacionado dispara a detecção de reuso e derruba as sessões do
    usuário (concept §5 regra 5).
    """
    result = use_case.execute(
        RefreshSessionCommand(refresh_token=payload.refresh_token.get_secret_value())
    )
    return _token_response(result)


@router.post("/auth/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(
    payload: LogoutRequest,
    use_case: Annotated[RevokeSessionUseCase, Depends(_get_revoke_session)],
) -> Response:
    """Encerra a sessão do refresh apresentado.

    Devolve 204 **sempre**, inclusive para token desconhecido ou já revogado. Um
    404 aqui diria, a quem não tem credencial nenhuma, se um dado valor de
    refresh existe.
    """
    use_case.execute(RevokeSessionCommand(refresh_token=payload.refresh_token.get_secret_value()))
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/auth/impersonation", response_model=TokenResponse)
def start_impersonation(
    payload: ImpersonationRequest,
    actor: Annotated[AuthenticatedActor, Depends(_authenticated_actor)],
    guard: Annotated[IdentityGuard, Depends(_get_guard)],
    use_case: Annotated[StartImpersonationUseCase, Depends(_get_start_impersonation)],
) -> TokenResponse:
    """O `platform_admin` abre uma sessão que age como dono de um restaurante.

    Issue #282, ADR 0.0.0029. Resposta no formato do login. O token emitido tem o
    próprio admin como sujeito, papel `owner`, o restaurante escolhido como tenant e
    a claim `act` (RFC 8693 §4.1): não se passa por um dono real. Sair é o
    `POST /auth/logout` com o refresh desta sessão, que revoga só ela.

    Exige `manage_platform`: só `platform_admin`, e nunca uma sessão de acesso (que
    age como `owner`). Restaurante inexistente → 404.
    """
    guard.authorize(actor, Permission.MANAGE_PLATFORM)

    result = use_case.execute(
        StartImpersonationCommand(
            actor_id=actor.claims.subject,
            restaurant_id=RestaurantId(payload.restaurant_id),
            source_session_id=actor.claims.session_id,
            acting_tenant_id=actor.acting_tenant_id,
        )
    )
    return _token_response(result)


@router.get("/platform/restaurants", response_model=list[PlatformRestaurantResponse])
def list_platform_restaurants(
    actor: Annotated[AuthenticatedActor, Depends(_authenticated_actor)],
    guard: Annotated[IdentityGuard, Depends(_get_guard)],
    use_case: Annotated[ListPlatformRestaurantsUseCase, Depends(_get_list_platform_restaurants)],
) -> list[PlatformRestaurantResponse]:
    """O diretório da plataforma: restaurantes e unidades, em ordem de nome.

    Issue #282, ADR 0.0.0029. Exige `manage_platform` — os demais papéis e a sessão
    de acesso como dono recebem 403.
    """
    guard.authorize(actor, Permission.MANAGE_PLATFORM)

    results = use_case.execute(
        ListPlatformRestaurantsCommand(
            actor_id=actor.claims.subject, acting_tenant_id=actor.acting_tenant_id
        )
    )
    return [_platform_restaurant_response(result) for result in results]


# ---------------------------------------------------------------------------
# Tenancy — as quatro rotas de criação e a de alteração da unidade, todas autenticadas
# ---------------------------------------------------------------------------


@router.post(
    "/restaurants",
    response_model=ProvisionedRestaurantResponse,
    status_code=status.HTTP_201_CREATED,
)
def provision_restaurant(
    payload: ProvisionRestaurantRequest,
    actor: Annotated[AuthenticatedActor, Depends(_authenticated_actor)],
    guard: Annotated[IdentityGuard, Depends(_get_guard)],
    use_case: Annotated[ProvisionRestaurantUseCase, Depends(_get_provision_restaurant)],
) -> ProvisionedRestaurantResponse:
    """Provisiona um tenant: o restaurante **e** o seu primeiro `owner`, tudo ou nada.

    **O dono é convidado** (ADR 0.0.0018): o corpo leva só o e-mail dele, a conta
    nasce pendente e o link de definição de senha sai por e-mail depois do
    commit. A resposta não carrega token nem link. Se o envio falha, a resposta é
    500 com o tenant já comitado, e o dono recupera pelo pedido público de
    redefinição de senha.

    Exige `manage_platform`, isto é: **só `platform_admin`** (decisão do sponsor
    de 2026-07-19). `tenant_id=None` no comando de autorização porque esta é uma
    ação de plataforma, não de tenant — e um ator com tenant falha antes disso,
    na checagem de permissão.

    **Restaurante e dono nascem numa unidade de trabalho** (ADR 0.0.0014): antes
    eram duas chamadas, e uma falha entre elas deixava um restaurante que ninguém
    opera. Nenhum caminho da API cria restaurante sem dono.

    **É uma das duas exceções declaradas à regra "não se concede o que não se
    detém"** (a outra é `POST /restaurants/{id}/owners`): o ator emite um `owner`
    sem deter `manage_tenant` nem `manage_users` — é o que bootstrap significa.
    O papel não vem do request: é o literal `Role.OWNER` dentro do use case, e é
    isso que mantém "nenhuma rota emite `platform_admin`" (ADR 2.4.0003 §2b).
    """
    guard.authorize(actor, Permission.MANAGE_PLATFORM)

    result = use_case.execute(
        ProvisionRestaurantCommand(
            actor_id=actor.claims.subject,
            name=payload.name,
            owner_email=Email(payload.owner.email),
            owner_name=_person_name(payload.owner.name),
            acting_tenant_id=actor.acting_tenant_id,
        )
    )
    return _provisioned_restaurant_response(result)


@router.post(
    "/restaurants/{restaurant_id}/owners",
    response_model=UserResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_restaurant_owner(
    restaurant_id: PathId,
    payload: InviteOwnerRequest,
    actor: Annotated[AuthenticatedActor, Depends(_authenticated_actor)],
    guard: Annotated[IdentityGuard, Depends(_get_guard)],
    use_case: Annotated[InviteOwnerUseCase, Depends(_get_invite_owner)],
) -> UserResponse:
    """Convida um `owner` para um restaurante existente — ação de **plataforma**.

    **O dono é convidado, não recebe senha** (ADR 0.0.0018): a conta nasce
    pendente e o link de definição de senha sai só no e-mail. Antes da issue #114
    a rota criava a conta com a senha escolhida pelo `platform_admin`; até a Stage
    2.7 ela convidava pelo use case do convite de tenant. Desde então roda o
    `InviteOwnerUseCase`, que declara o próprio requisito — `manage_platform` — e
    o autoriza antes de qualquer outra instrução (ADR 2.7.0001 §Decision 4).

    Até a issue #67 esta rota **era** o bootstrap: o restaurante nascia sozinho em
    `POST /restaurants` e o dono vinha aqui, numa segunda chamada. Hoje o
    restaurante já nasce com o dono (ADR 0.0.0014), e esta rota ficou como o
    caminho de suporte da plataforma — devolver acesso a um tenant cujos donos o
    perderam, ou dar dono a restaurante criado antes da mudança. `platform_admin`
    detém **apenas** `manage_platform` (mapa da 2.1) e não cria usuário pela rota
    de tenant (ADR 2.4.0003 §5).

    **É exceção declarada à regra "não se concede o que não se detém"**: o ator
    emite um `owner` sem deter `manage_tenant` nem `manage_users`. O que contém a
    exceção não é a regra, é o conjunto de rotas: são duas (esta e
    `POST /restaurants`), as duas exigem `manage_platform`, e nas duas o papel é o
    literal `Role.OWNER`, dentro do use case, nunca vindo do request. É isso que
    garante que **nenhuma rota emite `platform_admin`**.

    **O tenant vem do PATH, não do ator** (concept §5 regra 3, segunda origem):
    o ator é `platform_admin` e o seu `actor_tenant_id` é necessariamente `None`,
    então tirá-lo do ator produziria `MissingTenantError` e a rota seria
    natimorta. Um path param nomeia o recurso e é resolvido contra o banco
    (`RestaurantNotFoundError` → 404), ao contrário de um campo de corpo, que
    seria afirmação não verificada do cliente.
    """
    guard.authorize(actor, Permission.MANAGE_PLATFORM)

    result = use_case.execute(
        InviteOwnerCommand(
            actor_id=actor.claims.subject,
            email=Email(payload.email),
            name=_person_name(payload.name),
            tenant_id=RestaurantId(restaurant_id),
            acting_tenant_id=actor.acting_tenant_id,
        )
    )
    return _user_response(result)


@router.patch(
    "/restaurants/{restaurant_id}/owners/{user_id}",
    response_model=UserResponse,
)
def correct_owner_email(  # noqa: PLR0913 — os dois ids do path, o corpo e as três dependências
    restaurant_id: PathId,
    user_id: PathId,
    payload: CorrectOwnerEmailRequest,
    actor: Annotated[AuthenticatedActor, Depends(_authenticated_actor)],
    guard: Annotated[IdentityGuard, Depends(_get_guard)],
    use_case: Annotated[CorrectOwnerEmailUseCase, Depends(_get_correct_owner_email)],
) -> UserResponse:
    """Corrige o e-mail de um dono que ainda não definiu a senha, e o convida de novo.

    Issue #451, ADR 0.0.0040. Ação de **plataforma** (`manage_platform`). Os links já enviados
    deixam de valer e um convite novo sai para o endereço do corpo; o endereço igual ao
    gravado só reenvia. A resposta não carrega token nem link.

    - 404: a conta não existe, não é dono, ou não é deste restaurante.
    - 409: a conta já definiu a senha ou está desativada; ou o e-mail é de outra conta, o mesmo
      409 de `POST /restaurants/{id}/owners`.
    - 500: a correção foi gravada e o e-mail não saiu. Repetir o pedido reenvia.
    """
    guard.authorize(actor, Permission.MANAGE_PLATFORM)

    result = use_case.execute(
        CorrectOwnerEmailCommand(
            actor_id=actor.claims.subject,
            restaurant_id=RestaurantId(restaurant_id),
            user_id=UserId(user_id),
            email=Email(payload.email),
            acting_tenant_id=actor.acting_tenant_id,
        )
    )
    return _user_response(result)


@router.post(
    "/restaurants/{restaurant_id}/units",
    response_model=UnitResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_unit(
    restaurant_id: PathId,
    payload: CreateUnitRequest,
    actor: Annotated[AuthenticatedActor, Depends(_authenticated_actor)],
    guard: Annotated[IdentityGuard, Depends(_get_guard)],
    use_case: Annotated[CreateUnitUseCase, Depends(_get_create_unit)],
) -> UnitResponse:
    """Cria uma unidade sob um restaurante — ação do `owner`.

    Exige `manage_tenant`, que só o `owner` detém: `manager`/`hr` não têm, e
    `platform_admin` também não ("acesso de plataforma não é acesso de
    restaurante"). É a decisão do sponsor: o `owner` cria e gerencia unidades.

    O `restaurant_id` do path é passado como **alvo** da autorização, de modo que
    um `owner` de outro tenant falha em `_assert_tenant_scope` antes de qualquer
    escrita.
    """
    tenant_id = RestaurantId(restaurant_id)
    guard.authorize(actor, Permission.MANAGE_TENANT, tenant_id=tenant_id)

    result = use_case.execute(
        CreateUnitCommand(
            actor_id=actor.claims.subject,
            restaurant_id=tenant_id,
            name=payload.name,
            timezone=payload.timezone,
            acting_tenant_id=actor.acting_tenant_id,
        )
    )
    return _unit_response(result)


@router.patch(
    "/restaurants/{restaurant_id}/units/{unit_id}",
    response_model=UnitResponse,
)
def change_unit_timezone(  # noqa: PLR0913 — os dois ids do path, o corpo e as três dependências
    restaurant_id: PathId,
    unit_id: PathId,
    payload: ChangeUnitTimezoneRequest,
    actor: Annotated[AuthenticatedActor, Depends(_authenticated_actor)],
    guard: Annotated[IdentityGuard, Depends(_get_guard)],
    use_case: Annotated[ChangeUnitTimezoneUseCase, Depends(_get_change_unit_timezone)],
) -> UnitResponse:
    """Altera o fuso de uma unidade já criada — ação do `owner` (issue #236).

    `PATCH` sobre a unidade, endereçada como na criação: o restaurante do path é o
    tenant alvo, e a unidade, filha dele. O corpo leva só o que muda (`timezone`); a
    resposta é a unidade como ficou, a mesma `UnitResponse` da criação.

    Exige `manage_tenant`, como `POST /restaurants/{id}/units`. A unidade vai no
    pedido de autorização: owner de outro tenant, unidade de outro restaurante e
    unidade inexistente recebem o mesmo 403 de corpo constante, antes do use case.
    A chave só é conferida para quem passou da autorização: fora da base IANA é
    422 sem gravar. (Corpo sem `timezone` é 422 do FastAPI, que valida o corpo
    antes do handler — o formato não revela nada da base.)
    """
    tenant_id = RestaurantId(restaurant_id)
    target_unit = UnitId(unit_id)
    guard.authorize(actor, Permission.MANAGE_TENANT, tenant_id=tenant_id, unit_id=target_unit)

    result = use_case.execute(
        ChangeUnitTimezoneCommand(
            actor_id=actor.claims.subject,
            restaurant_id=tenant_id,
            unit_id=target_unit,
            timezone=payload.timezone,
            acting_tenant_id=actor.acting_tenant_id,
        )
    )
    return _unit_response(result)


@router.get("/me", response_model=MeResponse)
def read_me(
    actor: Annotated[AuthenticatedActor, Depends(_authenticated_actor)],
    use_case: Annotated[GetMyAccountUseCase, Depends(_get_get_my_account)],
) -> MeResponse:
    """A conta autenticada, o restaurante e as unidades que ela enxerga (issue #258).

    **Autentica e não autoriza**, de propósito (ADR 0.0.0026 §4): não há alvo além
    do próprio ator, e uma permissão que todo papel detivesse não decidiria nada. A
    rota não lê path, query nem corpo — o sujeito e o tenant são os do token (ADR
    0.0.0005), e o use case confere o tenant contra a conta gravada (403 se
    divergir; 401 se o sujeito sumiu). No Gate 2 ela está na allowlist das rotas do
    próprio ator (`tests/e2e/test_deny_by_default.py`), fora só da perna do 403.
    """
    result = use_case.execute(
        GetMyAccountCommand(
            actor_id=actor.claims.subject,
            token_tenant_id=actor.claims.tenant_id,
            acting_tenant_id=actor.acting_tenant_id,
        )
    )
    return _me_response(result)


@router.put("/me/name", status_code=status.HTTP_204_NO_CONTENT)
def change_my_name(
    payload: ChangeMyNameRequest,
    actor: Annotated[AuthenticatedActor, Depends(_authenticated_actor)],
    use_case: Annotated[ChangeMyNameUseCase, Depends(_get_change_my_name)],
) -> None:
    """A pessoa troca ou apaga o próprio nome (issue #437, ADR 0.0.0039).

    **Autentica e não autoriza**, como `GET /me`: o alvo é o próprio ator, e não há como nomear
    outra conta. O nome vai no corpo, nunca no endereço, que fica nos logs de acesso.
    """
    use_case.execute(
        ChangeMyNameCommand(
            actor_id=actor.claims.subject,
            token_tenant_id=actor.claims.tenant_id,
            name=_person_name(payload.name),
            acting_tenant_id=actor.acting_tenant_id,
        )
    )


@router.post(
    "/users",
    response_model=UserResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_user(
    payload: CreateUserRequest,
    actor: Annotated[AuthenticatedActor, Depends(_authenticated_actor)],
    guard: Annotated[IdentityGuard, Depends(_get_guard)],
    use_case: Annotated[CreateUserUseCase, Depends(_get_create_user)],
) -> UserResponse:
    """Cria um usuário dentro do tenant do **ator**.

    Três defesas compõem esta rota, e nenhuma delas é opcional:

    1. **"Não se concede o que não se detém"** — o conjunto de permissões
       exigidas inclui todas as do papel alvo, derivadas do mapa da 2.1. Um
       `manager` (que tem `manage_users`) não cria um `owner` (que tem
       `manage_tenant`), e ninguém cria um `platform_admin`.
    2. **Autorização por unidade requisitada** — cada `unit_id` do corpo é
       checado. Além de impedir que um `manager` vincule alguém a uma unidade que
       não enxerga, é o que mantém seguras as faixas 404/422: uma unidade
       não-visível levaria a `UnitNotFoundError` (404) ou `CrossTenantError`
       (422), reabrindo o oráculo de enumeração. Desde a Stage 2.7 o use case
       repete a mesma autorização como primeira instrução, e esta, aqui, é a
       defesa em profundidade (ADR 2.7.0001).
    3. **O tenant vem do ator**, nunca do corpo — o schema sequer tem o campo.
    """
    target_role = Role.from_string(payload.role)
    unit_ids = tuple(UnitId(unit_id) for unit_id in payload.unit_ids)

    authorized = guard.authorize_all(
        actor,
        required_permissions_for_role(target_role),
        tenant_id=actor.claims.tenant_id,
        unit_ids=unit_ids,
    )

    result = use_case.execute(
        CreateUserCommand(
            actor_id=actor.claims.subject,
            email=Email(payload.email),
            name=_person_name(payload.name),
            new_password=NewPassword(payload.password.get_secret_value()),
            role=target_role,
            tenant_id=authorized.actor_tenant_id,
            unit_ids=unit_ids,
            acting_tenant_id=actor.acting_tenant_id,
        )
    )
    return _user_response(result)


@router.get("/users", response_model=list[UserSummaryResponse])
def list_users(
    actor: Annotated[AuthenticatedActor, Depends(_authenticated_actor)],
    guard: Annotated[IdentityGuard, Depends(_get_guard)],
    use_case: Annotated[ListUsersUseCase, Depends(_get_list_users)],
) -> list[UserSummaryResponse]:
    """As contas do restaurante do **ator**, em ordem de e-mail (issue #328).

    Exige `view_users` (dono, gerente e RH). O dono recebe todas; gerente e RH, a
    própria e as que têm vínculo com alguma unidade sua. Nenhum campo de senha, hash,
    token ou link. Sem parâmetros e sem paginação (ADR 0.0.0035).
    """
    guard.authorize(actor, Permission.VIEW_USERS, tenant_id=actor.claims.tenant_id)

    results = use_case.execute(
        ListUsersCommand(
            actor_id=actor.claims.subject,
            tenant_id=actor.claims.tenant_id,
            acting_tenant_id=actor.acting_tenant_id,
        )
    )
    return [_user_summary_response(result) for result in results]


@router.patch("/users/{user_id}", response_model=UserSummaryResponse)
def update_user_access(
    user_id: PathId,
    payload: UpdateUserAccessRequest,
    actor: Annotated[AuthenticatedActor, Depends(_authenticated_actor)],
    guard: Annotated[IdentityGuard, Depends(_get_guard)],
    use_case: Annotated[UpdateUserAccessUseCase, Depends(_get_update_user_access)],
) -> UserSummaryResponse:
    """Muda o papel e as unidades de uma conta do restaurante do **ator** (issue #328).

    A borda confere `view_users`, que não depende da conta alvo; o requisito inteiro — o
    de criar a conta como ela está **e** como ela ficaria — é do use case, que a lê na
    vez do restaurante (ADR 0.0.0035).

    - 403 de corpo constante: papel ou unidade que o ator não poderia conceder, conta de
      outro restaurante e conta inexistente, sem distinção.
    - 409: a própria conta, ou a mudança que deixaria o restaurante sem dono com conta
      ativa.

    Se o acesso diminui, as sessões da conta caem.
    """
    guard.authorize(actor, Permission.VIEW_USERS, tenant_id=actor.claims.tenant_id)

    result = use_case.execute(
        UpdateUserAccessCommand(
            actor_id=actor.claims.subject,
            tenant_id=actor.claims.tenant_id,
            user_id=UserId(user_id),
            role=Role.from_string(payload.role) if payload.role is not None else None,
            unit_ids=(
                tuple(UnitId(unit_id) for unit_id in payload.unit_ids)
                if payload.unit_ids is not None
                else None
            ),
            acting_tenant_id=actor.acting_tenant_id,
        )
    )
    return _user_summary_response(result)


@router.post("/users/{user_id}/deactivation", response_model=UserSummaryResponse)
def deactivate_account(
    user_id: PathId,
    actor: Annotated[AuthenticatedActor, Depends(_authenticated_actor)],
    guard: Annotated[IdentityGuard, Depends(_get_guard)],
    use_case: Annotated[ChangeAccountStatusUseCase, Depends(_get_change_account_status)],
) -> UserSummaryResponse:
    """Desativa uma conta do restaurante do **ator**; as sessões dela caem (issue #259).

    Dono e RH; o RH alcança gerente e funcionário cujas unidades são todas suas. Não desliga
    o funcionário (`POST …/termination`, em staff), nem o desligamento chama esta rota. A
    borda confere `view_users`; o resto depende da conta e é do use case (ADR 0.0.0036).

    - 403 de corpo constante: papel ou unidade fora do alcance do ator, conta de outro
      restaurante e conta inexistente, sem distinção.
    - 409: a própria conta, ou a do último dono que consegue entrar.

    Conta já desativada responde 200 e nada muda.
    """
    return _change_account_status(user_id, actor, guard, use_case, active=False)


@router.post("/users/{user_id}/reactivation", response_model=UserSummaryResponse)
def reactivate_account(
    user_id: PathId,
    actor: Annotated[AuthenticatedActor, Depends(_authenticated_actor)],
    guard: Annotated[IdentityGuard, Depends(_get_guard)],
    use_case: Annotated[ChangeAccountStatusUseCase, Depends(_get_change_account_status)],
) -> UserSummaryResponse:
    """Devolve à conta o papel, as unidades e a senha que ela tinha (issue #259).

    Mesmas recusas da desativação. A pessoa entra de novo: nenhuma sessão antiga volta.
    """
    return _change_account_status(user_id, actor, guard, use_case, active=True)


@router.post("/users/{user_id}/setup-link", response_model=SetupLinkResponse)
def reissue_setup_link(
    user_id: PathId,
    actor: Annotated[AuthenticatedActor, Depends(_authenticated_actor)],
    guard: Annotated[IdentityGuard, Depends(_get_guard)],
    use_case: Annotated[ReissueSetupLinkUseCase, Depends(_get_reissue_setup_link)],
) -> SetupLinkResponse:
    """Emite outro link para uma conta que ainda não definiu a senha (issue #451, ADR 0.0.0040).

    Quem poderia criar a conta, com o papel e as unidades dela, recebe o link para entregar em
    mãos; todo link anterior deixa de valer. A borda confere `view_users`; o resto depende da
    conta e é do use case. A resposta é credencial e não fica em cache.

    - 403 de corpo constante: papel ou unidade fora do alcance do ator, conta de outro
      restaurante, conta inexistente, e a conta de um dono para o admin que age como dono.
    - 409: a conta já definiu a senha ou está desativada.
    """
    guard.authorize(actor, Permission.VIEW_USERS, tenant_id=actor.claims.tenant_id)

    result = use_case.execute(
        ReissueSetupLinkCommand(
            actor_id=actor.claims.subject,
            tenant_id=actor.claims.tenant_id,
            user_id=UserId(user_id),
            acting_tenant_id=actor.acting_tenant_id,
        )
    )
    return SetupLinkResponse(setup_link=result.setup_link)


def _change_account_status(
    user_id: str,
    actor: AuthenticatedActor,
    guard: IdentityGuard,
    use_case: ChangeAccountStatusUseCase,
    *,
    active: bool,
) -> UserSummaryResponse:
    guard.authorize(actor, Permission.VIEW_USERS, tenant_id=actor.claims.tenant_id)

    result = use_case.execute(
        ChangeAccountStatusCommand(
            actor_id=actor.claims.subject,
            tenant_id=actor.claims.tenant_id,
            user_id=UserId(user_id),
            active=active,
            acting_tenant_id=actor.acting_tenant_id,
        )
    )
    return _user_summary_response(result)


# ---------------------------------------------------------------------------
# Convite e definição de senha (Stage 2.5)
# ---------------------------------------------------------------------------


@router.post(
    "/users/invitations",
    response_model=UserResponse,
    status_code=status.HTTP_201_CREATED,
)
def invite_user(
    payload: InviteUserRequest,
    actor: Annotated[AuthenticatedActor, Depends(_authenticated_actor)],
    guard: Annotated[IdentityGuard, Depends(_get_guard)],
    use_case: Annotated[InviteUserUseCase, Depends(_get_invite_user)],
) -> UserResponse:
    """Convida uma pessoa para o tenant do **ator**.

    **A autorização é literalmente a mesma de `POST /users`**, e a repetição é
    deliberada: convidar concede exatamente o mesmo acesso que criar, então
    afrouxar aqui seria criar uma porta lateral para a escalada que aquela rota
    fecha. As três defesas continuam valendo — "não se concede o que não se
    detém" via `required_permissions_for_role`, autorização por unidade
    requisitada, e tenant vindo do ator e nunca do corpo.

    A resposta é o `UserResponse` de sempre: **nenhum campo de token**. O link
    existe apenas dentro do e-mail (concept §5 regra 1).
    """
    target_role = Role.from_string(payload.role)
    unit_ids = tuple(UnitId(unit_id) for unit_id in payload.unit_ids)

    authorized = guard.authorize_all(
        actor,
        required_permissions_for_role(target_role),
        tenant_id=actor.claims.tenant_id,
        unit_ids=unit_ids,
    )

    result = use_case.execute(
        InviteUserCommand(
            actor_id=actor.claims.subject,
            email=Email(payload.email),
            name=_person_name(payload.name),
            role=target_role,
            tenant_id=authorized.actor_tenant_id,
            unit_ids=unit_ids,
            acting_tenant_id=actor.acting_tenant_id,
        )
    )
    return _user_response(result)


@router.post(
    "/auth/password-reset-requests",
    status_code=status.HTTP_202_ACCEPTED,
)
def request_password_reset(
    payload: RequestPasswordResetRequest,
    origin: Annotated[str, Depends(_request_origin)],
    use_case: Annotated[RequestPasswordResetUseCase, Depends(_get_request_password_reset)],
) -> Response:
    """Pede a redefinição de senha. **Sempre 202, sempre com o mesmo corpo.**

    A exceção é o 429 do limite de tentativas, com `Retry-After`: conta igual com conta e sem
    conta (ADR 0.0.0038).

    Pública por definição, e é justamente por isso que a resposta não pode
    depender de o e-mail existir. **202 e não 200**: o servidor aceitou o pedido
    e não afirma nada sobre o que fez com ele — que é literalmente a semântica
    desejada e a única honesta.

    O corpo é vazio, então não há campo, mensagem nem contagem que difira entre
    os dois casos. O use case tampouco levanta: qualquer falha do envio ou da
    escrita é absorvida lá dentro, porque 500 num caminho e 202 no outro seria
    enumeração de contas pelo status (concept §5 regra 8).

    E-mail malformado ainda é 422, e isso **não** fura a regra: o formato é
    conhecimento que o cliente já tem antes de perguntar, e não revela nada
    sobre a base.
    """
    use_case.execute(RequestPasswordResetCommand(email=Email(payload.email), origin=origin))
    return Response(status_code=status.HTTP_202_ACCEPTED)


@router.post("/auth/password", status_code=status.HTTP_204_NO_CONTENT)
def set_password(
    payload: SetPasswordRequest,
    use_case: Annotated[SetPasswordWithTokenUseCase, Depends(_get_set_password_with_token)],
) -> Response:
    """Define a senha apresentando o token recebido por e-mail.

    **204 sem corpo — não autentica** (concept §5 regra 14). Devolver um par de
    tokens aqui transformaria o link de e-mail numa credencial de sessão: quem
    interceptasse o e-mail ganharia acesso sem nunca provar que sabe a senha.
    O cliente faz login pelo caminho normal, logo em seguida.

    O usuário alvo **não** vem do corpo: sai do registro que o servidor gravou ao
    emitir o token. Token desconhecido, expirado, já usado ou de usuário apagado
    produzem o mesmo 401 de corpo constante.

    Senha fora da regra (ADR 0.0.0038) é 422 antes de o token ser lido: não o gasta nem diz se
    ele vale.
    """
    use_case.execute(
        SetPasswordWithTokenCommand(
            token=payload.token.get_secret_value(),
            new_password=NewPassword(payload.password.get_secret_value()),
        )
    )
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# ---------------------------------------------------------------------------
# Módulos ligados do restaurante (Stage 13.6, ADR 13.6.0001)
# ---------------------------------------------------------------------------


@router.get("/module-settings", response_model=ModuleSettingsResponse)
def get_module_settings(
    actor: Annotated[AuthenticatedActor, Depends(_authenticated_actor)],
    guard: Annotated[IdentityGuard, Depends(_get_guard)],
    use_case: Annotated[GetModuleSettingsUseCase, Depends(_get_get_module_settings)],
) -> ModuleSettingsResponse:
    """Os módulos do restaurante do **ator** e se cada um está ligado — todo papel lê.

    Restaurante que nunca gravou recebe o default, na versão 0.
    """
    guard.authorize(actor, Permission.VIEW_MODULE_SETTINGS, tenant_id=actor.claims.tenant_id)

    result = use_case.execute(
        GetModuleSettingsCommand(
            actor_id=actor.claims.subject,
            tenant_id=actor.claims.tenant_id,
            acting_tenant_id=actor.acting_tenant_id,
        )
    )
    return _module_settings_response(result)


@router.put("/module-settings", response_model=ModuleSettingsResponse)
def update_module_settings(
    payload: UpdateModuleSettingsRequest,
    actor: Annotated[AuthenticatedActor, Depends(_authenticated_actor)],
    guard: Annotated[IdentityGuard, Depends(_get_guard)],
    use_case: Annotated[UpdateModuleSettingsUseCase, Depends(_get_update_module_settings)],
) -> ModuleSettingsResponse:
    """O dono liga e desliga os módulos; 409 se outra edição entrou antes.

    Desligar tira o módulo do menu e só: as rotas do módulo continuam respondendo.
    """
    guard.authorize(actor, Permission.MANAGE_TENANT, tenant_id=actor.claims.tenant_id)

    result = use_case.execute(
        UpdateModuleSettingsCommand(
            actor_id=actor.claims.subject,
            tenant_id=actor.claims.tenant_id,
            settings=ModuleSettings.from_choices(payload.modules),
            expected_version=payload.expected_version,
            acting_tenant_id=actor.acting_tenant_id,
        )
    )
    return _module_settings_response(result)
