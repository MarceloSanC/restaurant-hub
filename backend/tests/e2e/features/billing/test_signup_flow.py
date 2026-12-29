"""O cadastro público pela API contra o Postgres: os critérios de aceite da issue #367."""

import asyncio
import json
import re
from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta
from http import HTTPStatus
from typing import Any

import pytest
from httpx import ASGITransport, AsyncClient, Response
from sqlalchemy import Engine, text

from restaurant_hub.features.billing.domain.value_objects.billing_calendar import billing_date
from restaurant_hub.shared.infrastructure.config.settings import Settings
from restaurant_hub.shared.infrastructure.http.app import create_app
from tests.e2e.features.staff.conftest import API, SENHA_PADRAO, Cenario, auth, fazer_login
from tests.fakes.shared.recording_email_sender import RecordingEmailSender

pytestmark = pytest.mark.e2e

_NOVO = "ana@bistro.com"


def _settings(**valores: Any) -> Settings:  # noqa: ANN401
    segredo = "segredo-de-teste-e2e-com-32-bytes-ou-mais"
    return Settings(**{"_env_file": None, "jwt_secret_key": segredo, **valores})


@pytest.fixture
def settings_e2e(database_url: str) -> Settings:
    """A app dos outros e2e, com o cadastro ligado."""
    return _settings(
        database_url=database_url,
        signup_enabled=True,
        signup_terms_version="2027-01",
        app_base_url="https://app.test",
    )


@pytest.fixture
async def desligada(engine: Engine, database_url: str) -> AsyncIterator[AsyncClient]:
    app = create_app(_settings(database_url=database_url))
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://testserver") as c:
        yield c


async def _envia(client: AsyncClient, caminho: str, corpo: dict[str, str]) -> Response:
    """O JSON em ASCII, com escape: o `json=` do httpx não codifica um surrogate solto."""
    return await client.post(
        f"{API}{caminho}",
        content=json.dumps(corpo),
        headers={"Content-Type": "application/json"},
    )


async def _pede(client: AsyncClient, email: str, **campos: str) -> Response:
    corpo = {
        "restaurant_name": "Bistrô",
        "owner_name": "Ana",
        "email": email,
        "accepted_terms_version": "2027-01",
    }
    return await _envia(client, "/signups", {**corpo, **campos})


def _token(caixa: RecordingEmailSender, email: str) -> str:
    """O valor do último link de confirmação que chegou a `email`."""
    corpo = [mensagem.body_text for mensagem in caixa.sent if mensagem.to == email][-1]
    achado = re.search(r"https://app\.test/confirmar-cadastro\?token=(\S+)", corpo)
    assert achado is not None, corpo
    return achado.group(1)


async def _confirma(client: AsyncClient, token: str) -> Response:
    return await _envia(client, "/signups/confirmations", {"token": token})


async def _entra(client: AsyncClient, confirmacao: Response, email: str) -> dict[str, Any]:
    """Define a senha pelo link que a confirmação devolveu, o caminho do convite, e faz login."""
    assert confirmacao.status_code == HTTPStatus.CREATED, confirmacao.text
    token = confirmacao.json()["setup_link"].removeprefix("https://app.test/definir-senha?token=")
    definida = await client.post(
        f"{API}/auth/password", json={"token": token, "password": SENHA_PADRAO}
    )
    assert definida.status_code == HTTPStatus.NO_CONTENT, definida.text
    return await fazer_login(client, email)


def _conta(engine: Engine, tabela: str) -> int:
    with engine.connect() as conexao:
        total: int = conexao.execute(text(f"SELECT count(*) FROM {tabela}")).scalar_one()
        return total


async def test_do_formulario_ao_restaurante_em_teste_sem_ver_nada_de_outro(
    client: AsyncClient, cenario: Cenario, caixa_de_entrada: RecordingEmailSender
) -> None:
    pedido = await _pede(client, _NOVO)
    assert (pedido.status_code, pedido.content) == (HTTPStatus.ACCEPTED, b"")
    confirmacao = await _confirma(client, _token(caixa_de_entrada, _NOVO))
    assert confirmacao.headers["cache-control"] == "no-store"
    dono = await _entra(client, confirmacao, _NOVO)

    assinatura = (await client.get(f"{API}/subscription", headers=auth(dono))).json()
    assert (assinatura["restaurant_name"], assinatura["status"]) == ("Bistrô", "trial")
    hoje = billing_date(datetime.now(UTC))
    assert assinatura["trial_ends_on"] == (hoje + timedelta(days=14)).isoformat()

    eu = (await client.get(f"{API}/me", headers=auth(dono))).json()
    assert cenario.restaurante_id not in str(eu)
    contas = (await client.get(f"{API}/users", headers=auth(dono))).json()
    assert [(conta["email"], conta["name"]) for conta in contas] == [(_NOVO, "Ana")]
    for caminho in (
        f"/units/{cenario.unidade_a}/employees",
        f"/units/{cenario.unidade_a}/stock",
        "/platform/subscriptions",
    ):
        alheio = await client.get(f"{API}{caminho}", headers=auth(dono))
        assert alheio.status_code == HTTPStatus.FORBIDDEN, caminho
    outro_dono = await client.get(f"{API}/subscription", headers=auth(cenario.owner))
    assert outro_dono.json()["restaurant_name"] == "Cantina do Zé"


