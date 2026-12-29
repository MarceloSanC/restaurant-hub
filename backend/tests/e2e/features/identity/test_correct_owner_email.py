"""O e-mail do dono digitado errado, consertado pela plataforma — pela API real (issue #451).

ADR 0.0.0040, critério da issue #172: o convite chega ao endereço certo sem restaurante nem conta
órfãos, e o link do endereço errado deixa de valer, inclusive o que ele pediu pela rota pública.
"""

from http import HTTPStatus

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


async def test_o_convite_chega_ao_endereco_certo_e_o_link_errado_morre(
    client: AsyncClient, admin_semeado: User, caixa_de_entrada: RecordingEmailSender
) -> None:
    admin = auth(await fazer_login(client, ADMIN_EMAIL))
    provisionado = await client.post(
        f"{API}/restaurants", json=corpo_tenant("Cantina", "errado@x.com"), headers=admin
    )
    assert provisionado.status_code == HTTPStatus.CREATED, provisionado.text
    link_errado = token_do_convite(caixa_de_entrada, "errado@x.com")
    # Quem recebeu o convite errado também pede uma redefinição, pela rota pública.
    await client.post(f"{API}/auth/password-reset-requests", json={"email": "errado@x.com"})
    redefinicao_errada = token_do_convite(caixa_de_entrada, "errado@x.com")
    assert redefinicao_errada != link_errado

    # A plataforma acha o dono pendente no diretório.
    (restaurante,) = (await client.get(f"{API}/platform/restaurants", headers=admin)).json()
    (dono,) = restaurante["owners"]
    assert dono == {
        "id": provisionado.json()["owner"]["id"],
        "email": "errado@x.com",
        "name": None,
        "status": "pending",
    }
    endereco = f"{API}/restaurants/{restaurante['id']}/owners/{dono['id']}"
    corrigido = await client.patch(endereco, json={"email": "Certo@x.com"}, headers=admin)

    assert corrigido.status_code == HTTPStatus.OK, corrigido.text
    assert corrigido.json() == provisionado.json()["owner"] | {"email": "certo@x.com"}
    for morto in (link_errado, redefinicao_errada):
        assert (await _definir_senha(client, morto)).status_code == HTTPStatus.UNAUTHORIZED
    tokens = await login_do_dono(client, caixa_de_entrada, "certo@x.com")
    assert (await client.get(f"{API}/me", headers=auth(tokens))).json()["restaurant"] == {
        "id": restaurante["id"],
        "name": "Cantina",
    }
    # Nada órfão: um restaurante, um dono.
    (depois,) = (await client.get(f"{API}/platform/restaurants", headers=admin)).json()
    assert [(o["email"], o["status"]) for o in depois["owners"]] == [("certo@x.com", "active")]

    # Com a senha definida, a plataforma não mexe mais no e-mail.
    recusado = await client.patch(endereco, json={"email": "outro@x.com"}, headers=admin)
    assert recusado.status_code == HTTPStatus.CONFLICT, recusado.text


async def test_as_recusas_da_correcao(
    client: AsyncClient, admin_semeado: User, caixa_de_entrada: RecordingEmailSender
) -> None:
    admin = auth(await fazer_login(client, ADMIN_EMAIL))
    donos = {}
    for nome, email in (("Cantina", "a@x.com"), ("Zeca", "b@x.com")):
        criado = await client.post(
            f"{API}/restaurants", json=corpo_tenant(nome, email), headers=admin
        )
        donos[email] = (criado.json()["id"], criado.json()["owner"]["id"])
    dono_b = auth(await login_do_dono(client, caixa_de_entrada, "b@x.com"))
    rest_a, dono_a = donos["a@x.com"]
    rest_b, _ = donos["b@x.com"]

    async def corrigir(restaurante: str, conta: str, email: str, quem: dict[str, str]) -> Response:
        return await client.patch(
            f"{API}/restaurants/{restaurante}/owners/{conta}", json={"email": email}, headers=quem
        )

    ocupado = await corrigir(rest_a, dono_a, "b@x.com", admin)
    convidar_ocupado = await client.post(
        f"{API}/restaurants/{rest_a}/owners", json={"email": "b@x.com"}, headers=admin
    )
    de_outro = await corrigir(rest_b, dono_a, "certo@x.com", admin)
    pelo_dono = await corrigir(rest_a, dono_a, "certo@x.com", dono_b)

    # O e-mail de outra conta responde o que o convite de dono já responde, e nada além.
    assert ocupado.status_code == HTTPStatus.CONFLICT
    assert (ocupado.status_code, ocupado.json()) == (
        convidar_ocupado.status_code,
        convidar_ocupado.json(),
    )
    assert de_outro.status_code == HTTPStatus.NOT_FOUND
    assert pelo_dono.status_code == HTTPStatus.FORBIDDEN
