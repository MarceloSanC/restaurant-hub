"""Os módulos ligados do restaurante, pela API real (Stage 13.6, ADR 13.6.0001)."""

from http import HTTPStatus
from typing import Any

import pytest
from httpx import AsyncClient, Response

from restaurant_hub.features.identity.domain.entities.user import User
from tests.e2e.features.identity.conftest import (
    ADMIN_EMAIL,
    API,
    ativar_conta,
    auth,
    corpo_tenant,
    fazer_login,
    login_do_dono,
)
from tests.fakes.shared.recording_email_sender import RecordingEmailSender

pytestmark = [pytest.mark.e2e]

_ROTA = f"{API}/module-settings"
_DEFAULT = {
    "scheduling": True,
    "timeclock": True,
    "inventory": True,
    "pos": False,
    "ordering": False,
    "delivery": False,
    "hub": True,
}


async def _provisionar(client: AsyncClient, admin: dict[str, Any], nome: str, email: str) -> str:
    resposta = await client.post(
        f"{API}/restaurants", json=corpo_tenant(nome, email), headers=auth(admin)
    )
    assert resposta.status_code == HTTPStatus.CREATED, resposta.text
    return str(resposta.json()["id"])


@pytest.fixture
async def admin(client: AsyncClient, admin_semeado: User) -> dict[str, Any]:
    return await fazer_login(client, ADMIN_EMAIL)


@pytest.fixture
async def restaurante(client: AsyncClient, admin: dict[str, Any]) -> str:
    return await _provisionar(client, admin, "Cantina", "dono-a@x.com")


@pytest.fixture
async def dono(
    client: AsyncClient, restaurante: str, caixa_de_entrada: RecordingEmailSender
) -> dict[str, Any]:
    return await login_do_dono(client, caixa_de_entrada, "dono-a@x.com")


async def _gravar(
    client: AsyncClient, tokens: dict[str, Any], versao: object, **mudancas: object
) -> Response:
    corpo = {"modules": {**_DEFAULT, **mudancas}, "expected_version": versao}
    return await client.put(_ROTA, json=corpo, headers=auth(tokens))


async def _ler(client: AsyncClient, tokens: dict[str, Any]) -> dict[str, Any]:
    resposta = await client.get(_ROTA, headers=auth(tokens))
    assert resposta.status_code == HTTPStatus.OK, resposta.text
    return dict(resposta.json())


async def test_o_dono_liga_e_desliga_e_a_edicao_velha_e_recusada(
    client: AsyncClient, dono: dict[str, Any]
) -> None:
    assert await _ler(client, dono) == {"modules": _DEFAULT, "version": 0}

    gravada = await _gravar(client, dono, 0, pos=True, hub=False)

    esperado = {"modules": {**_DEFAULT, "pos": True, "hub": False}, "version": 1}
    assert gravada.status_code == HTTPStatus.OK, gravada.text
    assert gravada.json() == esperado

    velha = await _gravar(client, dono, 0, delivery=True)

    assert velha.status_code == HTTPStatus.CONFLICT
    assert (velha.json()["expected_version"], velha.json()["current_version"]) == (0, 1)
    assert await _ler(client, dono) == esperado


async def test_todo_papel_le_e_so_o_dono_grava(
    client: AsyncClient, dono: dict[str, Any], caixa_de_entrada: RecordingEmailSender
) -> None:
    """As contas nascem sem unidade: a permissão é do restaurante e não pede vínculo."""
    await _gravar(client, dono, 0, timeclock=False)
    for papel in ("manager", "hr", "employee"):
        email = f"{papel}@x.com"
        convite = await client.post(
            f"{API}/users/invitations",
            json={"email": email, "role": papel, "unit_ids": []},
            headers=auth(dono),
        )
        assert convite.status_code == HTTPStatus.CREATED, convite.text
        await ativar_conta(client, caixa_de_entrada, email)
        tokens = await fazer_login(client, email)

        assert (await _ler(client, tokens))["modules"]["timeclock"] is False, papel
        recusa = await _gravar(client, tokens, 1)
        assert recusa.status_code == HTTPStatus.FORBIDDEN, papel

    assert (await _ler(client, dono))["version"] == 1


async def test_o_admin_so_alcanca_agindo_como_dono(
    client: AsyncClient, admin: dict[str, Any], restaurante: str, dono: dict[str, Any]
) -> None:
    assert (await client.get(_ROTA, headers=auth(admin))).status_code == HTTPStatus.FORBIDDEN
    assert (await _gravar(client, admin, 0)).status_code == HTTPStatus.FORBIDDEN

    acesso = await client.post(
        f"{API}/auth/impersonation", json={"restaurant_id": restaurante}, headers=auth(admin)
    )
    assert acesso.status_code == HTTPStatus.OK, acesso.text
    gravada = await _gravar(client, acesso.json(), 0, delivery=True)

    assert gravada.status_code == HTTPStatus.OK, gravada.text
    assert (await _ler(client, dono))["modules"]["delivery"] is True


async def test_um_restaurante_nao_ve_nem_muda_o_outro(
    client: AsyncClient,
    admin: dict[str, Any],
    dono: dict[str, Any],
    caixa_de_entrada: RecordingEmailSender,
) -> None:
    await _provisionar(client, admin, "Bar", "dono-b@x.com")
    dono_b = await login_do_dono(client, caixa_de_entrada, "dono-b@x.com")

    await _gravar(client, dono, 0, hub=False)

    assert await _ler(client, dono_b) == {"modules": _DEFAULT, "version": 0}


@pytest.mark.parametrize(
    ("versao", "mudancas"),
    [
        (0, {"billing": True}),
        (0, {"scheduling": False}),
        (0, {"hub": "sim"}),
        (0, {"hub": None}),
        (-1, {}),
        ("0", {}),
        (2**31, {}),
    ],
)
async def test_corpo_invalido_e_422_e_nao_grava(
    client: AsyncClient, dono: dict[str, Any], versao: object, mudancas: dict[str, object]
) -> None:
    resposta = await _gravar(client, dono, versao, **mudancas)

    assert resposta.status_code == HTTPStatus.UNPROCESSABLE_ENTITY, resposta.text
    assert (await _ler(client, dono))["version"] == 0


async def test_modulo_faltando_no_corpo_e_422(client: AsyncClient, dono: dict[str, Any]) -> None:
    escolha = {nome: ligado for nome, ligado in _DEFAULT.items() if nome != "pos"}

    resposta = await client.put(
        _ROTA, json={"modules": escolha, "expected_version": 0}, headers=auth(dono)
    )

    assert resposta.status_code == HTTPStatus.UNPROCESSABLE_ENTITY
    assert "pos" in resposta.json()["detail"]


async def test_desligar_nao_fecha_as_rotas_do_modulo(
    client: AsyncClient, dono: dict[str, Any], restaurante: str
) -> None:
    """O limite declarado no ADR 13.6.0001 §4: o estoque desligado responde."""
    unidade = await client.post(
        f"{API}/restaurants/{restaurante}/units", json={"name": "Centro"}, headers=auth(dono)
    )
    await _gravar(client, dono, 0, inventory=False)
    assert (await _ler(client, dono))["modules"]["inventory"] is False

    estoque = await client.get(f"{API}/units/{unidade.json()['id']}/stock", headers=auth(dono))

    assert estoque.status_code == HTTPStatus.OK, estoque.text
