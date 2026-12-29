"""Schemas Pydantic de request e response — o boundary HTTP do BC identity.

**Pydantic vive só aqui.** Os use cases recebem e devolvem dataclasses da camada
`application`; um schema nunca atravessa para dentro.

Quatro decisões deste módulo valem explicação, porque cada uma parece um detalhe e
nenhuma é:

**1. Credencial em request é `SecretStr`.** O `repr` de um `SecretStr` é
`**********`, então uma senha ou um refresh token não vazam por traceback com
`--showlocals`, captura de locals do Sentry ou log de debug do modelo. É a mesma
disciplina que `UserCredentials.password_hash` adotou na 2.3.

**2. Nenhum schema de resposta tem campo de senha, hash ou fingerprint.** Não é
só omissão: há teste que varre `model_fields` de **todo** schema `*Response`
contra uma lista negra, de modo que um schema novo entra na varredura sem ninguém
lembrar dele.

**3. `CreateUserRequest` não tem `tenant_id`, e a ausência é a defesa.** O tenant
do usuário criado vem do **ator** (concept §5 regra 3). Se o campo existisse,
alguém acabaria por lê-lo — e o corpo de um POST viraria vetor de escalada entre
tenants. Campos extras enviados pelo cliente são **ignorados** (default do
Pydantic v2, mantido de propósito): endurecer para `extra="forbid"` faria a
requisição maliciosa receber 422 em vez de ser silenciosamente desarmada, e o
teste que prova a defesa (CA13) deixaria de poder observá-la.

**4. Credencial em resposta é declarada no campo, e é a declaração que tira a
resposta do cache.** Os dois tokens de `TokenResponse` são `Credential`: a marca
`x-credential` no JSON Schema do campo faz o middleware de
`shared/infrastructure/http/credential_no_store.py` gravar `Cache-Control:
no-store` e `Pragma: no-cache` em toda resposta de login e de refresh (issue
#61). A chave vai por extenso porque adapter não importa `shared.infrastructure`
(LAYOUT §3); o teste deste schema a confere contra o detector de `shared`. Um
schema de resposta novo que carregue credencial usa o mesmo alias e nasce com os
cabeçalhos, qualquer que seja o seu nome.

A conversão de texto para value object (`Email`, `Role.from_string`) **não**
acontece aqui: fica no router, para que a falha seja erro de domínio — e caia no
mapa de status de `error_handlers.py` — em vez de virar um
`RequestValidationError` do FastAPI, que seguiria outro caminho.
"""

from datetime import datetime
from typing import Annotated, Self

from pydantic import BaseModel, Field, SecretStr, StrictBool, StrictInt, model_validator

from restaurant_hub.features.identity.application.dtos.account_status import AccountStatus
from restaurant_hub.features.identity.domain.entities.unit import DEFAULT_TIMEZONE
from restaurant_hub.features.identity.domain.value_objects.module_settings import ModuleSettings
from restaurant_hub.features.identity.domain.value_objects.new_password import (
    MAX_PASSWORD_LENGTH,
    MIN_PASSWORD_LENGTH,
)
from restaurant_hub.features.identity.domain.value_objects.person_name import (
    MAX_PERSON_NAME_LENGTH,
)
from restaurant_hub.shared.application.input_limits import (
    MAX_ID_LENGTH,
    MAX_LIST_ITEMS,
    MAX_SECRET_LENGTH,
    MAX_WORD_LENGTH,
)

# Campo de resposta que carrega credencial (nota 4 do módulo). A anotação do campo
# continua `str` — a marca vai para o `FieldInfo` e para o JSON Schema, não para o
# tipo.
Credential = Annotated[str, Field(json_schema_extra={"x-credential": True})]


# Identificador vindo do pedido que vai ao banco como veio: sem byte NUL, que o Postgres
# recusa em texto — o pedido malformado vira 422 aqui, não 500 lá.
RequestedId = Annotated[str, Field(pattern=r"^[^\x00]+$", max_length=MAX_ID_LENGTH)]

