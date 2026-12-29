"""Fachada de identity — o *Open Host Service* in-process para outros bounded contexts.

**É o único módulo de identity que outro BC pode importar** (LAYOUT §3, ADR
3.5.0001 §1 e §4): o contrato `bc-independence` do import-linter nomeia
exatamente um par, `staff.adapters.out.identity.* -> identity.application.facade`,
e qualquer outro import de identity a partir de staff continua reprovando. Uma
segunda aresta entra por decisão — um segundo par nomeado —, nunca por deriva.

Três propriedades definem a fachada:

1. **Assinaturas em primitivos** (`str`, `Sequence[str]`, `Iterable[str]`, `bool`). A conversão
   para value object (`Email(...)`, `Role.from_string(...)`, `RestaurantId`,
   `UnitId`) acontece **aqui dentro**, para que o consumidor nunca precise
   nomear um tipo de identity — é o que mantém a varredura AST de
   `test_bc_independence.py` (nenhum módulo de staff nomeia `Role`/`Permission`)
   verdadeira com a aresta aberta.
2. **Não traduz exceção nenhuma.** As de identity sobem como são; quem traduz é o
   gateway do consumidor, no vocabulário do próprio BC (L-IG2 de staff). Para
   que o consumidor não precise de um segundo módulo de identity só para
   nomear o que vai capturar, este módulo **re-exporta** as duas exceções que
   um consumidor é esperado a traduzir: `EmailAlreadyRegisteredError` e
   `InvalidEmailError`. `InvitationNotSentError` (a falha do envio, desde a
   issue #175) **não** é re-exportada: o consumidor não a traduz — ela já tem
   handler, o de identity, registrado na app (L-IG2 de staff).
3. **Não autoriza as próprias operações.** Desde a Stage 2.7 os use cases de
   identity que agem em nome de um ator autorizam o próprio alvo, como os de
   staff e de scheduling (ADR 0.0.0020, ADR 2.7.0001); os cinco que só esta
   fachada chama ficam fora, por exclusão nomeada no inventário do ADR 0.0.0020:
   quem chama a fachada responde pela autorização do seu lado — para staff, o
   use case consumidor (`create_login_for_employee`, ADR 3.7.0001) e a rota R17
   exigem `manage_staff` **e** `manage_users` (concept 3.5 §5.3). A fachada é,
   assumidamente, um segundo caminho de entrada para "criar conta" que não passa
   por `required_permissions_for_role`; por isso **`provision_account` só aceita
   o papel `employee`** (ADR 2.7.0001 §Decision 5) — outro papel válido sobe
   `RoleNotProvisionableError` antes de qualquer porta. O gateway de staff já
   fixa o papel como valor (`"employee"`, L-IG1). Desde a Stage 4.5 o `employee`
   detém `view_own_schedule`, e criar um passou a exigir `manage_users` **e** ela; o
   argumento continua valendo por uma propriedade que `test_http_dependencies.py`
   trava: todo papel que detém o requisito de R17 (`manage_staff` e `manage_users`)
   detém também o que o `employee` detém (ADR 4.5.0001; nota no ADR 2.7.0001).

**A fachada de acesso (`IdentityAccessFacade`, issue #47, ADR 0.0.0016)** é a
segunda classe deste módulo, e a propriedade 3 não a contradiz: ela não autoriza
as **suas** chamadas, ela **expõe** a decisão de acesso de identity — a mesma que
o guard HTTP toma — em primitivos, para que o `AccessGuard` de staff seja
implementado em `staff/adapters/out/identity/` em vez de no `composition_root`.
Mora neste módulo, e não num segundo, para que a aresta continue sendo **um** par
nomeado no `.importlinter`. O que ela **não** faz é autenticar a requisição:
extrair o Bearer e anotar o ator para o log (#26) são do adapter HTTP de
identity, que publica `AccessPrincipal` — o tipo daqui — por
`IdentityGuard.authenticate_principal`.

**A fachada da unidade (`IdentityUnitFacade`, issue #198, ADR 4.1.0005)** é a
terceira classe deste módulo: a leitura do fuso da unidade, para o BC que converte
horário de parede em instante (e-mail da 4.6, ponto do Step 7, hub). Classe
própria, e não um método a mais em `IdentityFacade`, porque o consumidor é outro:
o gateway de staff não precisa do fuso, e quem precisa do fuso não precisa de
provisionar conta. Valem as três propriedades — primitivos, sem tradução, sem
autorizar —, e o endereço é o par (tenant, unidade): unidade de outro tenant é
`None`, como a inexistente. Os primeiros consumidores são timeclock (Stage 7.4, ADR
7.4.0002) e delivery (Stage 12.2), cada um pelo port de leitura dele; o par nomeado no
`.importlinter` nasce com cada consumidor.

**A fachada dos restaurantes (`IdentityRestaurantFacade`, Stage 13.2, ADR 13.2.0001)** é a
quarta: nome e número de unidades, para billing cobrar por unidade. Classe própria pela mesma
razão da anterior, com as mesmas três propriedades. É a única leitura daqui que pode devolver
mais de um restaurante, e por isso o consumidor só a chama inteira depois de autorizar o admin
da plataforma.

**A fachada do ator de sistema (`IdentitySystemActorFacade`, issue #75, ADR 0.0.0037)** é a
quinta: como um comando sem usuário obtém o ator que os use cases exigem. Classe própria para
que só o `composition_root` de um driver fora do HTTP a receba: `wire_command_dependencies`, para
os comandos de sincronização (ADR 10.4.0001).

**Todo ator que chega à fachada de acesso é conferido aqui**, uma vez para todos os BCs: o que
identity não emitiu é `ActorNotIssuedError`, e o identificador de alvo inválido é
`InvalidIdentifierError`, os dois antes de qualquer repositório (issues #75 e #76). O tradutor de
cada BC não repete a regra.

**A fachada do cadastro (`IdentitySignupFacade`, Stage 13.5, ADR 13.5.0001)** é a sexta, e a
única que cria conta de **dono**. A propriedade 3 vale de outro modo: billing também não autoriza,
porque a rota é pública. A autoridade é o link que chegou ao e-mail do dono, conferido por billing
antes de chamar. Re-exporta `RestaurantAlreadyExistsError`, que o consumidor traduz: é o que recebe
o segundo de dois cliques simultâneos no mesmo link.

**A fachada dos módulos (`IdentityModuleFacade`, Stage 11.4, ADR 11.4.0001)** é a sétima: diz se um
módulo está ligado num restaurante, para a rota sem login de ordering fechar quando ele está
desligado. Classe própria e com as mesmas três propriedades.

**A fachada dos destinatários (`IdentityAudienceFacade`, Stage 9.7, ADR 9.7.0001)** é a oitava: das
contas que pediram um aviso de uma unidade, quais ainda a alcançam, com o e-mail e o nome da
unidade. Quem pergunta é inventory. Valem as mesmas três propriedades.

**A fachada das unidades que o ator enxerga (`IdentityVisibleUnitsFacade`, Stage 8.2, ADR
8.2.0001)** é a nona: a "Unidade Geral" do hub soma as unidades de quem pergunta, e quem sabe
quais são é identity. É a leitura do `GET /me`, sobre o mesmo use case. Classe própria pela mesma
razão das outras. Enxergar a unidade não é poder agir nela: quem consome ainda autoriza cada uma.

**A fachada dos nomes (`IdentityAccountNameFacade`, issue #437, ADR 0.0.0039)** é a décima: o nome
de quem lançou, para as leituras de inventory, ordering e pos que guardam só o id da conta. Uma
chamada por página. Valem as mesmas três propriedades.

A fachada é montada **uma vez**, em `composition/identity.py`, sobre os **mesmos
repositórios, `EmailSender` e `Clock`** que servem as rotas de identity — um
grafo, não dois. Os três primeiros use cases por baixo dela nasceram na Stage
3.5; o quarto, `GetAccountRoleUseCase`, na 3.8 (ADR 3.8.0001 §3), o quinto,
`FindAccountByEmailUseCase`, na 3.10 (ADR 3.10.0002 §2), e o sexto,
`GetLoginEmailsUseCase`, na issue #322 (ADR 4.6.0001 §4) — os três de leitura. Todos
têm a fachada como único consumidor (ADR 3.5.0001 §Consequences). Desde a issue #322
ela tem dois consumidores: o gateway de staff e o diretório de e-mails de login de
scheduling (`scheduling/adapters/out/identity/`), pelo par já nomeado da 4.5.
"""

