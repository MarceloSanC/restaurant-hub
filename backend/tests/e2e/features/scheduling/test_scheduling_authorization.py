"""Matriz e2e papel x rota de scheduling — CA2 da Stage 4.5, contra Postgres real.

Oito atores contra as oito rotas da escala, na unidade A do cenário: permitido onde o mapa de papéis
da Stage 4.5 concede (ADR 4.5.0001; concept §4.4), 403 de identity com o corpo **constante**
no resto. O dono e o gerente membro gerenciam; o RH membro lê e vê a própria; o funcionário
membro só vê a própria; o gerente e o funcionário de **outra** unidade, o dono de **outro**
restaurante e o `platform_admin` são negados em tudo.

A autorização da **rota** é provada pelo teste de borda com espião (CA14, unitário): aqui a
decisão é a de ponta a ponta — rota e use case juntos.

**As duas rotas da configuração** (Stage 4.8, ADR 4.8.0001 §4) são do restaurante, não da
unidade A: gravar é só do dono; ler é de todo papel do restaurante, membro da unidade A ou não
(issue #319, nota de 2026-12-27 no §4). O dono de **outro** restaurante alcança as duas, mas
sobre o **próprio** restaurante, porque o tenant vem do token (ADR 0.0.0005). Que ele não
alcança a configuração deste restaurante é provado em `test_scheduling_settings_flow.py`.
"""

from collections.abc import Awaitable, Callable
from http import HTTPStatus

import pytest
from fastapi.routing import APIRoute
from httpx import AsyncClient, Response

from restaurant_hub.features.scheduling.adapters.inbound.http.router import (
    router as scheduling_router,
)
from tests.e2e.features.identity.conftest import login_do_dono
from tests.e2e.features.scheduling.conftest import (
    API,
    DOMINGO,
    SEGUNDA,
    SENHA_PADRAO,
    Escala,
    auth,
    criar_escala,
    fazer_login,
)
from tests.e2e.features.staff.conftest import ADMIN_EMAIL
from tests.fakes.shared.recording_email_sender import RecordingEmailSender

pytestmark = pytest.mark.e2e

_CORPO_403 = {"detail": "acesso negado", "type": "forbidden"}
_OUTRA_SEMANA = "2030-01-14"

Rota = Callable[[AsyncClient, Escala, str, dict[str, str]], Awaitable[Response]]


async def _s1(client: AsyncClient, escala: Escala, sid: str, h: dict[str, str]) -> Response:
    return await client.post(
        f"{API}/units/{escala.unidade}/schedules", json={"first_day": _OUTRA_SEMANA}, headers=h
    )


async def _s2(client: AsyncClient, escala: Escala, sid: str, h: dict[str, str]) -> Response:
    return await client.get(f"{API}/units/{escala.unidade}/schedules/{sid}", headers=h)


async def _s3(client: AsyncClient, escala: Escala, sid: str, h: dict[str, str]) -> Response:
    return await client.post(
        f"{API}/units/{escala.unidade}/schedules/{sid}/evaluations",
        json={"expected_version": 1, "operations": []},
        headers=h,
    )


async def _s4(client: AsyncClient, escala: Escala, sid: str, h: dict[str, str]) -> Response:
    return await client.post(
        f"{API}/units/{escala.unidade}/schedules/{sid}/publications",
        json={"expected_version": 1, "operations": []},
        headers=h,
    )


async def _s5(client: AsyncClient, escala: Escala, sid: str, h: dict[str, str]) -> Response:
    return await client.get(
        f"{API}/units/{escala.unidade}/calendar",
        params={"first_day": SEGUNDA, "last_day": DOMINGO},
        headers=h,
    )


async def _s6(client: AsyncClient, escala: Escala, sid: str, h: dict[str, str]) -> Response:
    return await client.get(
        f"{API}/units/{escala.unidade}/schedules", params={"before": "2030-12-31"}, headers=h
    )


async def _s7(client: AsyncClient, escala: Escala, sid: str, h: dict[str, str]) -> Response:
    return await client.get(
        f"{API}/units/{escala.unidade}/my-schedule",
        params={"first_day": SEGUNDA, "last_day": DOMINGO},
        headers=h,
    )


async def _s8(client: AsyncClient, escala: Escala, sid: str, h: dict[str, str]) -> Response:
    return await client.post(
        f"{API}/units/{escala.unidade}/schedules/{sid}/autofill-preview",
        json={"expected_version": 1},
        headers=h,
    )


