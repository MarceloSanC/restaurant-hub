"""Resposta com credencial não fica em cache, pelo HTTP real — issue #61.

**Por que na raiz de `tests/e2e/`.** A regra é da aplicação inteira, não de um
bounded context: hoje são duas rotas de identity e uma de staff, e a próxima pode
ser de qualquer um. É o mesmo nível de `test_deny_by_default.py`.

**Duas partes, uma por critério de aceite da #61** (a terceira é da #82, abaixo).

1. **As três rotas de hoje, pelo caminho feliz, contra Postgres** — login (200),
   refresh (200) e R17 nos dois canais (201). É o corpo 2xx que carrega o
   segredo, então é nele que os cabeçalhos são cobrados. O canal `email` de R17
   entra também: o link não volta no corpo, mas a política é da rota.
2. **A varredura.** O domínio sai do documento OpenAPI da app real: toda rota
   cujo schema de resposta traz a marca `x-credential`, em qualquer nível. Cada
   uma é chamada com corpo vazio e sem credencial, e a recusa que volta (401 ou
   422) tem de sair sem cache também, porque a política é da rota. Uma rota nova
   com campo marcado entra aqui sem edição, sob qualquer nome de schema.

**O domínio vem do OpenAPI, e não do detector de `shared`.** Perguntar ao código
sob teste o que testar faria a expectativa seguir o defeito: se o detector
deixasse de ver uma forma de schema, a varredura deixaria de cobrá-la junto. O
caminhador daqui é independente, e `test_o_caminhador_e_o_detector_concordam`
cruza os dois sobre as rotas reais, para que nenhum envelheça em silêncio. Rota
escondida do schema (`include_in_schema=False`) sairia desta varredura, e por
isso `test_nenhuma_rota_esta_escondida_do_schema` (`test_deny_by_default.py`) já
a reprova.

**A marca esquecida, pelo tripwire da parte 3 (issue #82).** Um campo de
credencial que nasça **sem** a marca não entra no domínio da varredura. A parte 3
o acusa pelo nome: todo campo de resposta da app real cujo nome sugira credencial
(`token`, `link`, `secret`…) tem de trazer a marca ou estar em
`CAMPOS_DISPENSADOS` com motivo. O resíduo — credencial de nome inocente — está
declarado no docstring de `shared/infrastructure/http/credential_no_store.py`.
"""

import re
from collections.abc import AsyncIterator
from dataclasses import dataclass
from functools import cache
from http import HTTPStatus
from typing import Annotated, Any

import httpx
import pytest
from fastapi import APIRouter, FastAPI
from fastapi.routing import APIRoute
from httpx import ASGITransport, AsyncClient
from pydantic import BaseModel, Field
from sqlalchemy import Engine

from restaurant_hub.composition_root import build_http_wiring, wire_dependencies
from restaurant_hub.features.identity.adapters.out.postgres.user_repository import (
    PostgresUserRepository,
)
from restaurant_hub.features.identity.adapters.out.security.argon2_hasher import (
    Argon2PasswordHasher,
)
from restaurant_hub.features.identity.domain.entities.user import User
from restaurant_hub.features.identity.domain.value_objects.email import Email
from restaurant_hub.features.identity.domain.value_objects.identifiers import UserId
from restaurant_hub.features.identity.domain.value_objects.role import Role
from restaurant_hub.shared.infrastructure.config.settings import Settings
from restaurant_hub.shared.infrastructure.http.app import API_PREFIX, create_app
from restaurant_hub.shared.infrastructure.http.credential_no_store import declares_credential
from tests.conftest import truncar_tudo
from tests.e2e.features.identity.conftest import (
    ADMIN_EMAIL,
    API,
    SENHA_PADRAO,
    auth,
    corpo_tenant,
    fazer_login,
    login_do_dono,
)
from tests.fakes.shared.recording_email_sender import RecordingEmailSender

pytestmark = pytest.mark.e2e

# A marca, transcrita: é contrato do documento OpenAPI, e o teste a lê dali sem
# perguntar ao módulo de `shared` qual é.
_MARCA = "x-credential"

# Os dois cabeçalhos e os valores exatos que a issue #61 pede.
_SEM_CACHE = (("cache-control", "no-store"), ("pragma", "no-cache"))