from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field

from restaurant_hub.features.identity.application.dtos.access_principal import (
    AccessPrincipal,
    is_issued,
)
from restaurant_hub.features.identity.application.dtos.commands import (
    AuthorizeActionCommand,
    AuthorizeSystemActionCommand,
    CheckEmailRegisteredCommand,
    FindAccountByEmailCommand,
    GetAccountRoleCommand,
    GetLoginEmailsCommand,
    GetMyAccountCommand,
    GetUnitTimezoneCommand,
    IssueSystemActorCommand,
    OpenRestaurantCommand,
    ProvisionAccountCommand,
    ReadAccountNamesCommand,
    ReadModuleSettingsCommand,
    ReadRestaurantDirectoryCommand,
    ReadUnitAudienceCommand,
    RevokeAllSessionsCommand,
    SendInvitationCommand,
)
from restaurant_hub.features.identity.application.errors import (
    ActorNotIssuedError,
    EmailAlreadyRegisteredError,
    PermissionDeniedError,
    RestaurantAlreadyExistsError,
    RoleNotProvisionableError,
)
from restaurant_hub.features.identity.application.use_cases.authorize_action import (
    AuthorizeActionUseCase,
    authorize_at_boundary,
)
from restaurant_hub.features.identity.application.use_cases.check_email_registered import (
    CheckEmailRegisteredUseCase,
)
from restaurant_hub.features.identity.application.use_cases.find_account_by_email import (
    FindAccountByEmailUseCase,
)
from restaurant_hub.features.identity.application.use_cases.get_account_role import (
    GetAccountRoleUseCase,
)
from restaurant_hub.features.identity.application.use_cases.get_login_emails import (
    GetLoginEmailsUseCase,
)
from restaurant_hub.features.identity.application.use_cases.get_my_account import (
    GetMyAccountUseCase,
)
from restaurant_hub.features.identity.application.use_cases.get_unit_timezone import (
    GetUnitTimezoneUseCase,
)
from restaurant_hub.features.identity.application.use_cases.issue_system_actor import (
    IssueSystemActorUseCase,
)
from restaurant_hub.features.identity.application.use_cases.open_restaurant import (
    OpenRestaurantUseCase,
)
from restaurant_hub.features.identity.application.use_cases.provision_account import (
    PROVISIONABLE_ROLES,
    ProvisionAccountUseCase,
)
from restaurant_hub.features.identity.application.use_cases.read_account_names import (
    ReadAccountNamesUseCase,
)
from restaurant_hub.features.identity.application.use_cases.read_module_settings import (
    ReadModuleSettingsUseCase,
)
from restaurant_hub.features.identity.application.use_cases.read_restaurant_directory import (
    ReadRestaurantDirectoryUseCase,
)
from restaurant_hub.features.identity.application.use_cases.read_unit_audience import (
    ReadUnitAudienceUseCase,
)
from restaurant_hub.features.identity.application.use_cases.revoke_all_sessions import (
    RevokeAllSessionsUseCase,
)
from restaurant_hub.features.identity.application.use_cases.send_invitation import (
    SendInvitationUseCase,
)
from restaurant_hub.features.identity.domain.exceptions.errors import (
    InvalidEmailError,
    InvalidIdentifierError,
)
from restaurant_hub.features.identity.domain.value_objects.email import Email
from restaurant_hub.features.identity.domain.value_objects.identifiers import (
    RestaurantId,
    UnitId,
    UserId,
)
from restaurant_hub.features.identity.domain.value_objects.module_settings import ProductModule
from restaurant_hub.features.identity.domain.value_objects.permission import Permission
from restaurant_hub.features.identity.domain.value_objects.person_name import PersonName
from restaurant_hub.features.identity.domain.value_objects.role import Role
from restaurant_hub.features.identity.domain.value_objects.system_purpose import SystemPurpose

