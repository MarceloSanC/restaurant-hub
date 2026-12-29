"""Commands — a entrada de cada use case do BC identity.

São DTOs `frozen`: o use case recebe dado, não entidade.

**O ator viaja no command** dos use cases que agem em nome dele (Stage 2.7, ADR
2.7.0001 §Decision 1): `actor_id: UserId`, primeiro campo, sem default — quem não o
informa não forma o command. É identificador, não credencial, e por isso mantém o
`repr`. Value objects imutáveis
do domínio (`Email`, `Role`, `Permission`) trafegam aqui por licença explícita do
LAYOUT §7 — são valores puros, indistinguíveis de primitivos para o consumidor.
Entidades, não.

A conversão de texto cru para VO (`Role.from_string`, `Email(...)`) é do adapter
que recebe a requisição (Stage 2.4): quando ela falha, o erro já é de domínio e
vira 4xx, em vez de estourar dentro do use case.
"""

from collections.abc import Sequence
from dataclasses import dataclass, field

from restaurant_hub.features.identity.application.dtos.identifiers import SessionId
from restaurant_hub.features.identity.domain.entities.unit import DEFAULT_TIMEZONE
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
from restaurant_hub.features.identity.domain.value_objects.system_purpose import SystemPurpose


@dataclass(frozen=True)
class ProvisionRestaurantCommand:
    """Provisionamento de um tenant: o restaurante **e** o seu primeiro `owner`.

    Sem campo de papel: o papel é `Role.OWNER`, fixado no use case — é o que
    sustenta "nenhuma rota emite `platform_admin`" para este caminho (ADR
    0.0.0014 §3, ADR 2.4.0003 §2b). Sem `tenant_id`: o tenant do dono é o
    restaurante que nasce junto com ele.

    **Sem senha** (ADR 0.0.0018): o dono nasce como conta pendente e define a
    própria senha pelo link do convite — a plataforma não escolhe, não conhece e
    não transporta a credencial dele.

    Attributes:
        actor_id: quem provisiona — o ator que o use case autoriza antes de
            qualquer outra instrução (Stage 2.7, ADR 2.7.0001).
        name: nome do restaurante.
        owner_email: e-mail de login do dono, para onde vai o convite; a
            unicidade é global.
    """

    actor_id: UserId
    name: str
    owner_email: Email
    acting_tenant_id: RestaurantId | None = None
    owner_name: PersonName | None = None


@dataclass(frozen=True)
class CreateUnitCommand:
    """Criação de uma unidade sob um restaurante existente.

    `actor_id` é quem cria — o ator que o use case autoriza (Stage 2.7).
    `timezone` é a chave IANA do fuso da unidade (issue #198, ADR 4.1.0005); quem
    não a informa fica com o default do domínio. A validação é da entidade.
    """

    actor_id: UserId
    restaurant_id: RestaurantId
    name: str
    timezone: str = DEFAULT_TIMEZONE
    acting_tenant_id: RestaurantId | None = None


@dataclass(frozen=True)
class UpdateUnitCommand:
    """Alteração do nome e do fuso de uma unidade já criada (issues #236 e #451).

    `actor_id` é quem altera — o ator que o use case autoriza. O endereço é o par
    (`restaurant_id`, `unit_id`), os dois do path; `name` e `timezone` ausentes (`None`)
    mantêm o gravado. A validação é da entidade.
    """

    actor_id: UserId
    restaurant_id: RestaurantId
    unit_id: UnitId
    name: str | None = None
    timezone: str | None = None
    acting_tenant_id: RestaurantId | None = None