# As rotas que carregam credencial no corpo hoje. É a guarda de não-vacuidade:
# a varredura tem de encontrá-las, e uma marca removida de qualquer uma reprova
# aqui mesmo que o caminho feliz abaixo também a pegasse.
_ROTAS_DE_HOJE = frozenset(
    {
        ("POST", f"{API}/auth/login"),
        ("POST", f"{API}/auth/refresh"),
        ("POST", f"{API}/units/{{unit_id}}/employees/{{employee_id}}/login"),
        # Stage 13.5 — o caminho feliz está em `features/billing/test_signup_flow.py`.
        ("POST", f"{API}/signups/confirmations"),
        # Issue #451 — o caminho feliz está em `features/identity/test_reissue_setup_link.py`.
        ("POST", f"{API}/users/{{user_id}}/setup-link"),
    }
)

# Substituto de parâmetro de caminho: a recusa acontece antes de o alvo ser
# procurado, então qualquer valor serve.
_PARAMETRO = "x"


def _settings(database_url: str) -> Settings:
    return Settings(
        _env_file=None,
        database_url=database_url,
        jwt_secret_key="segredo-de-teste-e2e-com-32-bytes-ou-mais",
        signup_enabled=True,
        signup_terms_version="2027-01",
    )


# Banco inexistente de propósito: `create_engine` não abre conexão, e as funções
# que usam esta URL só leem o schema ou chamam rotas plantadas sem banco.
_SEM_BANCO = "postgresql+psycopg://x:x@localhost:1/x"


def _cabecalhos_que_faltam(resposta: httpx.Response) -> list[str]:
    """O que falta para a resposta sair sem cache — vazio é aprovação.

    Exige **um** valor por cabeçalho, e o exato: um `no-store` ao lado de um
    `public, max-age=3600` deixaria a resposta contraditória para quem a lê.
    """
    return [
        f"{nome}: {valor}"
        for nome, valor in _SEM_CACHE
        if resposta.headers.get_list(nome) != [valor]
    ]


# ---------------------------------------------------------------------------
# Parte 1 — as três rotas de hoje, pelo caminho feliz, contra Postgres
# ---------------------------------------------------------------------------


@pytest.fixture
def caixa_de_entrada() -> RecordingEmailSender:
    """O canal `email` de R17 envia; nada sai da máquina (ADR 0.0.0004 §Decision 7)."""
    return RecordingEmailSender()


@pytest.fixture
def app_e2e(engine: Engine, database_url: str, caixa_de_entrada: RecordingEmailSender) -> FastAPI:
    """App real, montada pelo composition root de produção, com banco limpo."""
    truncar_tudo(engine)
    return create_app(_settings(database_url), email_sender=caixa_de_entrada)


@pytest.fixture
async def client(app_e2e: FastAPI) -> AsyncIterator[AsyncClient]:
    async with AsyncClient(transport=ASGITransport(app=app_e2e), base_url="http://testserver") as c:
        yield c


@pytest.fixture
def admin_semeado(engine: Engine, app_e2e: FastAPI) -> User:
    """O `platform_admin`, semeado pelo repositório — nenhuma rota o cria."""
    admin = User(
        id=UserId("platform-admin-no-store"),
        email=Email(ADMIN_EMAIL),
        role=Role.PLATFORM_ADMIN,
        tenant_id=None,
    )
    PostgresUserRepository(engine).add(admin, Argon2PasswordHasher().hash(SENHA_PADRAO), ())
    return admin


@dataclass(frozen=True)
class Cenario:
    """Um restaurante com uma unidade, o `owner` e dois funcionários sem login."""

    owner: dict[str, Any]
    unidade: str
    funcionarios: tuple[str, str]


async def _criar(client: AsyncClient, caminho: str, corpo: dict[str, Any], tokens: dict) -> str:
    resposta = await client.post(f"{API}{caminho}", json=corpo, headers=auth(tokens))
    assert resposta.status_code == HTTPStatus.CREATED, resposta.text
    return str(resposta.json()["id"])


@pytest.fixture
async def cenario(
    client: AsyncClient, admin_semeado: User, caixa_de_entrada: RecordingEmailSender
) -> Cenario:
    """A cadeia inteira pela API: admin → restaurante → owner → unidade → funcionários.

    O `owner` faz R17 porque detém `manage_staff` e `manage_users` e enxerga toda
    unidade do próprio tenant — um `manager` só acrescentaria o vínculo de
    unidade, que não é o que este arquivo mede.
    """
    admin = await fazer_login(client, ADMIN_EMAIL)
    restaurante = await _criar(
        client, "/restaurants", corpo_tenant("Cantina sem cache", "dono-no-store@x.com"), admin
    )
    owner = await login_do_dono(client, caixa_de_entrada, "dono-no-store@x.com")
    unidade = await _criar(client, f"/restaurants/{restaurante}/units", {"name": "Centro"}, owner)
    funcao = await _criar(client, "/job-functions", {"name": "Cozinha"}, owner)

    funcionarios = []
    for nome in ("Ana", "Bruno"):
        resposta = await client.post(
            f"{API}/units/{unidade}/employees",
            json={
                "name": nome,
                "workload_profile": {"type": "on_demand"},
                "job_function_ids": [funcao],
            },
            headers=auth(owner),
        )
        assert resposta.status_code == HTTPStatus.CREATED, resposta.text
        funcionarios.append(str(resposta.json()["id"]))

    return Cenario(owner=owner, unidade=unidade, funcionarios=(funcionarios[0], funcionarios[1]))