__all__ = [
    "AccessGrant",
    "AccessPrincipal",
    "AccountSummary",
    "EmailAlreadyRegisteredError",
    "IdentityAccessFacade",
    "IdentityAudienceFacade",
    "IdentityFacade",
    "IdentityModuleFacade",
    "IdentityRestaurantFacade",
    "IdentitySignupFacade",
    "IdentitySystemActorFacade",
    "IdentityUnitFacade",
    "IdentityVisibleUnitsFacade",
    "InvalidEmailError",
    "PermissionDeniedError",
    "ProvisionedAccount",
    "RestaurantAlreadyExistsError",
    "RestaurantSize",
    "SignupEmail",
    "UnitAudience",
    "VisibleUnit",
]


@dataclass(frozen=True)
class ProvisionedAccount:
    """O que a fachada devolve ao consumidor: o id da conta e o link que a ativa.

    Primitivos, não `UserResult`: o consumidor não conhece os DTOs de identity.
    `repr=False` no link pelo mesmo motivo de `ProvisionedAccountResult` — é
    credencial bearer viva e atravessa dois BCs antes de chegar a quem a exibe.
    """

    user_id: str
    setup_link: str = field(repr=False)


@dataclass(frozen=True)
class AccountSummary:
    """Quem é uma conta, em primitivos (Stage 3.10, ADR 3.10.0002 §2).

    Attributes:
        user_id: a conta.
        tenant_id: o restaurante da conta; `None` só para `platform_admin`.
        unit_ids: as unidades de que **esta** conta é membro, em ordem estável.
        sees_every_unit: a conta enxerga todas as unidades do seu tenant sem
            membership (o dono); falso para conta sem tenant.
    """

    user_id: str
    tenant_id: str | None
    unit_ids: tuple[str, ...]
    sees_every_unit: bool


