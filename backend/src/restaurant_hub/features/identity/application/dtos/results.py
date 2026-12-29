"""Results — a saída de cada use case do BC identity.

Regra dura (CLAUDE.md §6, LAYOUT §7): use case devolve DTO, **nunca** entidade.
Por isso `UserResult` carrega campos, não um `User`.

Regra de segurança (concept §5.9): nenhum result carrega senha em claro nem
`PasswordHash`. Os segredos que saem daqui são o `refresh_token`, que é para o
cliente e — por definição — nunca é persistido (concept §5.11), e o `setup_link`
de `ProvisionedAccountResult`, carve-out **único** e declarado (ADR 3.5.0002).

**Cada result é construído num sítio só, e o sítio mora aqui** (issue #45,
Gate 8). `UserResult` era montado em `create_user` e `invite_user`;
`AuthenticationResult`, em `authenticate_user` e `refresh_session`. Dois sítios
já bastam para a falha que a regra fecha: acrescentar um campo ao result e
lembrar de um só dos dois compila, passa mypy quando o campo tem default, e
produz duas respostas diferentes para o mesmo recurso — a de login e a de
refresh, que os clientes tratam como intercambiáveis. A regra é mecânica
(`scripts/check_layout.py`, regra 8).

**`to_authentication_result` recebe o `IssuedRefreshToken`, não a `str`.** É o
que dá trabalho à função em vez de fazê-la um repasse: ela é o único ponto que
escolhe `.value` (o segredo que vai ao cliente) e nunca `.fingerprint` (o que
fica no banco). Aceitar a `str` já extraída devolveria essa escolha aos dois
chamadores, que é exatamente onde ela não deve morar.

`ProvisionedAccountResult` (Stage 3.5) é construído em `provision_account.py`, e o
`UserResult` que ele embrulha vem de `to_user_result` — a regra 8 vale para ele
como para os outros, contado pelo sítio da classe.
"""

from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from datetime import datetime

from restaurant_hub.features.identity.application.dtos.account_status import AccountStatus
from restaurant_hub.features.identity.application.dtos.tokens import IssuedRefreshToken
from restaurant_hub.features.identity.domain.entities.restaurant import Restaurant
from restaurant_hub.features.identity.domain.entities.unit import Unit
from restaurant_hub.features.identity.domain.entities.user import User
from restaurant_hub.features.identity.domain.value_objects.email import Email
from restaurant_hub.features.identity.domain.value_objects.identifiers import (
    RestaurantId,
    UnitId,
    UserId,
)
from restaurant_hub.features.identity.domain.value_objects.module_settings import ModuleSettings
from restaurant_hub.features.identity.domain.value_objects.person_name import PersonName
from restaurant_hub.features.identity.domain.value_objects.role import Role
from restaurant_hub.features.identity.domain.value_objects.unit_membership import (
    UnitMembership,
)


@dataclass(frozen=True)
class UnitResult:
    """Unidade criada, ou como ficou depois de alterada (issue #236)."""

    id: UnitId
    restaurant_id: RestaurantId
    name: str
    timezone: str


@dataclass(frozen=True)
class UserResult:
    """Usuário criado, com os vínculos de unidade efetivamente gravados."""

    id: UserId
    email: Email
    role: Role
    tenant_id: RestaurantId | None
    unit_ids: tuple[UnitId, ...]
    name: PersonName | None = None


@dataclass(frozen=True)
class UserSummaryResult:
    """Uma conta do restaurante: quem é, o que alcança e em que situação está (issue #328).

    `unit_ids` são **todos** os vínculos da conta, em ordem de id, inclusive os de
    unidade que o ator não enxerga: omiti-los faria uma edição derrubar vínculo sem
    ninguém ver (ADR 0.0.0035).
    """

    id: UserId
    email: Email
    role: Role
    tenant_id: RestaurantId | None
    unit_ids: tuple[UnitId, ...]
    status: AccountStatus
    name: PersonName | None = None