async def test_com_conta_e_sem_conta_a_resposta_e_identica(
    client: AsyncClient, cenario: Cenario, caixa_de_entrada: RecordingEmailSender
) -> None:
    com_conta = "gerente@cantina.com"
    # O mesmo número de tentativas em cada um, até o limite de 3 por e-mail.
    livres = [await _pede(client, _NOVO) for _ in range(4)]
    usados = [await _pede(client, com_conta) for _ in range(4)]

    def visto(resposta: Response) -> tuple[int, bytes, dict[str, str]]:
        return resposta.status_code, resposta.content, dict(resposta.headers)

    assert [visto(r) for r in livres] == [visto(r) for r in usados]
    assert [r.status_code for r in livres] == [202, 202, 202, 429]
    aviso = [mensagem for mensagem in caixa_de_entrada.sent if mensagem.to == com_conta][-1]
    assert "já tem conta" in aviso.body_text
    assert "token=" not in aviso.body_text


async def test_o_limite_por_origem(client: AsyncClient) -> None:
    respostas = [await _pede(client, f"dono{n}@x.com") for n in range(11)]

    assert [r.status_code for r in respostas] == [202] * 10 + [429]


async def test_sem_confirmar_nao_ha_restaurante_nem_conta(
    client: AsyncClient, engine: Engine
) -> None:
    assert (await _pede(client, _NOVO)).status_code == HTTPStatus.ACCEPTED

    tabelas = ("restaurants", "users", "subscriptions")
    assert [_conta(engine, tabela) for tabela in tabelas] == [0, 0, 0]


async def test_dois_envios_e_dois_cliques_ao_mesmo_tempo_criam_um_restaurante(
    client: AsyncClient, engine: Engine, caixa_de_entrada: RecordingEmailSender
) -> None:
    enviados = await asyncio.gather(*(_pede(client, _NOVO) for _ in range(2)))
    assert [r.status_code for r in enviados] == [202, 202]
    corpos = "\n".join(mensagem.body_text for mensagem in caixa_de_entrada.sent)
    tokens = re.findall(r"confirmar-cadastro\?token=(\S+)", corpos)
    assert len(set(tokens)) == len(enviados)

    respostas = await asyncio.gather(*(_confirma(client, token) for token in tokens * 3))

    recusas = [r for r in respostas if r.status_code != HTTPStatus.CREATED]
    assert len(recusas) == len(respostas) - 1
    # Quem perde a corrida recebe a recusa do link, e não o erro de identity com o id.
    assert {(r.status_code, r.json()["code"]) for r in recusas} == {(422, "invalid_signup_link")}
    assert (_conta(engine, "restaurants"), _conta(engine, "users")) == (1, 1)
    with engine.connect() as conexao:
        sem_teste = text(
            "SELECT count(*) FROM restaurants r LEFT JOIN subscriptions s ON s.tenant_id = r.id "
            "WHERE s.trial_ends_on IS NULL"
        )
        assert conexao.execute(sem_teste).scalar_one() == 0


async def test_as_recusas_do_pedido(client: AsyncClient) -> None:
    termos = await _pede(client, _NOVO, accepted_terms_version="2026-01")
    nome = await _pede(client, _NOVO, restaurant_name="  ")
    email = await _pede(client, "sem-arroba")
    link = await _confirma(client, "nunca-emitido")

    assert [(r.status_code, r.json()["code"]) for r in (termos, nome, email, link)] == [
        (409, "terms_version_outdated"),
        (422, "invalid_signup"),
        (422, "invalid_signup"),
        (422, "invalid_signup_link"),
    ]


async def test_texto_que_nao_e_unicode_valido_e_422(client: AsyncClient) -> None:
    """O surrogate solto passa do JSON e só pararia no banco, como 500."""
    respostas = [
        await _pede(client, _NOVO, restaurant_name="a\ud800"),
        await _pede(client, _NOVO, owner_name="a\ud800"),
        await _pede(client, "a\ud800@x.com"),
        await _confirma(client, "\ud800"),
    ]

    assert [r.status_code for r in respostas] == [422] * 4


async def test_desligada_a_rota_responde_como_a_que_nao_existe(desligada: AsyncClient) -> None:
    inexistente = await desligada.post(f"{API}/nunca-existiu", json={})

    for caminho in ("/signups", "/signups/confirmations"):
        for metodo in ("POST", "GET", "OPTIONS"):
            resposta = await desligada.request(metodo, f"{API}{caminho}")
            assert (resposta.status_code, resposta.json()) == (404, inexistente.json())
    caminhos = (await desligada.get("/openapi.json")).json()["paths"]
    assert [c for c in caminhos if "signup" in c] == [f"{API}/signups/availability"]


async def test_a_disponibilidade_responde_sem_login_aberto_e_fechado(
    client: AsyncClient, desligada: AsyncClient
) -> None:
    """Issue #425 — a versão que a rota diz é a que o pedido aceita."""
    aberto = await client.get(f"{API}/signups/availability")
    fechado = await desligada.get(f"{API}/signups/availability")

    assert (aberto.status_code, aberto.json()) == (
        200,
        {"is_open": True, "terms_version": "2027-01"},
    )
    assert (fechado.status_code, fechado.json()) == (200, {"is_open": False, "terms_version": None})
    pedido = await _pede(client, _NOVO, accepted_terms_version=aberto.json()["terms_version"])
    assert pedido.status_code == HTTPStatus.ACCEPTED