class IdentityFacade:
    """As seis operações que um consumidor de identity pode pedir."""

    def __init__(  # noqa: PLR0913 — um use case por operação; a fachada só delega
        self,
        provision_account: ProvisionAccountUseCase,
        send_invitation: SendInvitationUseCase,
        revoke_all_sessions: RevokeAllSessionsUseCase,
        get_account_role: GetAccountRoleUseCase,
        find_account_by_email: FindAccountByEmailUseCase,
        get_login_emails: GetLoginEmailsUseCase,
    ) -> None:
        self._provision_account = provision_account
        self._send_invitation = send_invitation
        self._revoke_all_sessions = revoke_all_sessions
        self._get_account_role = get_account_role
        self._find_account_by_email = find_account_by_email
        self._get_login_emails = get_login_emails

    def provision_account(  # noqa: PLR0913 — os insumos da conta, todos nomeados
        self,
        *,
        email: str,
        role: str,
        tenant_id: str,
        unit_ids: Sequence[str],
        handed_over: bool,
        name: str | None = None,
    ) -> ProvisionedAccount:
        """Cria a conta pendente e devolve o link.

        `name` é o do cadastro de quem pede, copiado. O que a conta não aceita (longo demais, por
        exemplo) não impede o login: ela nasce sem nome (ADR 0.0.0039).

        Raises:
            InvalidRoleError: `role` desconhecido.
            RoleNotProvisionableError: `role` válido, mas fora de
                `PROVISIONABLE_ROLES` (hoje só `employee`) — a fachada cria contas
                sem autorizar e só serve o login de funcionário (ADR 2.7.0001
                §Decision 5). Checado primeiro, antes do e-mail e de qualquer
                porta; o conjunto é o do use case, uma cópia só (issue #234).
            InvalidEmailError: `email` malformado (inclusive byte NUL).
            EmailAlreadyRegisteredError: e-mail já usado em qualquer tenant.
            RestaurantNotFoundError, UnitNotFoundError, CrossTenantError,
            PlatformAdminMembershipError: como no use case — sem tradução.
        """
        papel = Role.from_string(role)
        if papel not in PROVISIONABLE_ROLES:
            raise RoleNotProvisionableError(role)

        result = self._provision_account.execute(
            ProvisionAccountCommand(
                email=Email(email),
                role=papel,
                tenant_id=RestaurantId(tenant_id),
                unit_ids=tuple(UnitId(unit_id) for unit_id in unit_ids),
                handed_over=handed_over,
                name=_copied_name(name),
            )
        )
        return ProvisionedAccount(user_id=result.user.id, setup_link=result.setup_link)

    def send_invitation(self, *, user_id: str, email: str, setup_link: str) -> None:
        """Envia o convite com o link já emitido.

        `user_id` é a conta que o link ativa — o que `provision_account` devolveu
        para este `email`. É o único dado do convite que vai ao log se o envio
        falhar (issue #175).

        Raises:
            InvitationNotSentError: o `EmailSender` falhou — trocada pelo use
                case, sem cadeia até a falha original (issue #175). Sobe sem
                tradução, como as demais; quem a responde é o handler de
                identity (status 500, corpo constante).
        """
        self._send_invitation.execute(
            SendInvitationCommand(
                user_id=UserId(user_id), email=Email(email), setup_link=setup_link
            )
        )

    def revoke_all_sessions(self, user_id: str) -> None:
        """Corta todas as sessões vivas do usuário; id desconhecido não levanta."""
        self._revoke_all_sessions.execute(RevokeAllSessionsCommand(user_id=UserId(user_id)))

    def account_role(self, user_id: str) -> str | None:
        """O papel da conta em texto (`Role.value`), ou `None` se ela não existe.

        Só leitura (Stage 3.8, ADR 3.8.0001 §3). Devolve o **valor** do papel,
        não o `Role`: o consumidor não nomeia tipos de identity (propriedade 1).
        A falha do repositório sobe como é (propriedade 2).
        """
        result = self._get_account_role.execute(GetAccountRoleCommand(user_id=UserId(user_id)))
        return None if result is None else result.role.value

    def find_account_by_email(self, email: str) -> AccountSummary | None:
        """A conta do e-mail — id, tenant, unidades e alcance —, ou `None`.

        Só leitura (Stage 3.10, ADR 3.10.0002 §2). E-mail em qualquer tenant: a
        decisão de vincular, inclusive a recusa uniforme de conta alheia, é do
        consumidor. Sem papel na resposta (propriedade 1).

        Raises:
            InvalidEmailError: `email` malformado (inclusive byte NUL) — sem
                tradução (propriedade 2).
        """
        result = self._find_account_by_email.execute(FindAccountByEmailCommand(email=Email(email)))
        if result is None:
            return None
        return AccountSummary(
            user_id=result.user_id,
            tenant_id=result.tenant_id,
            unit_ids=tuple(result.unit_ids),
            sees_every_unit=result.sees_every_unit,
        )

    def login_emails(self, *, tenant_id: str, user_ids: Iterable[str]) -> dict[str, str]:
        """`user_id` → e-mail de login, das contas do tenant entre as pedidas.

        Só leitura (issue #322, ADR 4.6.0001 §4). Conta desconhecida, de outro
        tenant ou sem tenant fica fora do mapa: a leitura não atravessa tenants.
        Devolve o texto normalizado do `Email` (propriedade 1). A falha do
        repositório sobe como é (propriedade 2); quem decide o que fazer com ela
        é o consumidor.
        """
        results = self._get_login_emails.execute(
            GetLoginEmailsCommand(
                tenant_id=RestaurantId(tenant_id),
                user_ids=frozenset(UserId(user_id) for user_id in user_ids),
            )
        )
        return {result.user_id: result.email.value for result in results}


