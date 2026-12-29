"""O link de entrega em mãos emitido de novo, pela API real (issue #451, ADR 0.0.0040)."""

from http import HTTPStatus
from urllib.parse import parse_qs, urlparse

import pytest
from httpx import AsyncClient, Response

from restaurant_hub.features.identity.domain.entities.user import User
from tests.e2e.features.identity.conftest import (
    ADMIN_EMAIL,
    API,
    SENHA_PADRAO,
    auth,
    corpo_tenant,
    fazer_login,
    login_do_dono,
    token_do_convite,
)
from tests.fakes.shared.recording_email_sender import RecordingEmailSender

pytestmark = [pytest.mark.e2e]


async def _definir_senha(client: AsyncClient, token: str) -> Response:
    return await client.post(
        f"{API}/auth/password", json={"token": token, "password": SENHA_PADRAO}
    )


def _token(link: str) -> str:
    return parse_qs(urlparse(link).query)["token"][0]


async def test_o_link_novo_vale_uma_vez_e_o_anterior_deixa_de_valer(
    client: AsyncClient, admin_semeado: User, caixa_de_entrada: RecordingEmailSender
) -> None:
    admin = auth(await fazer_login(client, ADMIN_EMAIL))
    ids = {}
    for nome, email in (("Cantina", "dono@x.com"), ("Zeca", "outro@x.com")):
        criado = await client.post(
            f"{API}/restaurants", json=corpo_tenant(nome, email), headers=admin
        )
        ids[email] = criado.json()["id"]
    dono = auth(await login_do_dono(client, caixa_de_entrada, "dono@x.com"))
    outro = auth(await login_do_dono(client, caixa_de_entrada, "outro@x.com"))
    unidade = await client.post(
        f"{API}/restaurants/{ids['dono@x.com']}/units", json={"name": "Centro"}, headers=dono
    )
    convidado = await client.post(
        f"{API}/users/invitations",
        json={"email": "func@x.com", "role": "employee", "unit_ids": [unidade.json()["id"]]},
        headers=dono,
    )
    assert convidado.status_code == HTTPStatus.CREATED, convidado.text
    endereco = f"{API}/users/{convidado.json()['id']}/setup-link"
    primeiro = token_do_convite(caixa_de_entrada, "func@x.com")
    enviados = len(caixa_de_entrada.sent)

    recusado = await client.post(endereco, headers=outro)
    respostas = [await client.post(endereco, headers=dono) for _ in range(2)]

    assert recusado.status_code == HTTPStatus.FORBIDDEN
    for resposta in respostas:
        assert resposta.status_code == HTTPStatus.OK, resposta.text
        assert set(resposta.json()) == {"setup_link"}
        assert resposta.headers["cache-control"] == "no-store"
        assert resposta.headers["pragma"] == "no-cache"
    segundo, terceiro = (_token(r.json()["setup_link"]) for r in respostas)
    # Em mãos: nenhum e-mail sai.
    assert len(caixa_de_entrada.sent) == enviados
    for morto in (primeiro, segundo):
        assert (await _definir_senha(client, morto)).status_code == HTTPStatus.UNAUTHORIZED
    assert (await _definir_senha(client, terceiro)).status_code == HTTPStatus.NO_CONTENT
    assert (await fazer_login(client, "func@x.com"))["access_token"]
    # Com a senha definida, não há link a emitir.
    assert (await client.post(endereco, headers=dono)).status_code == HTTPStatus.CONFLICT


async def test_o_admin_como_dono_nao_recebe_o_link_de_um_dono(
    client: AsyncClient, admin_semeado: User, caixa_de_entrada: RecordingEmailSender
) -> None:
    admin = auth(await fazer_login(client, ADMIN_EMAIL))
    criado = await client.post(
        f"{API}/restaurants", json=corpo_tenant("Cantina", "dono@x.com"), headers=admin
    )
    corpo = criado.json()
    acesso = await client.post(
        f"{API}/auth/impersonation", json={"restaurant_id": corpo["id"]}, headers=admin
    )
    assert acesso.status_code == HTTPStatus.OK, acesso.text
    como_dono = auth(acesso.json())

    recusado = await client.post(
        f"{API}/users/{corpo['owner']['id']}/setup-link", headers=como_dono
    )

    assert recusado.status_code == HTTPStatus.FORBIDDEN
    convite = token_do_convite(caixa_de_entrada, "dono@x.com")
    assert (await _definir_senha(client, convite)).status_code == HTTPStatus.NO_CONTENT