async def test_login_responde_sem_cache(client: AsyncClient, admin_semeado: User) -> None:
    resposta = await client.post(
        f"{API}/auth/login", json={"email": ADMIN_EMAIL, "password": SENHA_PADRAO}
    )

    assert resposta.status_code == HTTPStatus.OK, resposta.text
    assert resposta.json()["access_token"]
    assert _cabecalhos_que_faltam(resposta) == []


async def test_refresh_responde_sem_cache(client: AsyncClient, admin_semeado: User) -> None:
    tokens = await fazer_login(client, ADMIN_EMAIL)

    resposta = await client.post(
        f"{API}/auth/refresh", json={"refresh_token": tokens["refresh_token"]}
    )

    assert resposta.status_code == HTTPStatus.OK, resposta.text
    assert resposta.json()["refresh_token"] != tokens["refresh_token"]
    assert _cabecalhos_que_faltam(resposta) == []


async def test_r17_no_canal_link_responde_sem_cache(client: AsyncClient, cenario: Cenario) -> None:
    """O caso que motivou a issue: o link de definição de senha, válido por 168h."""
    funcionario = cenario.funcionarios[0]

    resposta = await client.post(
        f"{API}/units/{cenario.unidade}/employees/{funcionario}/login",
        json={"email": "ana-no-store@x.com", "delivery": "link"},
        headers=auth(cenario.owner),
    )

    assert resposta.status_code == HTTPStatus.CREATED, resposta.text
    assert "token=" in resposta.json()["setup_link"]
    assert _cabecalhos_que_faltam(resposta) == []


async def test_r17_no_canal_email_tambem_responde_sem_cache(
    client: AsyncClient, cenario: Cenario, caixa_de_entrada: RecordingEmailSender
) -> None:
    """Sem o link no corpo, e ainda assim sem cache: a política é da rota, não do valor."""
    funcionario = cenario.funcionarios[1]

    resposta = await client.post(
        f"{API}/units/{cenario.unidade}/employees/{funcionario}/login",
        json={"email": "bruno-no-store@x.com", "delivery": "email"},
        headers=auth(cenario.owner),
    )

    assert resposta.status_code == HTTPStatus.CREATED, resposta.text
    assert resposta.json()["setup_link"] is None
    # O primeiro é o convite do dono, que o cenário provisionou (ADR 0.0.0018).
    assert [m.to for m in caixa_de_entrada.sent] == [
        "dono-no-store@x.com",
        "bruno-no-store@x.com",
    ]
    assert _cabecalhos_que_faltam(resposta) == []


async def test_rota_sem_credencial_segue_sem_politica_de_cache(
    client: AsyncClient, cenario: Cenario
) -> None:
    """O controle negativo numa rota real: a listagem de funcionários não é tocada.

    A política de cache das demais rotas é non-goal da issue #61 — "dado de
    equipe não é credencial". Um `no-store` global passaria em todos os testes
    acima deste.
    """
    resposta = await client.get(
        f"{API}/units/{cenario.unidade}/employees", headers=auth(cenario.owner)
    )

    assert resposta.status_code == HTTPStatus.OK, resposta.text
    assert "cache-control" not in resposta.headers
    assert "pragma" not in resposta.headers


# ---------------------------------------------------------------------------
# Parte 2 — a varredura, com o domínio derivado do documento OpenAPI
# ---------------------------------------------------------------------------


def _resolver(referencia: str, spec: dict[str, Any]) -> object:
    alvo: Any = spec
    for parte in referencia.removeprefix("#/").split("/"):
        alvo = alvo[parte]
    return alvo


def _declara_credencial(no: object, spec: dict[str, Any], vistos: frozenset[str]) -> bool:
    """A marca em qualquer nível, seguindo `$ref` — com memória contra schema recursivo."""
    if isinstance(no, list):
        return any(_declara_credencial(item, spec, vistos) for item in no)
    if not isinstance(no, dict):
        return False
    if no.get(_MARCA) is True:
        return True
    filhos = list(no.values())
    referencia = no.get("$ref")
    if isinstance(referencia, str) and referencia not in vistos:
        # O alvo do `$ref` é mais um filho; a memória impede o laço num schema
        # que referencia a si mesmo.
        vistos = vistos | {referencia}
        filhos.append(_resolver(referencia, spec))
    return any(_declara_credencial(filho, spec, vistos) for filho in filhos)