# Lista de identificadores, valor de um conjunto fechado e segredo apresentado, com os tetos comuns.
RequestedIds = Annotated[list[RequestedId], Field(max_length=MAX_LIST_ITEMS)]
Word = Annotated[str, Field(max_length=MAX_WORD_LENGTH)]
Secret = Annotated[SecretStr, Field(max_length=MAX_SECRET_LENGTH)]

# A senha que alguém escolhe. A regra é do domínio (`NewPassword`), que diz no 422 o que faltou;
# aqui ela só aparece no contrato, sem ser conferida.
ChosenPassword = Annotated[
    SecretStr,
    Field(description=f"De {MIN_PASSWORD_LENGTH} a {MAX_PASSWORD_LENGTH} caracteres quaisquer."),
]


# O nome que alguém dá a uma conta. A regra é do domínio (`PersonName`), como a da senha.
GivenName = Annotated[
    str | None,
    Field(description=f"O nome da pessoa, com até {MAX_PERSON_NAME_LENGTH} caracteres."),
]


class LoginRequest(BaseModel):
    """Credenciais de login."""

    email: str
    password: Secret


class RefreshRequest(BaseModel):
    """Pedido de rotação do par de tokens."""

    refresh_token: Secret


class LogoutRequest(BaseModel):
    """Pedido de encerramento da sessão do refresh token apresentado."""

    refresh_token: Secret


class TokenResponse(BaseModel):
    """Par de tokens emitido por login ou rotação.

    `refresh_token` é `str`, e não `SecretStr`, por necessidade: ele **é** a
    resposta ao cliente, e um `SecretStr` serializaria como `**********`. A
    proteção do valor, no caminho de volta, é o `SecretStr` do request. No
    caminho de ida, é a marca `Credential` dos dois tokens que impede a resposta
    de ficar em cache (nota 4 do módulo).
    """

    access_token: Credential
    refresh_token: Credential
    token_type: str = "bearer"
    access_token_expires_at: datetime
    refresh_token_expires_at: datetime


class CreateUnitRequest(BaseModel):
    """Criação de unidade sob um restaurante.

    Sem `restaurant_id`: o restaurante é o recurso pai, e vem do path.

    `timezone` é opcional (issue #198, ADR 4.1.0005): omitido, a unidade nasce
    no fuso default. Chave fora da base IANA é recusada pelo domínio
    (`InvalidTimezoneError`, 422), não aqui: uma regra, um lugar.
    """

    name: str
    timezone: Word = Field(
        default=DEFAULT_TIMEZONE,
        description="Chave IANA do fuso da unidade (ex.: America/Manaus).",
        examples=["America/Sao_Paulo"],
    )


class UpdateUnitRequest(BaseModel):
    """Alteração do nome e do fuso de uma unidade já criada (issues #236 e #451).

    Sem `restaurant_id` nem `unit_id`: os dois vêm do path. Só o que muda: campo ausente ou
    `null` mantém o gravado, e o corpo precisa trazer ao menos um dos dois. Nome inválido e
    chave fora da base IANA são recusados pelo domínio (422), como na criação.
    """

    name: str | None = Field(default=None, description="O novo nome da unidade.")
    timezone: Word | None = Field(
        default=None,
        description="Chave IANA do novo fuso da unidade (ex.: America/Manaus).",
        examples=["America/Manaus"],
    )

    @model_validator(mode="after")
    def _something_to_change(self) -> Self:
        if self.name is None and self.timezone is None:
            raise ValueError("informe name, timezone ou os dois")
        return self


class UnitResponse(BaseModel):
    """Unidade criada, ou como ficou depois de alterada."""

    id: str
    restaurant_id: str
    name: str
    timezone: str


class MyRestaurantResponse(BaseModel):
    """O restaurante da conta autenticada (issue #258)."""

    id: str
    name: str


class MyUnitResponse(BaseModel):
    """Uma unidade que a conta autenticada enxerga (issue #258).

    Sem `restaurant_id`: é sempre o de `restaurant`, na mesma resposta.
    """

    id: str
    name: str
    timezone: str


class ImpersonatorResponse(BaseModel):
    """O `platform_admin` que age como dono numa sessão de acesso (ADR 0.0.0029)."""

    user_id: str
    email: str