@dataclass(frozen=True)
class ProvisionedAccountResult:
    """Conta pendente provisionada **e** o link que a ativa (Stage 3.5).

    É o único result de identity que carrega o valor de um token de setup — o
    carve-out da regra 1 da 2.5 está no ADR 3.5.0002 §Status. Existe porque quem
    provisiona (o gateway de staff) ainda vai decidir o canal: e-mail ou em mãos.

    `repr=False` em `setup_link` pelo mesmo motivo de
    `RefreshSessionCommand.refresh_token`: o result atravessa a fachada e o
    gateway e fica nos locals de qualquer frame que falhe depois dele.
    (`AuthenticationResult.refresh_token` **não** tem `repr=False` — finding
    herdado da 2.2, registrado na Stage 3.5; fora da lista fechada de §5.13.)
    """

    user: UserResult
    setup_link: str = field(repr=False)


@dataclass(frozen=True)
class SetupLinkResult:
    """O link reemitido de uma conta pendente (issue #451, ADR 0.0.0040).

    É credencial viva: `repr=False` pela razão de `ProvisionedAccountResult.setup_link`.
    """

    setup_link: str = field(repr=False)


@dataclass(frozen=True)
class ProvisionedRestaurantResult:
    """Restaurante provisionado **com** o seu primeiro `owner` (ADR 0.0.0014).

    Os campos do restaurante vão planos: o restaurante e o dono nascem juntos,
    numa unidade, e o result descreve essa única operação. (O `RestaurantResult`
    do restaurante criado sozinho saiu com `CreateRestaurantUseCase` na issue
    #67 — não há mais caminho que crie restaurante sem dono.) O `UserResult` do
    dono vem de `to_user_result`, como em todo result que carrega usuário
    (regra 8).
    """

    id: RestaurantId
    name: str
    owner: UserResult


@dataclass(frozen=True)
class AccountRoleResult:
    """O papel de uma conta existente (Stage 3.8, ADR 3.8.0001 §3).

    Carrega o `Role` — como `UserResult` e `AuthorizedActor` —, não o valor em
    texto: a conversão para primitivo é da fachada, que é quem fala com outro
    bounded context.
    """

    role: Role


@dataclass(frozen=True)
class UnitTimezoneResult:
    """O fuso de uma unidade existente (issue #198, ADR 4.1.0005).

    `timezone` é a chave IANA (`America/Sao_Paulo`), conferida contra a base na
    criação (`Unit.create`). A leitura não a reconfere: a base do processo pode ter
    mudado desde então, e quem converte trata a chave que não carregar.
    """

    timezone: str


@dataclass(frozen=True)
class RestaurantSizeResult:
    """Um restaurante e quantas unidades ele tem (Stage 13.2, ADR 13.2.0001)."""

    id: RestaurantId
    name: str
    unit_count: int


@dataclass(frozen=True)
class OpenedRestaurantResult:
    """O dono do restaurante aberto e o link em que ele define a senha (Stage 13.5).

    `repr=False` no link pelo mesmo motivo de `ProvisionedAccountResult`.
    """

    owner_id: UserId
    setup_link: str = field(repr=False)


@dataclass(frozen=True)
class LoginEmailResult:
    """O e-mail de login de uma conta do tenant pedido (issue #322, ADR 4.6.0001 §4).

    Carrega o `Email`, não o texto: a conversão para primitivo é da fachada, como
    em `AccountRoleResult`. É endereço de contato, não credencial.
    """

    user_id: UserId
    email: Email