def _rotas_que_declaram_credencial(spec: dict[str, Any]) -> list[tuple[str, str]]:
    """Toda rota cuja resposta documentada traz a marca — o domínio da varredura."""
    return sorted(
        (metodo.upper(), caminho)
        for caminho, operacoes in spec["paths"].items()
        for metodo, operacao in operacoes.items()
        if any(
            _declara_credencial(conteudo.get("schema", {}), spec, frozenset())
            for resposta in operacao.get("responses", {}).values()
            for conteudo in resposta.get("content", {}).values()
        )
    )


@cache
def _spec() -> dict[str, Any]:
    """O schema OpenAPI da app real, sem banco no ar."""
    return create_app(_settings(_SEM_BANCO)).openapi()


def _url(caminho: str) -> str:
    """Substitui os parâmetros de caminho por um valor qualquer."""
    partes = caminho.split("{")
    return partes[0] + "".join(_PARAMETRO + parte.split("}", 1)[1] for parte in partes[1:])


def _identificador(rota: tuple[str, str]) -> str:
    return f"{rota[0]} {rota[1]}"


_COM_CREDENCIAL = _rotas_que_declaram_credencial(_spec())


def test_a_varredura_encontra_as_tres_rotas_de_hoje() -> None:
    """Guarda contra a varredura vacuamente verde, e contra marca removida.

    `parametrize` sobre lista vazia produz zero testes e reporta sucesso. Exigir
    as rotas de hoje é o piso; rota nova com credencial só aumenta o
    domínio, e não pede edição aqui.
    """
    faltando = sorted(_identificador(rota) for rota in _ROTAS_DE_HOJE - set(_COM_CREDENCIAL))

    assert faltando == [], f"rotas com credencial que a varredura não encontrou: {faltando}"


def test_o_caminhador_e_o_detector_concordam() -> None:
    """O caminhador deste arquivo e o detector de `shared` veem as mesmas rotas.

    Os dois leem a mesma marca por caminhos diferentes: o daqui, o documento
    OpenAPI; o de `shared`, o `response_model` de cada rota. Uma rota que só o
    detector visse sairia desta varredura sem sintoma, e uma que só o caminhador
    visse reprovaria por falta de cabeçalho com um motivo enganoso. O universo é
    o router que o composition root monta, lido direto.
    """
    wiring = build_http_wiring(wire_dependencies(_settings(_SEM_BANCO)))
    pelo_detector = sorted(
        (metodo, f"{API_PREFIX}{rota.path}")
        for router in wiring.routers
        for rota in router.routes
        if isinstance(rota, APIRoute) and declares_credential(rota.response_model)
        for metodo in rota.methods - {"HEAD", "OPTIONS"}
    )

    assert pelo_detector == _COM_CREDENCIAL


@pytest.mark.parametrize("rota", _COM_CREDENCIAL, ids=_identificador)
async def test_rota_que_declara_credencial_responde_sem_cache(
    client: AsyncClient, rota: tuple[str, str]
) -> None:
    """Sem credencial e com corpo vazio, a recusa também sai sem cache.

    A política é da rota, então a resposta de qualquer chamada serve de prova; a
    recusa tem a vantagem de não exigir cenário, e é o que deixa a varredura
    acompanhar rota nova sozinha. Um 500 aqui não é aprovação: o erro não
    tratado é respondido por fora do middleware, e a rota quebrou com corpo vazio.
    """
    metodo, caminho = rota

    resposta = await client.request(metodo, _url(caminho), json={})

    assert resposta.status_code != HTTPStatus.INTERNAL_SERVER_ERROR, resposta.text
    assert _cabecalhos_que_faltam(resposta) == [], (
        f"{_identificador(rota)} declara credencial no schema de resposta e "
        f"respondeu {resposta.status_code} sem {_cabecalhos_que_faltam(resposta)}"
    )


# ---------------------------------------------------------------------------
# Os violadores plantados — a varredura precisa reprovar o que existe para pegar
# ---------------------------------------------------------------------------


class LinkReemitido(BaseModel):
    """O schema que a rota irmã de R17 poderia ter: outro nome, a mesma marca."""

    link: Annotated[str, Field(json_schema_extra={_MARCA: True})]