@dataclass(frozen=True)
class CreateUserCommand:
    """Criação de uma conta de acesso.

    Attributes:
        actor_id: quem cria — o ator que o use case autoriza (Stage 2.7).
        email: e-mail de login; a unicidade é global, não por tenant.
        new_password: a senha, já na regra de `NewPassword` — só atravessa o `PasswordHasher`, nunca
            é persistida nem devolvida.
        role: papel fixo de acesso.
        tenant_id: restaurante do usuário; `None` apenas para `platform_admin`.
        unit_ids: unidades a que o usuário fica vinculado (visibilidade).
            Duplicatas são deduplicadas pelo use case.
        name: o nome da pessoa, opcional (issue #437, ADR 0.0.0039).
    """

    actor_id: UserId
    email: Email
    # `repr=False` pelo mesmo motivo dos commands de sessão e de
    # `UserCredentials.password_hash`: o `SecretStr` do schema morre no boundary,
    # em `get_secret_value()`. Deste ponto em diante é a senha em claro que
    # atravessa o use case, e ela fica nos locals do frame que levanta
    # `EmailAlreadyRegisteredError` — justamente o frame que alguém inspeciona.
    # Senha é pior que refresh token: o humano a reusa em outros sistemas.
    new_password: NewPassword = field(repr=False)
    role: Role
    tenant_id: RestaurantId | None
    unit_ids: Sequence[UnitId] = ()
    acting_tenant_id: RestaurantId | None = None
    name: PersonName | None = None


@dataclass(frozen=True)
class ListUsersCommand:
    """As contas do restaurante do ator (issue #328, ADR 0.0.0035).

    `tenant_id` vem do token, nunca do pedido (ADR 0.0.0005).
    """

    actor_id: UserId
    tenant_id: RestaurantId | None
    acting_tenant_id: RestaurantId | None = None


@dataclass(frozen=True)
class UpdateUserAccessCommand:
    """Edição do papel e das unidades de uma conta (issue #328, ADR 0.0.0035).

    Attributes:
        actor_id: quem edita — o ator que o use case autoriza.
        tenant_id: o restaurante do ator, vindo do token; a conta alvo tem de ser dele.
        user_id: a conta alvo.
        role: o papel novo; `None` mantém o gravado.
        unit_ids: **todas** as unidades da conta depois da edição (substitui, não
            acrescenta); `None` mantém as gravadas, `()` tira todas.
    """

    actor_id: UserId
    tenant_id: RestaurantId | None
    user_id: UserId
    role: Role | None = None
    unit_ids: Sequence[UnitId] | None = None
    acting_tenant_id: RestaurantId | None = None


@dataclass(frozen=True)
class ChangeAccountStatusCommand:
    """Desativar ou reativar uma conta (issue #259, ADR 0.0.0036).

    Attributes:
        actor_id: quem pede — o ator que o use case autoriza.
        tenant_id: o restaurante do ator, vindo do token; a conta alvo tem de ser dele.
        user_id: a conta alvo.
        active: `False` desativa, `True` reativa.
    """

    actor_id: UserId
    tenant_id: RestaurantId | None
    user_id: UserId
    active: bool
    acting_tenant_id: RestaurantId | None = None


@dataclass(frozen=True)
class AuthenticateUserCommand:
    """Tentativa de login por e-mail e senha.

    `origin` é o endereço de rede de quem tenta, para o limite de tentativas (ADR 0.0.0038). A
    senha é texto livre: a regra de `NewPassword` vale para quem cria, não para quem entra.
    """

    email: Email
    # `repr=False` — ver `CreateUserCommand`. Aqui o frame em risco é o que
    # levanta `InvalidCredentialsError`, que é o mais inspecionado do sistema.
    plain_password: str = field(repr=False)
    origin: str


@dataclass(frozen=True)
class RefreshSessionCommand:
    """Pedido de rotação: troca um refresh token por um par novo.

    Carrega o **valor** do token, não o fingerprint: derivá-lo é papel do
    `TokenIssuer`, e exigir que o chamador o derivasse espalharia criptografia
    para fora do port.
    """

    # `repr=False` pelo mesmo motivo que `UserCredentials.password_hash` (2.3):
    # o repr default de uma dataclass imprime o campo inteiro em qualquer
    # traceback com `--showlocals`, captura de locals do Sentry ou log de debug.
    # Aqui pesa mais que lá — um refresh token é credencial bearer VIVA, não um
    # hash. O `SecretStr` do schema morre no boundary; este command atravessa o
    # use case e está nos locals do frame que levanta `RefreshTokenReuseError`,
    # que é justamente o frame que alguém vai querer inspecionar.
    refresh_token: str = field(repr=False)