async def _c1(client: AsyncClient, escala: Escala, sid: str, h: dict[str, str]) -> Response:
    return await client.get(f"{API}/scheduling-settings", headers=h)


async def _c2(client: AsyncClient, escala: Escala, sid: str, h: dict[str, str]) -> Response:
    lida = await client.get(f"{API}/scheduling-settings", headers=auth(escala.base.owner))
    corpo = {k: v for k, v in lida.json().items() if k != "version"}
    return await client.put(
        f"{API}/scheduling-settings", json={**corpo, "expected_version": 0}, headers=h
    )


ROTAS: dict[str, tuple[Rota, HTTPStatus]] = {
    "S1 criar": (_s1, HTTPStatus.CREATED),
    "S2 ler": (_s2, HTTPStatus.OK),
    "S3 avaliar": (_s3, HTTPStatus.OK),
    "S4 publicar": (_s4, HTTPStatus.OK),
    "S5 calendario": (_s5, HTTPStatus.OK),
    "S6 anteriores": (_s6, HTTPStatus.OK),
    "S7 minha escala": (_s7, HTTPStatus.OK),
    "S8 previa do auto-preenchimento": (_s8, HTTPStatus.OK),
    "C1 ler configuracao": (_c1, HTTPStatus.OK),
    "C2 gravar configuracao": (_c2, HTTPStatus.OK),
}

_TODAS = frozenset(ROTAS)
_LER = frozenset({"S2 ler", "S5 calendario", "S6 anteriores"})
_PROPRIA = frozenset({"S7 minha escala"})
_LER_CONFIGURACAO = frozenset({"C1 ler configuracao"})
_CONFIGURACAO = _LER_CONFIGURACAO | {"C2 gravar configuracao"}

# A matriz da §4.4 do concept, transcrita (não derivada do mapa de papéis); a leitura da
# configuração por todo papel do restaurante, da issue #319.
PERMITIDAS: dict[str, frozenset[str]] = {
    "dono": _TODAS,
    "gerente membro": _TODAS - {"C2 gravar configuracao"},
    "gerente de outra unidade": _LER_CONFIGURACAO,
    "rh membro": _LER | _PROPRIA | _LER_CONFIGURACAO,
    "funcionario membro": _PROPRIA | _LER_CONFIGURACAO,
    "funcionario de outra unidade": _LER_CONFIGURACAO,
    "dono de outro restaurante": _CONFIGURACAO,  # a do próprio restaurante
    "platform_admin": frozenset(),
}


async def _gerente_da_unidade_b(client: AsyncClient, escala: Escala) -> dict:
    resposta = await client.post(
        f"{API}/users",
        json={
            "email": "gerente-b@cantina.com",
            "password": SENHA_PADRAO,
            "role": "manager",
            "unit_ids": [escala.base.unidade_b],
        },
        headers=auth(escala.base.owner),
    )
    assert resposta.status_code == HTTPStatus.CREATED, resposta.text
    return await fazer_login(client, "gerente-b@cantina.com")


async def _dono_de_outro_restaurante(client: AsyncClient, caixa: RecordingEmailSender) -> dict:
    admin = await fazer_login(client, ADMIN_EMAIL)
    resposta = await client.post(
        f"{API}/restaurants",
        json={"name": "Outro Restaurante", "owner": {"email": "dono@outro.com"}},
        headers=auth(admin),
    )
    assert resposta.status_code == HTTPStatus.CREATED, resposta.text
    return await login_do_dono(client, caixa, "dono@outro.com")


async def _tokens(  # noqa: PLR0911 — um ramo por ator da matriz
    ator: str, client: AsyncClient, escala: Escala, caixa: RecordingEmailSender
) -> dict:
    match ator:
        case "dono":
            return escala.base.owner
        case "gerente membro":
            return escala.base.manager
        case "gerente de outra unidade":
            return await _gerente_da_unidade_b(client, escala)
        case "rh membro":
            return escala.hr
        case "funcionario membro":
            return escala.ana
        case "funcionario de outra unidade":
            return escala.caio
        case "dono de outro restaurante":
            return await _dono_de_outro_restaurante(client, caixa)
        case "platform_admin":
            return await fazer_login(client, ADMIN_EMAIL)
    raise AssertionError(ator)