def _router_de_reemissao() -> APIRouter:
    router = APIRouter()

    @router.post("/sonda/reemitir", response_model=LinkReemitido)
    def reemitir() -> LinkReemitido:
        return LinkReemitido(link="https://x/definir-senha?token=t")

    return router


def _post_que_devolve(schema: str) -> dict[str, Any]:
    """Uma operação `POST` cuja resposta 200 é o schema nomeado, por `$ref`."""
    referencia = {"$ref": f"#/components/schemas/{schema}"}
    resposta = {"content": {"application/json": {"schema": referencia}}}
    return {"post": {"responses": {"200": resposta}}}


def test_a_classificacao_segue_a_marca_e_nao_o_nome() -> None:
    """Um `TokenResponse` sem marca fica de fora; um nome qualquer com a marca entra.

    A marca do schema plantado está **dois `$ref` abaixo** da resposta, porque é
    assim que um envelope novo a esconderia. Uma classificação por nome de
    schema inverteria as duas primeiras rotas. A terceira é um schema que
    referencia a si mesmo, sem marca: a varredura tem de terminar e deixá-lo de
    fora, em vez de seguir o `$ref` para sempre.
    """
    plantado = {
        "paths": {
            "/reemitir": _post_que_devolve("Reemissao"),
            "/impostor": _post_que_devolve("TokenResponse"),
            "/arvore": _post_que_devolve("No"),
        },
        "components": {
            "schemas": {
                "Reemissao": {"properties": {"entrega": {"$ref": "#/components/schemas/Entrega"}}},
                "Entrega": {"properties": {"link": {"type": "string", _MARCA: True}}},
                "TokenResponse": {"properties": {"access_token": {"type": "string"}}},
                "No": {
                    "properties": {
                        "filhos": {"type": "array", "items": {"$ref": "#/components/schemas/No"}}
                    }
                },
            }
        },
    }

    assert _rotas_que_declaram_credencial(plantado) == [("POST", "/reemitir")]


async def test_rota_nova_com_credencial_entra_na_varredura_e_nasce_sem_cache() -> None:
    """É o critério de aceite visto do lado de quem escreve a rota nova.

    A rota plantada entra na app que a fábrica real monta, sem edição em
    `shared` nem neste arquivo, e duas coisas acontecem: ela passa a fazer parte
    do domínio da varredura, e a resposta 2xx dela — a que traria o segredo — sai
    sem cache.
    """
    app = create_app(_settings(_SEM_BANCO))
    app.include_router(_router_de_reemissao(), prefix=API_PREFIX)

    assert ("POST", f"{API_PREFIX}/sonda/reemitir") in _rotas_que_declaram_credencial(app.openapi())
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://testserver") as c:
        resposta = await c.post(f"{API_PREFIX}/sonda/reemitir")

    assert resposta.status_code == HTTPStatus.OK
    assert _cabecalhos_que_faltam(resposta) == []


async def test_a_varredura_reprova_rota_com_credencial_sem_o_cabecalho() -> None:
    """A mesma rota, numa app sem o middleware: a varredura a encontra e a recusa.

    Sem isto, um verificador que aprovasse tudo passaria em todos os testes
    acima, porque na app real os cabeçalhos estão lá.
    """
    app = FastAPI()
    app.include_router(_router_de_reemissao(), prefix=API_PREFIX)

    dominio = _rotas_que_declaram_credencial(app.openapi())
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://testserver") as c:
        resposta = await c.post(f"{API_PREFIX}/sonda/reemitir")

    assert dominio == [("POST", f"{API_PREFIX}/sonda/reemitir")]
    assert _cabecalhos_que_faltam(resposta) == ["cache-control: no-store", "pragma: no-cache"]


def test_os_parametros_de_caminho_sao_substituidos() -> None:
    """Dois parâmetros, como em R17: um `{x}` literal na URL viraria 404 de rota."""
    url = _url(f"{API}/units/{{unit_id}}/employees/{{employee_id}}/login")

    assert url == f"{API}/units/{_PARAMETRO}/employees/{_PARAMETRO}/login"


# ---------------------------------------------------------------------------
# Parte 3 — o tripwire da marca esquecida (issue #82)
# ---------------------------------------------------------------------------
#
# As partes 1 e 2 cobram a rota que **declara** credencial. Um campo que nasça
# sem a marca fica fora das duas, e é isso que esta parte vigia: todo campo de
# resposta da app real cujo **nome** sugira credencial tem de trazer a marca ou
# estar dispensado abaixo, com motivo. O vocabulário erra por omissão do lado
# oposto — credencial de nome inocente continua passando —, e isso está
# declarado no docstring de `credential_no_store.py`.