@dataclass(frozen=True)
class RevokeSessionCommand:
    """Logout: revoga a sessão do refresh token apresentado.

    A autoridade da operação é a **posse** do token — não exige access token.
    """

    refresh_token: str = field(repr=False)


@dataclass(frozen=True)
class AuthorizeActionCommand:
    """Pedido de autorização de uma ação.

    `tenant_id` e `unit_id` descrevem o **alvo** da ação, não o ator. Ambos são
    opcionais no tipo, mas não na regra: o use case exige `tenant_id` de quem
    pertence a um tenant, e `unit_id` de quem é escopado por unidade — omitir não
    é caminho de escalada (concept §5.6).

    `acting_tenant_id` é o restaurante em que um `platform_admin` age como dono
    (sessão de acesso, ADR 0.0.0029), copiado do token verificado; `None` numa sessão
    normal. Vai à autorização, que só o aceita se a conta do ator ainda for admin.
    """

    actor_id: UserId
    permission: Permission
    tenant_id: RestaurantId | None = None
    unit_id: UnitId | None = None
    acting_tenant_id: RestaurantId | None = None


@dataclass(frozen=True)
class AuthorizeSystemActionCommand:
    """Pedido de autorização de uma ação de um **ator de sistema** (ADR 0.0.0037).

    Command próprio, e não campos a mais em `AuthorizeActionCommand`: o ator não tem conta,
    papel nem vínculo, e os use cases de identity, que montam aquele, não o aceitam.

    `actor_tenant_id` é o restaurante a que o ator está preso; `tenant_id` e `unit_id` são o
    alvo, com a mesma regra de lá: opcionais no tipo, exigidos na decisão.
    """

    purpose: SystemPurpose
    actor_tenant_id: RestaurantId | None
    permission: Permission
    tenant_id: RestaurantId | None = None
    unit_id: UnitId | None = None


@dataclass(frozen=True)
class IssueSystemActorCommand:
    """O ator de sistema de uma finalidade para um restaurante (ADR 0.0.0037)."""

    purpose: SystemPurpose
    tenant_id: RestaurantId


@dataclass(frozen=True)
class StartImpersonationCommand:
    """O `platform_admin` pede uma sessão que age como dono de um restaurante.

    Issue #282, ADR 0.0.0029. `restaurant_id` é o **recurso** pedido (vem do corpo e
    é resolvido contra o banco, 404 se não existe); o ator e o `acting_tenant_id` vêm
    do token verificado. Uma sessão que já é de acesso não emite outra.

    `source_session_id` é a sessão do token de onde o pedido sai (`sid`): o acesso só
    nasce de uma sessão de admin ainda viva, e não dura mais do que ela.
    """

    actor_id: UserId
    restaurant_id: RestaurantId
    source_session_id: SessionId
    acting_tenant_id: RestaurantId | None = None


@dataclass(frozen=True)
class ListPlatformRestaurantsCommand:
    """O diretório de restaurantes do `platform_admin` (issue #282, ADR 0.0.0029)."""

    actor_id: UserId
    acting_tenant_id: RestaurantId | None = None


@dataclass(frozen=True)
class GetMyAccountCommand:
    """Leitura da própria conta pelo login autenticado (issue #258, ADR 0.0.0026).

    Os dois campos vêm do **token verificado**, nunca do pedido (ADR 0.0.0005): o
    sujeito e o tenant que o token alega. Não há alvo além do próprio ator — é por
    isso que o use case não autoriza (exclusão nomeada do ADR 0.0.0020) e que só a
    rota de identity o constrói (guarda de alcance em `test_use_cases_authorize.py`).
    """

    actor_id: UserId
    token_tenant_id: RestaurantId | None
    acting_tenant_id: RestaurantId | None = None