# Cada rota da matriz e o par (método, caminho) do router que ela exercita.
_ENDERECOS: dict[str, tuple[str, str]] = {
    "S1 criar": ("POST", "/units/{unit_id}/schedules"),
    "S2 ler": ("GET", "/units/{unit_id}/schedules/{schedule_id}"),
    "S3 avaliar": ("POST", "/units/{unit_id}/schedules/{schedule_id}/evaluations"),
    "S4 publicar": ("POST", "/units/{unit_id}/schedules/{schedule_id}/publications"),
    "S5 calendario": ("GET", "/units/{unit_id}/calendar"),
    "S6 anteriores": ("GET", "/units/{unit_id}/schedules"),
    "S7 minha escala": ("GET", "/units/{unit_id}/my-schedule"),
    "S8 previa do auto-preenchimento": (
        "POST",
        "/units/{unit_id}/schedules/{schedule_id}/autofill-preview",
    ),
    "C1 ler configuracao": ("GET", "/scheduling-settings"),
    "C2 gravar configuracao": ("PUT", "/scheduling-settings"),
}


def test_a_matriz_e_total_sobre_o_router_de_scheduling() -> None:
    """Uma rota nova no router reprova aqui até entrar na matriz."""
    rotas = {
        (metodo, rota.path)
        for rota in scheduling_router.routes
        if isinstance(rota, APIRoute)
        for metodo in rota.methods
    }
    assert set(_ENDERECOS) == set(ROTAS)
    assert set(_ENDERECOS.values()) == rotas
    assert len(PERMITIDAS) == 8  # noqa: PLR2004
    assert all(permitidas <= _TODAS for permitidas in PERMITIDAS.values())


@pytest.mark.parametrize("rota", sorted(ROTAS))
@pytest.mark.parametrize("ator", sorted(PERMITIDAS))
async def test_ca2_matriz_papel_por_rota(
    client: AsyncClient,
    escala: Escala,
    caixa_de_entrada: RecordingEmailSender,
    ator: str,
    rota: str,
) -> None:
    sid = await criar_escala(client, auth(escala.base.manager), escala.unidade)
    tokens = await _tokens(ator, client, escala, caixa_de_entrada)
    chamar, sucesso = ROTAS[rota]

    resposta = await chamar(client, escala, sid, auth(tokens))

    if rota in PERMITIDAS[ator]:
        assert resposta.status_code == sucesso, resposta.text
    else:
        assert resposta.status_code == HTTPStatus.FORBIDDEN, resposta.text
        assert resposta.json() == _CORPO_403


_ESCRITAS = sorted(_TODAS - _LER - _PROPRIA - _CONFIGURACAO)


async def test_rh_cria_e_convida_gerente_e_segue_sem_escrever_na_escala(
    client: AsyncClient, escala: Escala
) -> None:
    """Issue #269 — o RH volta a criar e convidar `manager`, e continua fora da escrita de escala.

    As duas metades no mesmo cenário, contra Postgres real: `POST /users` e
    `POST /users/invitations` com papel `manager` respondem 201 ao RH; as rotas de escrita
    (criar, avaliar, publicar) seguem 403 com o corpo constante — o RH **não** ganhou
    `manage_schedule` (ADR 3.4.0006 §1). E o RH continua sem criar `owner`: a isenção é só
    da permissão de escala.
    """
    rh = auth(escala.hr)
    criado = await client.post(
        f"{API}/users",
        json={
            "email": "gerente-do-rh@cantina.com",
            "password": SENHA_PADRAO,
            "role": "manager",
            "unit_ids": [escala.unidade],
        },
        headers=rh,
    )
    assert criado.status_code == HTTPStatus.CREATED, criado.text
    assert criado.json()["role"] == "manager"

    convidado = await client.post(
        f"{API}/users/invitations",
        json={
            "email": "gerente-convidado@cantina.com",
            "role": "manager",
            "unit_ids": [escala.unidade],
        },
        headers=rh,
    )
    assert convidado.status_code == HTTPStatus.CREATED, convidado.text

    dono = await client.post(
        f"{API}/users",
        json={
            "email": "dono-pelo-rh@cantina.com",
            "password": SENHA_PADRAO,
            "role": "owner",
            "unit_ids": [escala.unidade],
        },
        headers=rh,
    )
    assert dono.status_code == HTTPStatus.FORBIDDEN, dono.text

    sid = await criar_escala(client, auth(escala.base.manager), escala.unidade)
    for rota in _ESCRITAS:
        chamar, _ = ROTAS[rota]
        resposta = await chamar(client, escala, sid, rh)
        assert resposta.status_code == HTTPStatus.FORBIDDEN, (rota, resposta.text)
        assert resposta.json() == _CORPO_403