# Os pedaços de nome que sugerem credencial. Casam por **palavra** do nome
# (`setup_link` → `setup`, `link`; `accessToken` → `access`, `token`), com o
# plural tolerado, e não por substring: `keyboard` ou `linked_unit_id` não são
# suspeitos, e uma substring os poria na allowlist sem motivo de verdade.
_PALAVRAS_DE_CREDENCIAL = frozenset(
    {
        "apikey",
        "credential",
        "jwt",
        "key",
        "link",
        "otp",
        "passwd",
        "password",
        "pwd",
        "secret",
        "token",
        "url",
    }
)

# Os campos de resposta que o nome acusa e que **não** são credencial, cada um
# com o motivo. A chave é `(schema, campo)`, e não só o nome do campo: dispensar
# `key` em toda a app deixaria passar um `key` futuro que fosse segredo. Entrar
# aqui é decisão de segurança; os testes abaixo cobram o conjunto exato, entrada
# morta e motivo curto, no desenho de `ROTAS_PUBLICAS` (`test_deny_by_default.py`).
CAMPOS_DISPENSADOS: dict[tuple[str, str], str] = {
    ("TokenResponse", "token_type"): (
        "é o literal `bearer` da RFC 6750, igual para todo cliente; não concede nada"
    ),
    ("TokenResponse", "access_token_expires_at"): (
        "é o instante de expiração do access token, não o token; saber quando ele "
        "vence não permite usá-lo"
    ),
    ("TokenResponse", "refresh_token_expires_at"): (
        "é o instante de expiração do refresh token, não o token; saber quando ele "
        "vence não permite usá-lo"
    ),
    ("ViolationResponse", "key"): (
        "é a identidade de aceite de uma violação de escala (ADR 4.2.0002) — política, "
        "sujeito e dias —, que o cliente ecoa para aceitá-la; não autentica ninguém"
    ),
    **{
        (resposta, "access_key"): (
            "é a chave de acesso da NF-e, o número que identifica a nota e vem impresso nela, "
            "como o de um documento; não autentica ninguém"
        )
        for resposta in (
            "InvoicePreviewResponse",
            "ReceivedInvoiceResponse",
            "ListedInvoiceResponse",
        )
    },
    ("ChargeResponse", "payment_page_url"): (
        "é a página do provedor em que se paga a cobrança (ADR 13.3.0001); quem a tem só pode "
        "pagar, e não entra em conta nenhuma"
    ),
    ("PosConnectionResponse", "links"): (
        "são os pares unidade e loja do PDV (ADR 10.3.0002), e não endereços; a chave do PDV não "
        "sai em resposta nenhuma"
    ),
    ("CourierStopResponse", "map_url"): (
        "é o mesmo link do Google Maps da parada, visto por quem abriu a saída pelo código dela "
        "(ADR 12.4.0001); não abre conta nenhuma"
    ),
    ("RunStopResponse", "map_url"): (
        "é o endereço da entrega num link do Google Maps (ADR 12.3.0001); não abre conta "
        "nenhuma, e quem lê a parada já lê o endereço"
    ),
}

# Piso de tamanho do motivo de uma dispensa, o mesmo de `test_deny_by_default.py`.
_TAMANHO_MINIMO_DO_MOTIVO = 20

# Dono de um campo que não está em nenhum schema nomeado: a própria operação.
_DONO_EM_LINHA = "<em linha>"


def _palavras(nome: str) -> list[str]:
    """As palavras de um nome de campo, em minúsculas, de `snake_case` ou `camelCase`."""
    return [parte.lower() for parte in re.findall(r"[A-Z]?[a-z0-9]+|[A-Z]+(?![a-z])", nome)]


def _sugere_credencial(nome: str) -> bool:
    return any(
        palavra in _PALAVRAS_DE_CREDENCIAL or palavra.removesuffix("s") in _PALAVRAS_DE_CREDENCIAL
        for palavra in _palavras(nome)
    )


@dataclass(frozen=True)
class CampoDeResposta:
    """Um campo de schema de resposta, com o schema que o declara e se traz a marca."""

    schema: str
    nome: str
    marcado: bool