@dataclass(frozen=True)
class ChangeMyNameCommand:
    """Troca do próprio nome (issue #437, ADR 0.0.0039).

    O sujeito e o tenant vêm do token verificado, como em `GetMyAccountCommand`, e pela mesma
    razão o use case não autoriza. `name` nulo apaga o nome.
    """

    actor_id: UserId
    token_tenant_id: RestaurantId | None
    name: PersonName | None
    acting_tenant_id: RestaurantId | None = None


@dataclass(frozen=True)
class GetAccountRoleCommand:
    """Consulta do papel de uma conta (Stage 3.8, ADR 3.8.0001 §3).

    Consulta com nome de command pelo mesmo motivo de `AuthorizeActionCommand`:
    a entrada de todo use case de identity é um command. Quem pergunta é a
    fachada, a serviço do desligamento em staff, que precisa saber se o login
    vinculado é de funcionário antes de revogar as sessões dele.
    """

    user_id: UserId


@dataclass(frozen=True)
class GetUnitTimezoneCommand:
    """Consulta do fuso de uma unidade (issue #198, ADR 4.1.0005).

    O endereço é o par (tenant, unidade): unidade de outro tenant responde como
    inexistente. Quem pergunta é a fachada, a serviço do BC que converte horário
    de parede em instante.
    """

    tenant_id: RestaurantId
    unit_id: UnitId


@dataclass(frozen=True)
class ReadRestaurantDirectoryCommand:
    """Consulta de nome e número de unidades (Stage 13.2, ADR 13.2.0001).

    Attributes:
        restaurant_id: o restaurante; `None` pede todos.
    """

    restaurant_id: RestaurantId | None


@dataclass(frozen=True)
class CheckEmailRegisteredCommand:
    """Pergunta se o e-mail já tem conta (Stage 13.5, ADR 13.5.0002)."""

    email: Email


@dataclass(frozen=True)
class OpenRestaurantCommand:
    """Abre o restaurante de um cadastro público confirmado (Stage 13.5, ADR 13.5.0001).

    Attributes:
        restaurant_id: o id que o restaurante terá; billing já gravou o teste com ele.
        name: o nome do restaurante.
        owner_email: o e-mail do dono, já confirmado.
        owner_name: o nome que o dono deu no cadastro.
    """

    restaurant_id: RestaurantId
    name: str
    owner_email: Email
    owner_name: PersonName | None = None


@dataclass(frozen=True)
class GetLoginEmailsCommand:
    """Consulta do e-mail de login de um lote de contas (issue #322, ADR 4.6.0001 §4).

    O endereço é o tenant mais os ids: conta de outro tenant, ou sem tenant
    (`platform_admin`), responde como inexistente, como em `GetUnitTimezoneCommand`.
    Quem pergunta é a fachada, a serviço do aviso de publicação da escala, que
    conhece os logins pelo vínculo do registro de staff (`StaffMember.user_id`).
    """

    tenant_id: RestaurantId
    user_ids: frozenset[UserId]


@dataclass(frozen=True)
class FindAccountByEmailCommand:
    """Consulta de uma conta pelo e-mail (Stage 3.10, ADR 3.10.0002 §2).

    Quem pergunta é a fachada, a serviço de staff, que vincula a um registro de
    funcionário uma conta que já existe — nomeada pelo e-mail, como em R17.
    """

    email: Email


@dataclass(frozen=True)
class InviteUserCommand:
    """Convite de uma pessoa que ainda não tem conta.

    É o irmão de `CreateUserCommand` sem o campo mais perigoso: **não há senha**.
    Quem convida não escolhe, não conhece e não transporta a credencial de quem é
    convidado — o convidado a define pelo link que recebe por e-mail.

    Attributes:
        actor_id: quem convida — o ator que o use case autoriza (Stage 2.7).
        email: e-mail de login e destino do convite; unicidade global.
        role: papel fixo de acesso do convidado.
        tenant_id: restaurante do convidado; vem do **ator**, nunca do corpo da
            requisição (concept §5 regra 12).
        unit_ids: unidades a que o convidado fica vinculado.
        name: o nome do convidado, opcional.
    """

    actor_id: UserId
    email: Email
    role: Role
    tenant_id: RestaurantId | None
    unit_ids: Sequence[UnitId] = ()
    acting_tenant_id: RestaurantId | None = None
    name: PersonName | None = None