@dataclass(frozen=True)
class AccessGrant:
    """O que a decisão de acesso concedeu — campos de `AuthorizedActor`, em texto.

    Attributes:
        role: o papel do ator (`Role.value`), para a mensagem de uma negação
            que o consumidor imponha por conta própria (L-AG3 de staff). Num ator de
            sistema, `system:<finalidade>`.
        actor_tenant_id: o tenant do **ator**, lido do banco; `None` para
            `platform_admin`. Não é o alvo pedido. Num ator de sistema, o restaurante a
            que a emissão o prendeu.
        scope_unit_id: a unidade alvo aprovada; `None` quando o pedido não
            nomeou unidade.
    """

    role: str
    actor_tenant_id: str | None
    scope_unit_id: str | None


class IdentityAccessFacade:
    """A decisão de acesso de identity, exposta a outro BC em primitivos (#47)."""

    def __init__(self, authorize_action: AuthorizeActionUseCase) -> None:
        self._authorize_action = authorize_action

    def authorize(
        self,
        principal: AccessPrincipal,
        permission: str,
        *,
        tenant_id: str | None,
        unit_id: str | None,
    ) -> AccessGrant:
        """Decide se `principal` pode exercer `permission` sobre o alvo, ou levanta.

        `tenant_id` e `unit_id` chegam **como o chamador os pediu** — `None` é
        "não declarei". A resolução do tenant omitido é do chamador, que é quem
        conhece o significado da omissão no seu contrato; a fachada não a faz
        para não decidir por ele.

        Raises:
            ActorNotIssuedError: `principal` não saiu de uma emissão de identity, ou foi
                alterado depois dela (issue #75). Antes de tudo.
            InvalidIdentifierError: `tenant_id` ou `unit_id` vazio, só com espaço ou com o
                byte NUL (issue #76), antes de qualquer repositório.
            ValueError: `permission` não é um nome do vocabulário de identity —
                defeito de programação do chamador, não decisão de acesso, e por
                isso não é mascarado como 403.
            InvalidAccessTokenError, UnitNotVisibleError: os dois oráculos
                fechados por `authorize_at_boundary`.
            PermissionDeniedError, TenantScopeRequiredError,
            TenantNotVisibleError, UnitScopeRequiredError: como no use case —
                sem tradução.
        """
        if not is_issued(principal):
            raise ActorNotIssuedError(principal)
        target_tenant = (
            RestaurantId(_identifier(tenant_id, "restaurante")) if tenant_id is not None else None
        )
        target_unit = UnitId(_identifier(unit_id, "unidade")) if unit_id is not None else None

        if principal.system_purpose is not None:
            self._authorize_action.authorize_system(
                AuthorizeSystemActionCommand(
                    purpose=SystemPurpose(principal.system_purpose),
                    actor_tenant_id=(
                        RestaurantId(principal.tenant_id)
                        if principal.tenant_id is not None
                        else None
                    ),
                    permission=Permission(permission),
                    tenant_id=target_tenant,
                    unit_id=target_unit,
                )
            )
            return AccessGrant(
                role=principal.user_id,
                actor_tenant_id=principal.tenant_id,
                scope_unit_id=target_unit,
            )

        authorized = authorize_at_boundary(
            self._authorize_action,
            AuthorizeActionCommand(
                actor_id=UserId(principal.user_id),
                permission=Permission(permission),
                tenant_id=target_tenant,
                unit_id=target_unit,
                acting_tenant_id=(
                    RestaurantId(principal.acting_tenant_id)
                    if principal.acting_tenant_id is not None
                    else None
                ),
            ),
        )
        return AccessGrant(
            role=authorized.role.value,
            actor_tenant_id=authorized.actor_tenant_id,
            scope_unit_id=authorized.scope_unit_id,
        )