@dataclass(frozen=True)
class AccountSummaryResult:
    """Quem é uma conta, para quem vai vinculá-la (Stage 3.10, ADR 3.10.0002 §2).

    Attributes:
        user_id: a conta.
        tenant_id: o restaurante da conta; `None` só para `platform_admin`.
        unit_ids: as unidades de que **esta** conta é membro, em ordem estável.
        sees_every_unit: a conta enxerga todas as unidades do seu tenant sem
            membership (`User.bypasses_unit_scope`) — o dono. Falso para conta sem
            tenant: não há tenant cujas unidades alcançar.
    """

    user_id: UserId
    tenant_id: RestaurantId | None
    unit_ids: tuple[UnitId, ...]
    sees_every_unit: bool


@dataclass(frozen=True)
class MyAccountResult:
    """A própria conta, para o login autenticado (issue #258, ADR 0.0.0026).

    Attributes:
        user_id, email, role, name: a conta gravada; `name` é `None` em quem não o deu.
        restaurant_id, restaurant_name: o restaurante da conta; `None` para
            `platform_admin`.
        units: as unidades do tenant que a conta **enxerga** (`User.can_view_unit`),
            em ordem de nome e id. Enxergar não é ter registro de funcionário.
        impersonated_by_user_id, impersonated_by_email: o `platform_admin` que age
            como dono nesta sessão de acesso (ADR 0.0.0029), ou `None` numa sessão
            normal. Na sessão de acesso, `role` é `owner` e o restaurante e as
            unidades são os do acesso.
    """

    user_id: UserId
    email: Email
    role: Role
    restaurant_id: RestaurantId | None
    restaurant_name: str | None
    units: tuple[UnitResult, ...]
    impersonated_by_user_id: UserId | None = None
    impersonated_by_email: Email | None = None
    name: PersonName | None = None


@dataclass(frozen=True)
class PlatformRestaurantResult:
    """Um restaurante do diretório da plataforma, com as suas unidades (ADR 0.0.0029).

    É o que o `platform_admin` vê para escolher onde agir como dono. `units` vem em
    ordem de nome e id. `owners` são as contas de dono, em ordem de e-mail, com a situação: é
    por ela que a plataforma acha o convite a corrigir (issue #451, ADR 0.0.0040).
    """

    id: RestaurantId
    name: str
    units: tuple[UnitResult, ...]
    owners: tuple[UserSummaryResult, ...]


@dataclass(frozen=True)
class AuthenticationResult:
    """Par de tokens emitido por um login bem-sucedido.

    `refresh_token` é o valor opaco entregue ao cliente; o que a sessão persiste é
    apenas o seu fingerprint (ADR 2.2.0001).
    """

    access_token: str
    refresh_token: str
    access_token_expires_at: datetime
    refresh_token_expires_at: datetime
    user_id: UserId


@dataclass(frozen=True)
class AuthorizedActor:
    """Ator autorizado **e** o escopo que acabou de ser validado.

    `actor_tenant_id` é o tenant do próprio ator (`None` para `platform_admin`);
    `scope_tenant_id`/`scope_unit_id` são o alvo aprovado. Devolver o escopo evita
    que o adapter (2.4) tenha de re-derivar o alvo do request — o que reintroduziria
    no adapter a decisão que este use case existe para tomar.
    """

    user_id: UserId
    role: Role
    actor_tenant_id: RestaurantId | None
    scope_tenant_id: RestaurantId | None
    scope_unit_id: UnitId | None


@dataclass(frozen=True)
class ModuleSettingsResult:
    """Os módulos ligados do restaurante e a versão deles (0: o default, nunca gravado)."""

    settings: ModuleSettings
    version: int


def to_user_result(user: User, memberships: tuple[UnitMembership, ...]) -> UserResult:
    """O único sítio de construção de `UserResult` (Gate 8, issue #45).

    Recebe os vínculos **efetivamente gravados**, e não os pedidos: é o que o
    docstring da classe promete, e a ordem em que eles chegam é observável na
    resposta (`link_units` deduplica preservando-a).
    """
    return UserResult(
        id=user.id,
        email=user.email,
        role=user.role,
        tenant_id=user.tenant_id,
        unit_ids=tuple(membership.unit_id for membership in memberships),
        name=user.name,
    )