@dataclass(frozen=True)
class InviteOwnerCommand:
    """Convite do `owner` de um restaurante existente, pela plataforma (Stage 2.7).

    Sem `role`: o papel é o literal `Role.OWNER`, dentro do use case (ADR 0.0.0018
    §Decision 3). Sem `unit_ids`: o dono enxerga o restaurante inteiro.

    Attributes:
        actor_id: quem convida — o ator que o use case autoriza (`manage_platform`).
        email: e-mail de login do dono e destino do convite; unicidade global.
        tenant_id: o restaurante do dono — vem do **path**, não do ator, que é
            `platform_admin` e não tem tenant (concept 2.4 §5 regra 3).
    """

    actor_id: UserId
    email: Email
    tenant_id: RestaurantId
    acting_tenant_id: RestaurantId | None = None
    name: PersonName | None = None


@dataclass(frozen=True)
class CorrectOwnerEmailCommand:
    """Correção do e-mail de um dono que ainda não definiu a senha (issue #451, ADR 0.0.0040).

    Attributes:
        actor_id: quem corrige — o ator que o use case autoriza (`manage_platform`).
        restaurant_id: o restaurante do dono, vindo do path.
        user_id: a conta do dono, vinda do path.
        email: o endereço certo. Igual ao gravado, reenvia o convite.
    """

    actor_id: UserId
    restaurant_id: RestaurantId
    user_id: UserId
    email: Email
    acting_tenant_id: RestaurantId | None = None


@dataclass(frozen=True)
class ReissueSetupLinkCommand:
    """Outro link de definição de senha para uma conta pendente (issue #451, ADR 0.0.0040).

    Attributes:
        actor_id: quem pede — o ator que o use case autoriza.
        tenant_id: o restaurante do ator, vindo do token; a conta alvo tem de ser dele.
        user_id: a conta que ainda não definiu a senha.
    """

    actor_id: UserId
    tenant_id: RestaurantId | None
    user_id: UserId
    acting_tenant_id: RestaurantId | None = None


@dataclass(frozen=True)
class SetPasswordWithTokenCommand:
    """Redenção de um token de setup: define a senha da conta.

    **Não carrega `user_id`, e a ausência é a defesa** (concept §5 regra 10). O
    usuário alvo sai de `PasswordSetupToken.user_id`, isto é, do registro que o
    servidor gravou ao emitir o token. Se o campo existisse, alguém acabaria por
    lê-lo — e quem tivesse um token legítimo da própria conta definiria a senha de
    qualquer outra. É a mesma disciplina do `CreateUserRequest` sem `tenant_id`.
    """

    # `repr=False` nos dois: um é credencial bearer viva, o outro é senha em
    # claro. Ambos ficam nos locals do frame que levanta `InvalidSetupTokenError`,
    # que é justamente o frame que alguém inspeciona.
    token: str = field(repr=False)
    new_password: NewPassword = field(repr=False)


@dataclass(frozen=True)
class ProvisionAccountCommand:
    """Provisionamento de uma conta pendente, sem envio (Stage 3.5).

    É `InviteUserCommand` mais a decisão que o convite não precisava tomar: por
    onde o link vai. Quem chama é a fachada de identity a serviço do gateway de
    staff, e o e-mail/`role` já chegam como VO — a conversão de primitivo é da
    fachada, como a do adapter HTTP é dos outros commands.

    Attributes:
        email: e-mail de login da conta; unicidade global.
        role: papel fixo de acesso.
        tenant_id: restaurante da conta; `None` apenas para `platform_admin`.
        unit_ids: unidades a que a conta fica vinculada.
        handed_over: `True` quando o link vai ser entregue em mãos (canal
            `link`) — o token ganha o prazo de `handover_ttl`, mais longo que o
            do e-mail. Sem default: quem provisiona decide o canal.
        name: o nome da pessoa, copiado do cadastro de quem provisiona.
    """

    email: Email
    role: Role
    tenant_id: RestaurantId | None
    unit_ids: Sequence[UnitId]
    handed_over: bool
    name: PersonName | None = None