class IdentitySystemActorFacade:
    """Emite o ator de sistema de um comando fora do HTTP (issue #75, ADR 0.0.0037).

    O comando o põe no `actor` do command, como a rota faz com o do guard, e o `AccessGuard` do
    BC o autoriza sem saber a diferença. Um ator por restaurante e por execução: a existência do
    restaurante é conferida na emissão, não a cada uso.
    """

    def __init__(self, issue_system_actor: IssueSystemActorUseCase) -> None:
        self._issue_system_actor = issue_system_actor

    def issue(self, purpose: str, *, tenant_id: str) -> AccessPrincipal:
        """O ator da finalidade `purpose`, preso ao restaurante `tenant_id`.

        Raises:
            ValueError: `purpose` fora de `SystemPurpose` — defeito de programação do comando,
                como a permissão desconhecida em `IdentityAccessFacade.authorize`.
            InvalidIdentifierError: `tenant_id` vazio, só com espaço ou com o byte NUL.
            RestaurantNotFoundError: o restaurante não existe.
        """
        return self._issue_system_actor.execute(
            IssueSystemActorCommand(
                purpose=SystemPurpose(purpose),
                tenant_id=RestaurantId(_identifier(tenant_id, "restaurante")),
            )
        )


class IdentityUnitFacade:
    """O que outro BC pode ler de uma unidade, em primitivos (issue #198)."""

    def __init__(self, get_unit_timezone: GetUnitTimezoneUseCase) -> None:
        self._get_unit_timezone = get_unit_timezone

    def timezone(self, *, tenant_id: str, unit_id: str) -> str | None:
        """A chave IANA do fuso da unidade, ou `None` se ela não existe no tenant.

        Só leitura (ADR 4.1.0005). Unidade de outro tenant é `None`, como a
        inexistente: a fachada não autoriza, mas a leitura não atravessa tenants.
        Devolve a chave, não um `ZoneInfo`: a conversão de horário de parede em
        instante é do consumidor (ADR 4.1.0005 §Decision 3), e é ele quem trata
        a chave que a base dele não carregar: a chave foi conferida na criação da
        unidade, não nesta leitura. A falha do repositório sobe como é.
        """
        result = self._get_unit_timezone.execute(
            GetUnitTimezoneCommand(tenant_id=RestaurantId(tenant_id), unit_id=UnitId(unit_id))
        )
        return None if result is None else result.timezone