class MeResponse(BaseModel):
    """A conta autenticada, o restaurante e as unidades que ela enxerga (ADR 0.0.0026).

    `restaurant` é `null` para `platform_admin`, que não tem tenant; `units` vem em
    ordem de nome e id. Enxergar a unidade não é ter registro de funcionário nela.

    `impersonated_by` é sempre presente (issue #282, ADR 0.0.0029): `null` numa sessão
    normal; na sessão de acesso, o admin que age como dono — e então `role` é
    `owner`, e `restaurant` e `units` são os do restaurante do acesso.

    `name` é `null` na conta sem nome (issue #437).
    """

    user_id: str
    email: str
    name: str | None = None
    role: str
    restaurant: MyRestaurantResponse | None
    units: list[MyUnitResponse]
    impersonated_by: ImpersonatorResponse | None


class ChangeMyNameRequest(BaseModel):
    """`PUT /me/name` — o nome da própria conta; `null` apaga. O campo é obrigatório."""

    name: GivenName


class ImpersonationRequest(BaseModel):
    """O restaurante em que o `platform_admin` quer agir como dono (ADR 0.0.0029).

    O restaurante é o **recurso** pedido, resolvido contra o banco (404 se não existe).
    O ator e o papel vêm do token; o papel efetivo é fixado em `owner` no use case.
    """

    restaurant_id: RequestedId


class PlatformUnitResponse(BaseModel):
    """Uma unidade no diretório da plataforma."""

    id: str
    name: str
    timezone: str


class PlatformOwnerResponse(BaseModel):
    """Um dono no diretório da plataforma. `pending`: ainda não definiu a senha (issue #451)."""

    id: str
    email: str
    name: str | None
    status: AccountStatus


class PlatformRestaurantResponse(BaseModel):
    """Um restaurante do diretório da plataforma: unidades em ordem de nome, donos em ordem de
    e-mail."""

    id: str
    name: str
    units: list[PlatformUnitResponse]
    owners: list[PlatformOwnerResponse]


class InviteOwnerRequest(BaseModel):
    """O `owner` convidado de um restaurante (ação de plataforma).

    Corpo de `POST /restaurants/{id}/owners` e campo `owner` de
    `ProvisionRestaurantRequest` — as duas rotas que emitem `owner` (ADR
    0.0.0014). **Sem campo de senha** (ADR 0.0.0018): o dono nasce como conta
    pendente e define a própria senha pelo link do convite — a plataforma não
    escolhe, não conhece e não transporta a credencial dele. Uma `password`
    enviada por cliente antigo é ignorada, como todo campo extra (nota 3 do
    módulo).

    Sem campo `role`: o papel é fixado em `Role.OWNER` no código (nos use cases
    de convite de dono e de provisionamento). É o que garante que **nenhuma rota emite
    `platform_admin`** — se o papel viesse do request, estas seriam as rotas por
    onde ele entraria (ADR 2.4.0003 §2b).
    """

    email: str
    name: GivenName = None


class CorrectOwnerEmailRequest(BaseModel):
    """`PATCH /restaurants/{id}/owners/{id}` — o e-mail certo do dono convidado (issue #451)."""

    email: str


class ProvisionRestaurantRequest(BaseModel):
    """Provisionamento de um tenant: o restaurante e o seu primeiro `owner`.

    Só `platform_admin` alcança. O dono tem a forma de `InviteOwnerRequest` —
    só o e-mail, sem `role`, sem tenant e sem senha: o papel é `owner`, fixado no
    use case, o tenant é o restaurante que nasce junto (ADR 0.0.0014), e a senha
    o dono define pelo convite (ADR 0.0.0018).
    """

    name: str
    owner: InviteOwnerRequest


class CreateUserRequest(BaseModel):
    """Criação de usuário dentro do tenant do ator.

    Sem `tenant_id` — ver a nota 3 do módulo.
    """

    email: str
    password: ChosenPassword
    role: Word
    unit_ids: RequestedIds = Field(default_factory=list)
    name: GivenName = None