@dataclass(frozen=True)
class SendInvitationCommand:
    """Envio do convite para um link já emitido (Stage 3.5).

    Attributes:
        user_id: a conta que o link ativa — o identificador **não secreto** que
            vai ao log se o envio falhar (issue #175). Destinatário e link não
            podem ir: a mensagem de um provedor pode ecoá-los.
        email: destinatário — o mesmo e-mail que é login da conta.
        setup_link: o link completo, com o valor do token. `repr=False` pelo
            mesmo motivo de `RefreshSessionCommand.refresh_token`: é credencial
            bearer viva nos locals do frame que levanta a falha do sender.
    """

    user_id: UserId
    email: Email
    setup_link: str = field(repr=False)


@dataclass(frozen=True)
class RevokeAllSessionsCommand:
    """Revogação de **todas** as sessões de um usuário (Stage 3.5, ADR 3.5.0003).

    Diferente de `RevokeSessionCommand`, a autoridade não é a posse de um token:
    é a identidade do alvo, e quem a exerce é o consumidor (o desligamento em
    staff), já autorizado antes de chegar aqui.
    """

    user_id: UserId


@dataclass(frozen=True)
class RequestPasswordResetCommand:
    """Pedido público de redefinição de senha.

    Carrega o e-mail e `origin`, o endereço de rede de quem pede, para o limite de
    tentativas (ADR 0.0.0038): a rota é pública e não autentica ninguém. O que o use
    case faz com um e-mail inexistente é **nada** — e devolver o mesmo que
    devolveria para um e-mail existente é o que impede a enumeração de contas
    (concept §5 regra 7).
    """

    email: Email
    origin: str


@dataclass(frozen=True)
class GetModuleSettingsCommand:
    """Os módulos ligados do restaurante do ator (Stage 13.6, ADR 13.6.0001).

    `tenant_id` vem do token, nunca do pedido (ADR 0.0.0005).
    """

    actor_id: UserId
    tenant_id: RestaurantId | None
    acting_tenant_id: RestaurantId | None = None


@dataclass(frozen=True)
class UpdateModuleSettingsCommand:
    """A escolha inteira de módulos do restaurante do ator (Stage 13.6, ADR 13.6.0001).

    Attributes:
        actor_id: quem edita — o ator que o use case autoriza.
        tenant_id: o restaurante do ator, vindo do token.
        settings: os módulos ligados depois da edição.
        expected_version: a versão que o editor leu; 0 quando o restaurante nunca gravou.
    """

    actor_id: UserId
    tenant_id: RestaurantId | None
    settings: ModuleSettings
    expected_version: int
    acting_tenant_id: RestaurantId | None = None


@dataclass(frozen=True)
class ReadModuleSettingsCommand:
    """Os módulos ligados de um restaurante, para outro BC (Stage 11.4, ADR 11.4.0001).

    Sem ator: quem pergunta é a fachada, a serviço de uma rota que não tem login. O restaurante
    vem de um dado gravado do consumidor (a mesa), nunca do pedido.
    """

    tenant_id: RestaurantId


@dataclass(frozen=True)
class ReadUnitAudienceCommand:
    """Quais das contas pedidas ainda alcançam a unidade (Stage 9.7, ADR 9.7.0001 §4).

    Quem pergunta é a fachada, a serviço do aviso de estoque. O endereço é o par (tenant,
    unidade), como em `GetUnitTimezoneCommand`.
    """

    tenant_id: RestaurantId
    unit_id: UnitId
    permission: Permission
    user_ids: frozenset[UserId]


@dataclass(frozen=True)
class ReadAccountNamesCommand:
    """O nome de quem lançou o que uma página mostra (issue #437, ADR 0.0.0039)."""

    tenant_id: RestaurantId
    user_ids: frozenset[UserId]