@dataclass(frozen=True)
class VisibleUnit:
    """Uma unidade que o ator enxerga, em primitivos (Stage 8.2)."""

    unit_id: str
    name: str
    timezone: str


class IdentityVisibleUnitsFacade:
    """As unidades do restaurante que o ator enxerga (Stage 8.2, ADR 8.2.0001)."""

    def __init__(self, get_my_account: GetMyAccountUseCase) -> None:
        self._get_my_account = get_my_account

    def visible_units(self, principal: AccessPrincipal) -> tuple[VisibleUnit, ...]:
        """Todas para o dono, as dos vínculos para os demais, por nome e id.

        Raises:
            ActorNotIssuedError: `principal` não saiu de uma emissão de identity.
            InvalidAccessTokenError: a conta não existe mais ou está desativada. Vale para o ator
                de sistema, que não é conta.
            TenantNotVisibleError: o restaurante do ator não é o da conta gravada.
        """
        if not is_issued(principal):
            raise ActorNotIssuedError(principal)
        tenant, acting = principal.tenant_id, principal.acting_tenant_id
        account = self._get_my_account.execute(
            GetMyAccountCommand(
                actor_id=UserId(principal.user_id),
                token_tenant_id=RestaurantId(tenant) if tenant is not None else None,
                acting_tenant_id=RestaurantId(acting) if acting is not None else None,
            )
        )
        return tuple(
            VisibleUnit(unit_id=unit.id, name=unit.name, timezone=unit.timezone)
            for unit in account.units
        )


@dataclass(frozen=True)
class RestaurantSize:
    """Um restaurante e quantas unidades ele tem, em primitivos (Stage 13.2)."""

    restaurant_id: str
    name: str
    unit_count: int


class IdentityRestaurantFacade:
    """O que billing lê dos restaurantes, em primitivos (Stage 13.2, ADR 13.2.0001)."""

    def __init__(self, read_directory: ReadRestaurantDirectoryUseCase) -> None:
        self._read_directory = read_directory

    def restaurant(self, restaurant_id: str) -> RestaurantSize | None:
        """O restaurante, ou `None` se ele não existe."""
        found = self._read(RestaurantId(restaurant_id))
        return found[0] if found else None

    def restaurants(self) -> tuple[RestaurantSize, ...]:
        """Todos os restaurantes da plataforma, sem ordem prometida."""
        return self._read(None)

    def _read(self, restaurant_id: RestaurantId | None) -> tuple[RestaurantSize, ...]:
        results = self._read_directory.execute(ReadRestaurantDirectoryCommand(restaurant_id))
        return tuple(
            RestaurantSize(restaurant_id=result.id, name=result.name, unit_count=result.unit_count)
            for result in results
        )


def _copied_name(raw: str | None) -> PersonName | None:
    """O nome copiado de outro cadastro, ou `None` se a conta não o aceita."""
    return None if raw is None else PersonName.if_valid(raw)


def _identifier(raw: str, entity: str) -> str:
    """O identificador como veio, ou a recusa — os três casos do ADR 3.6.0002, sem reescrever.

    A borda HTTP de cada BC já os recusa; aqui a regra vale para o driver que não passa por ela.
    """
    if not raw.strip() or "\x00" in raw:
        raise InvalidIdentifierError(entity)
    return raw


@dataclass(frozen=True)
class SignupEmail:
    """O e-mail de um cadastro, normalizado, e se ele já tem conta (Stage 13.5)."""

    address: str
    registered: bool