def _campos(
    no: object, spec: dict[str, Any], dono: str, vistos: frozenset[str]
) -> set[CampoDeResposta]:
    """Todo campo em qualquer nível do schema, seguindo `$ref` com memória contra laço.

    O dono de um campo é o schema nomeado mais próximo acima dele — o que o
    `$ref` alcançou por último —, e é por ele que a dispensa é escrita.
    """
    if isinstance(no, list):
        return set().union(*(_campos(item, spec, dono, vistos) for item in no))
    if not isinstance(no, dict):
        return set()
    achados: set[CampoDeResposta] = set()
    propriedades = no.get("properties")
    if isinstance(propriedades, dict):
        for nome, schema in propriedades.items():
            marcado = isinstance(schema, dict) and schema.get(_MARCA) is True
            achados.add(CampoDeResposta(dono, nome, marcado))
    for chave, filho in no.items():
        # `properties` é dicionário de nome → schema: os nomes já foram lidos, e
        # os valores são schemas que a descida abaixo visita.
        filhos = filho.values() if chave == "properties" and isinstance(filho, dict) else [filho]
        for item in filhos:
            achados |= _campos(item, spec, dono, vistos)
    referencia = no.get("$ref")
    if isinstance(referencia, str) and referencia not in vistos:
        alvo = _resolver(referencia, spec)
        achados |= _campos(alvo, spec, referencia.rsplit("/", 1)[-1], vistos | {referencia})
    return achados


def _campos_de_resposta(spec: dict[str, Any]) -> set[CampoDeResposta]:
    """Todo campo de toda resposta documentada de toda rota, erros incluídos."""
    return set().union(
        set(),
        *(
            _campos(conteudo.get("schema", {}), spec, _DONO_EM_LINHA, frozenset())
            for operacoes in spec["paths"].values()
            for operacao in operacoes.values()
            for resposta in operacao.get("responses", {}).values()
            for conteudo in resposta.get("content", {}).values()
        ),
    )


def _suspeitos_sem_marca(campos: set[CampoDeResposta]) -> list[tuple[str, str]]:
    """O que o tripwire reprova: nome suspeito, sem marca e sem dispensa."""
    return sorted(
        (campo.schema, campo.nome)
        for campo in campos
        if _sugere_credencial(campo.nome)
        and not campo.marcado
        and (campo.schema, campo.nome) not in CAMPOS_DISPENSADOS
    )


_CAMPOS_DA_APP = _campos_de_resposta(_spec())


def test_campo_de_resposta_com_nome_de_credencial_traz_a_marca_ou_a_dispensa() -> None:
    """O tripwire: a marca esquecida num campo de nome suspeito reprova aqui."""
    suspeitos = _suspeitos_sem_marca(_CAMPOS_DA_APP)

    assert suspeitos == [], (
        f"campos de resposta com nome de credencial e sem a marca `{_MARCA}`: "
        f"{suspeitos}. Se é credencial, marque o campo (os aliases `Credential` de "
        f"identity e `SetupLink` de staff); se não é, dispense-o em "
        f"CAMPOS_DISPENSADOS com o motivo."
    )


def test_o_tripwire_ve_os_campos_marcados_de_hoje() -> None:
    """Guarda contra o tripwire vacuamente verde.

    Um caminhador que não achasse campo nenhum não acusaria nada. Os três campos
    marcados de hoje têm nome suspeito, então o tripwire os tem de ver — e vê-los
    marcados.
    """
    marcados = {(campo.schema, campo.nome) for campo in _CAMPOS_DA_APP if campo.marcado}

    assert {
        ("TokenResponse", "access_token"),
        ("TokenResponse", "refresh_token"),
    } <= marcados
    assert any(nome == "setup_link" for _, nome in marcados)
    assert all(_sugere_credencial(nome) for _, nome in marcados)


def test_a_allowlist_de_campos_dispensados_nao_cresceu() -> None:
    """Dispensa nova reprova aqui até ser deliberada — é a metade que a entrada morta não cobra."""
    assert set(CAMPOS_DISPENSADOS) == {
        ("TokenResponse", "token_type"),
        ("TokenResponse", "access_token_expires_at"),
        ("TokenResponse", "refresh_token_expires_at"),
        ("ViolationResponse", "key"),
        ("InvoicePreviewResponse", "access_key"),
        ("ReceivedInvoiceResponse", "access_key"),
        ("ListedInvoiceResponse", "access_key"),
        ("ChargeResponse", "payment_page_url"),
        ("PosConnectionResponse", "links"),
        ("CourierStopResponse", "map_url"),
        ("RunStopResponse", "map_url"),
    }