class UserResponse(BaseModel):
    """Usuário criado.

    Carrega `tenant_id` porque o cliente precisa saber em que tenant a conta
    nasceu — mas o valor é o que o servidor **decidiu**, não o que o request
    pediu. `name` é `null` na conta sem nome (issue #437).
    """

    id: str
    email: str
    name: str | None = None
    role: str
    tenant_id: str | None
    unit_ids: list[str]


class UserSummaryResponse(UserResponse):
    """Uma conta do restaurante na listagem, ou como ficou depois de editada (issue #328).

    `status`: `disabled` para a conta desativada (issue #259), `pending` para quem foi
    convidado e ainda não definiu a senha, `active` para os demais. `unit_ids` traz todos os
    vínculos da conta, inclusive os de unidade que quem pede não enxerga — conta com vínculo
    assim só o dono edita (ADR 0.0.0035).
    """

    status: AccountStatus


class UpdateUserAccessRequest(BaseModel):
    """Edição do papel e das unidades de uma conta (issue #328).

    Só o que muda: campo ausente ou `null` mantém o gravado, e o corpo precisa trazer ao
    menos um dos dois. `unit_ids` **substitui** a lista inteira. Sem `tenant_id` (nota 3
    do módulo), sem e-mail e sem senha: nenhum dos três muda por aqui.
    """

    role: Word | None = None
    unit_ids: RequestedIds | None = None

    @model_validator(mode="after")
    def _something_to_change(self) -> Self:
        if self.role is None and self.unit_ids is None:
            raise ValueError("informe role, unit_ids ou os dois")
        return self


class SetupLinkResponse(BaseModel):
    """O link de definição de senha, para entregar em mãos (issue #451). Sai uma vez só."""

    setup_link: Credential


class ProvisionedRestaurantResponse(BaseModel):
    """Restaurante provisionado, com o dono criado na mesma unidade de trabalho."""

    id: str
    name: str
    owner: UserResponse


class InviteUserRequest(BaseModel):
    """Convite de uma pessoa que ainda não tem conta.

    **Sem campo de senha, e a ausência é o ponto da Stage inteira**: quem convida
    não escolhe, não conhece e não transporta a credencial de quem é convidado.

    Sem `tenant_id` pela mesma razão de `CreateUserRequest` (nota 3 do módulo): o
    tenant vem do ator.
    """

    email: str
    role: Word
    unit_ids: RequestedIds = Field(default_factory=list)
    name: GivenName = None


class RequestPasswordResetRequest(BaseModel):
    """Pedido público de redefinição de senha.

    Só o e-mail. A resposta é a mesma para endereço cadastrado e não cadastrado —
    não há campo, status ou corpo que os distinga (concept §5 regra 7).
    """

    email: str


class SetPasswordRequest(BaseModel):
    """Redenção do token: define a senha da conta.

    **Sem campo de usuário, e a ausência é a defesa.** O usuário alvo sai do
    registro que o servidor gravou ao emitir o token. Se houvesse um `user_id`
    aqui, quem pedisse uma redefinição para a própria conta definiria a senha de
    qualquer outra.

    Os dois campos são `SecretStr`: um é credencial bearer viva, o outro é senha
    em claro. Nenhum dos dois pode aparecer num traceback com `--showlocals`.
    """

    token: Secret
    password: ChosenPassword


# Teto da versão esperada: a seguinte ainda cabe no INTEGER da coluna.
_MAX_EXPECTED_VERSION = 2**31 - 2


class UpdateModuleSettingsRequest(BaseModel):
    """`PUT /module-settings` — a escolha inteira sobre a versão lida (0: nunca gravada).

    `modules` traz **todos** os módulos que o `GET` devolveu: módulo desconhecido ou faltando é
    recusado pelo domínio (422).
    """

    modules: dict[str, StrictBool] = Field(
        max_length=MAX_LIST_ITEMS,
        description="Cada módulo do produto e se fica ligado.",
        examples=[ModuleSettings.default().choices()],
    )
    expected_version: StrictInt = Field(ge=0, le=_MAX_EXPECTED_VERSION)


class ModuleSettingsResponse(BaseModel):
    """Os módulos do restaurante; `version` volta na edição como `expected_version`."""

    modules: dict[str, bool]
    version: int