class IdentitySignupFacade:
    """O que o cadastro público pede a identity, em primitivos (Stage 13.5, ADR 13.5.0001)."""

    def __init__(
        self, check_email: CheckEmailRegisteredUseCase, open_restaurant: OpenRestaurantUseCase
    ) -> None:
        self._check_email = check_email
        self._open_restaurant = open_restaurant

    def email(self, raw: str) -> SignupEmail:
        """O e-mail normalizado e se já tem conta, pendente e desativada inclusive.

        Raises:
            InvalidEmailError: `raw` malformado (inclusive byte NUL), antes da consulta.
        """
        email = Email(raw)
        return SignupEmail(
            address=email.value,
            registered=self._check_email.execute(CheckEmailRegisteredCommand(email=email)),
        )

    def open_restaurant(
        self, *, restaurant_id: str, name: str, owner_email: str, owner_name: str | None = None
    ) -> str:
        """Cria o restaurante e o dono pendente, e devolve o link em que ele define a senha.

        `owner_name` segue a regra de `IdentityFacade.provision_account`: o que a conta não aceita
        não impede a confirmação do cadastro.

        Raises:
            RestaurantAlreadyExistsError: o id já é de um restaurante.
            EmailAlreadyRegisteredError: o e-mail já tem conta.
            InvalidEmailError, InvalidNameError: como no use case, sem tradução.
        """
        result = self._open_restaurant.execute(
            OpenRestaurantCommand(
                restaurant_id=RestaurantId(restaurant_id),
                name=name,
                owner_email=Email(owner_email),
                owner_name=_copied_name(owner_name),
            )
        )
        return result.setup_link


class IdentityModuleFacade:
    """Se um módulo do produto está ligado num restaurante (Stage 11.4, ADR 11.4.0001)."""

    def __init__(self, read_module_settings: ReadModuleSettingsUseCase) -> None:
        self._read_module_settings = read_module_settings

    def is_enabled(self, *, tenant_id: str, module: str) -> bool:
        """A escolha vigente do restaurante; quem nunca gravou recebe o default do módulo.

        Raises:
            ValueError: `module` não é um módulo do produto — defeito de quem chama.
        """
        wanted = ProductModule(module)
        result = self._read_module_settings.execute(
            ReadModuleSettingsCommand(tenant_id=RestaurantId(tenant_id))
        )
        return wanted in result.settings.enabled


@dataclass(frozen=True)
class UnitAudience:
    """O nome da unidade e `user_id` → e-mail, em primitivos (Stage 9.7)."""

    unit_name: str
    emails: dict[str, str]


class IdentityAudienceFacade:
    """Para quem vai o aviso de uma unidade, em primitivos (Stage 9.7, ADR 9.7.0001 §4)."""

    def __init__(self, read_audience: ReadUnitAudienceUseCase) -> None:
        self._read_audience = read_audience

    def unit_audience(
        self, *, tenant_id: str, unit_id: str, permission: str, user_ids: Iterable[str]
    ) -> UnitAudience | None:
        """As contas ativas, entre as pedidas, que exercem `permission` na unidade.

        Unidade inexistente ou de outro tenant é `None`. A falha do repositório sobe como é.

        Raises:
            ValueError: `permission` não é do vocabulário de identity — defeito do chamador.
        """
        result = self._read_audience.execute(
            ReadUnitAudienceCommand(
                tenant_id=RestaurantId(tenant_id),
                unit_id=UnitId(unit_id),
                permission=Permission(permission),
                user_ids=frozenset(UserId(user_id) for user_id in user_ids),
            )
        )
        if result is None:
            return None
        return UnitAudience(
            unit_name=result.unit_name,
            emails={user_id: email.value for user_id, email in result.emails.items()},
        )


class IdentityAccountNameFacade:
    """O nome de quem lançou, em primitivos (issue #437, ADR 0.0.0039)."""

    def __init__(self, read_names: ReadAccountNamesUseCase) -> None:
        self._read_names = read_names

    def account_names(self, *, tenant_id: str, user_ids: Iterable[str]) -> dict[str, str]:
        """`user_id` → nome, só das contas do restaurante que têm nome.

        A conta desativada entra. A falha do repositório sobe como é.
        """
        result = self._read_names.execute(
            ReadAccountNamesCommand(
                tenant_id=RestaurantId(tenant_id),
                user_ids=frozenset(UserId(user_id) for user_id in user_ids),
            )
        )
        return {user_id: name.value for user_id, name in result.names.items()}