def test_a_allowlist_de_campos_dispensados_nao_tem_entrada_morta_nem_motivo_curto() -> None:
    """Dispensa de campo extinto espera por um homônimo; motivo de uma palavra não é argumento.

    E uma dispensa só se justifica para nome que o vocabulário acusa: dispensar
    um nome inocente é ruído que esconde as dispensas que importam. Campo
    dispensado e marcado ao mesmo tempo diria duas coisas opostas.
    """
    na_app = {(campo.schema, campo.nome): campo for campo in _CAMPOS_DA_APP}
    orfas = sorted(chave for chave in CAMPOS_DISPENSADOS if chave not in na_app)
    sem_motivo = sorted(
        chave
        for chave, motivo in CAMPOS_DISPENSADOS.items()
        if len(motivo) < _TAMANHO_MINIMO_DO_MOTIVO
    )
    inocentes = sorted(chave for chave in CAMPOS_DISPENSADOS if not _sugere_credencial(chave[1]))
    contraditorias = sorted(
        chave for chave in CAMPOS_DISPENSADOS if chave in na_app and na_app[chave].marcado
    )

    assert orfas == []
    assert sem_motivo == []
    assert inocentes == []
    assert contraditorias == []


class _ReemissaoSemMarca(BaseModel):
    """A rota irmã de R17 com a marca esquecida — o caso que a issue #82 nomeia."""

    reset_link: str
    expires_at: str


class _EnvelopeSemMarca(BaseModel):
    """Um envelope com o segredo dois níveis abaixo, num campo `camelCase` no plural."""

    entrega: list[_ReemissaoSemMarca]
    apiKeys: list[str]


class _ConviteComMarca(BaseModel):
    invite_token: Annotated[str, Field(json_schema_extra={_MARCA: True})]


def _app_com_violadores() -> FastAPI:
    app = create_app(_settings(_SEM_BANCO))
    router = APIRouter()

    @router.post("/sonda/reemitir-sem-marca", response_model=_ReemissaoSemMarca)
    def reemitir() -> _ReemissaoSemMarca:  # pragma: no cover — só o schema é lido
        raise NotImplementedError

    @router.get("/sonda/envelope", response_model=_EnvelopeSemMarca)
    def envelope() -> _EnvelopeSemMarca:  # pragma: no cover — só o schema é lido
        raise NotImplementedError

    @router.post("/sonda/convite", response_model=_ConviteComMarca)
    def convite() -> _ConviteComMarca:  # pragma: no cover — só o schema é lido
        raise NotImplementedError

    app.include_router(router, prefix=API_PREFIX)
    return app


def test_o_tripwire_reprova_rota_plantada_com_campo_de_credencial_sem_marca() -> None:
    """O critério de aceite da issue #82: a rota plantada, na app que a fábrica real monta.

    O `reset_link` sem marca reprova em qualquer profundidade, inclusive dentro de
    lista num envelope; o `apiKeys` mostra o `camelCase` e o plural; o
    `expires_at` e o `entrega`, de nome inocente, ficam de fora; o
    `invite_token` marcado passa. Sem isto, um tripwire que aprovasse tudo
    passaria no teste da app real, que hoje está limpa.
    """
    suspeitos = _suspeitos_sem_marca(_campos_de_resposta(_app_com_violadores().openapi()))
    # O que a app real já acusasse é do teste do tripwire acima; aqui só a sonda.
    da_app = set(_suspeitos_sem_marca(_CAMPOS_DA_APP))

    assert [suspeito for suspeito in suspeitos if suspeito not in da_app] == [
        ("_EnvelopeSemMarca", "apiKeys"),
        ("_ReemissaoSemMarca", "reset_link"),
    ]


def test_a_dispensa_vale_para_o_schema_e_nao_para_o_nome() -> None:
    """Um `token_type` fora do `TokenResponse` não herda a dispensa dele."""
    campos = {
        CampoDeResposta("TokenResponse", "token_type", marcado=False),
        CampoDeResposta("OutraResposta", "token_type", marcado=False),
    }

    assert _suspeitos_sem_marca(campos) == [("OutraResposta", "token_type")]


@pytest.mark.parametrize(
    ("nome", "esperado"),
    [
        ("setup_link", ["setup", "link"]),
        ("accessToken", ["access", "token"]),
        ("APIKey", ["api", "key"]),
        ("refresh_token_expires_at", ["refresh", "token", "expires", "at"]),
    ],
)
def test_as_palavras_saem_de_snake_e_de_camel_case(nome: str, esperado: list[str]) -> None:
    assert _palavras(nome) == esperado


@pytest.mark.parametrize(
    ("nome", "suspeito"),
    [
        ("password", True),
        ("client_secret", True),
        ("setup_links", True),
        ("callbackUrl", True),
        ("keyboard_layout", False),
        ("linked_unit_id", False),
        ("tokenizer", False),
        ("display_name", False),
    ],
)
def test_o_vocabulario_casa_por_palavra_e_nao_por_substring(nome: str, suspeito: bool) -> None:
    assert _sugere_credencial(nome) is suspeito