def to_user_summary_result(
    user: User, memberships: Iterable[UnitMembership], *, has_open_invitation: bool
) -> UserSummaryResult:
    """O único sítio de construção de `UserSummaryResult` (regra 8), e de quem decide a situação."""
    status = AccountStatus.PENDING if has_open_invitation else AccountStatus.ACTIVE
    return UserSummaryResult(
        id=user.id,
        email=user.email,
        role=user.role,
        tenant_id=user.tenant_id,
        unit_ids=tuple(sorted(membership.unit_id for membership in memberships)),
        status=status if user.is_active else AccountStatus.DISABLED,
        name=user.name,
    )


def to_unit_result(unit: Unit) -> UnitResult:
    """A unidade em DTO — os quatro campos que a entidade carrega."""
    return UnitResult(
        id=unit.id, restaurant_id=unit.restaurant_id, name=unit.name, timezone=unit.timezone
    )


def to_my_account_result(
    user: User,
    restaurant: Restaurant | None,
    units: tuple[Unit, ...],
    impersonator: User | None = None,
) -> MyAccountResult:
    """O único sítio de construção de `MyAccountResult` (regra 8).

    `units` chega já filtrada e ordenada pelo use case; aqui só se converte.
    `impersonator` é a conta gravada do admin numa sessão de acesso (ADR 0.0.0029).
    """
    return MyAccountResult(
        user_id=user.id,
        email=user.email,
        role=user.role,
        restaurant_id=restaurant.id if restaurant is not None else None,
        restaurant_name=restaurant.name if restaurant is not None else None,
        units=tuple(to_unit_result(unit) for unit in units),
        impersonated_by_user_id=impersonator.id if impersonator is not None else None,
        impersonated_by_email=impersonator.email if impersonator is not None else None,
        name=user.name,
    )


def to_platform_restaurant_result(
    restaurant: Restaurant, units: tuple[Unit, ...], owners: tuple[UserSummaryResult, ...]
) -> PlatformRestaurantResult:
    """O único sítio de construção de `PlatformRestaurantResult` (regra 8).

    `units` e `owners` chegam já ordenadas pelo use case; aqui só se converte.
    """
    return PlatformRestaurantResult(
        id=restaurant.id,
        name=restaurant.name,
        units=tuple(to_unit_result(unit) for unit in units),
        owners=owners,
    )


def to_authentication_result(
    *,
    access_token: str,
    issued_refresh: IssuedRefreshToken,
    access_token_expires_at: datetime,
    refresh_token_expires_at: datetime,
    user_id: UserId,
) -> AuthenticationResult:
    """O único sítio de construção de `AuthenticationResult` (Gate 8, issue #45).

    Só argumentos nomeados: os dois `datetime` e os dois valores de token são
    intercambiáveis por posição e trocá-los não é erro de tipo — seria um par de
    tokens com as expirações invertidas, servido com status 200.
    """
    return AuthenticationResult(
        access_token=access_token,
        refresh_token=issued_refresh.value,
        access_token_expires_at=access_token_expires_at,
        refresh_token_expires_at=refresh_token_expires_at,
        user_id=user_id,
    )


def to_module_settings_result(settings: ModuleSettings, version: int) -> ModuleSettingsResult:
    """O único sítio de construção de `ModuleSettingsResult` (regra 8)."""
    return ModuleSettingsResult(settings=settings, version=version)


@dataclass(frozen=True)
class UnitAudienceResult:
    """O nome da unidade e o e-mail das contas pedidas que a alcançam (Stage 9.7)."""

    unit_name: str
    emails: Mapping[UserId, Email]


@dataclass(frozen=True)
class AccountNamesResult:
    """O nome das contas pedidas que o têm; a ausente não se distingue da sem nome (issue #437)."""

    names: Mapping[UserId, PersonName]
