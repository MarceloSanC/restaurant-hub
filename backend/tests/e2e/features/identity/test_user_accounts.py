"""Listar as contas e editar papel e unidades, pela API real (issue #328, ADR 0.0.0035).

O grafo de produção contra o Postgres da worktree: o convite pendente que vira conta
ativa, o que cada papel vê e edita, as recusas de corpo constante entre restaurantes, e a
sessão que cai quando o acesso diminui.
"""

from dataclasses import dataclass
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

_CAMPOS = {"id", "email", "role", "tenant_id", "unit_ids", "status"}


@dataclass
class _Cenario:
    """Restaurante A com dono, gerente (Centro) e funcionário (Centro); B só com dono."""

    caixa: RecordingEmailSender
    admin: dict[str, Any]
    dono: dict[str, Any]
    dono_b: dict[str, Any]
    rest_a: str
    centro: str
    praia: str
    unidade_b: str
    ids: dict[str, str]


async def _criado(resposta: Response) -> dict[str, Any]:
    assert resposta.status_code == HTTPStatus.CREATED, resposta.text
    return dict(resposta.json())


async def _convidar(
    client: AsyncClient, tokens: dict[str, Any], email: str, role: str, unidades: list[str]
) -> str:
    resposta = await client.post(
        f"{API}/users/invitations",
        json={"email": email, "role": role, "unit_ids": unidades},
        headers=auth(tokens),
    )
    return str((await _criado(resposta))["id"])


async def _listar(client: AsyncClient, tokens: dict[str, Any]) -> list[dict[str, Any]]:
    resposta = await client.get(f"{API}/users", headers=auth(tokens))
    assert resposta.status_code == HTTPStatus.OK, resposta.text
    return list(resposta.json())


async def _editar(
    client: AsyncClient, tokens: dict[str, Any], user_id: str, **corpo: object
) -> Response:
    return await client.patch(f"{API}/users/{user_id}", json=corpo, headers=auth(tokens))


@pytest.fixture
async def cenario(
    client: AsyncClient, admin_semeado: User, caixa_de_entrada: RecordingEmailSender
) -> _Cenario:
    admin = await fazer_login(client, ADMIN_EMAIL)
    restaurantes = {}
    for nome, email in (("Cantina", "dono-a@x.com"), ("Bar", "dono-b@x.com")):
        resposta = await client.post(
            f"{API}/restaurants", json=corpo_tenant(nome, email), headers=auth(admin)
        )
        restaurantes[email] = str((await _criado(resposta))["id"])
    dono = await login_do_dono(client, caixa_de_entrada, "dono-a@x.com")
    dono_b = await login_do_dono(client, caixa_de_entrada, "dono-b@x.com")
    unidades = {}
    for nome, tokens, restaurante in (
        ("Centro", dono, restaurantes["dono-a@x.com"]),
        ("Praia", dono, restaurantes["dono-a@x.com"]),
        ("Sé", dono_b, restaurantes["dono-b@x.com"]),
    ):
        resposta = await client.post(
            f"{API}/restaurants/{restaurante}/units", json={"name": nome}, headers=auth(tokens)
        )
        unidades[nome] = str((await _criado(resposta))["id"])
    ids = {
        "gerente@x.com": await _convidar(
            client, dono, "gerente@x.com", "manager", [unidades["Centro"]]
        ),
        "func@x.com": await _convidar(client, dono, "func@x.com", "employee", [unidades["Centro"]]),
    }
    await ativar_conta(client, caixa_de_entrada, "gerente@x.com")
    ids |= {c["email"]: c["id"] for t in (dono, dono_b) for c in await _listar(client, t)}
    return _Cenario(
        caixa=caixa_de_entrada,
        admin=admin,
        dono=dono,
        dono_b=dono_b,
        rest_a=restaurantes["dono-a@x.com"],
        centro=unidades["Centro"],
        praia=unidades["Praia"],
        unidade_b=unidades["Sé"],
        ids=ids,
    )


async def test_a_listagem_mostra_quem_ja_aceitou_e_nenhuma_credencial(
    client: AsyncClient, cenario: _Cenario
) -> None:
    contas = await _listar(client, cenario.dono)

    assert [(c["email"], c["role"], c["status"], c["unit_ids"]) for c in contas] == [
        ("dono-a@x.com", "owner", "active", []),
        ("func@x.com", "employee", "pending", [cenario.centro]),
        ("gerente@x.com", "manager", "active", [cenario.centro]),
    ]
    # Conjunto exato: hash, token ou link que aparecesse numa conta reprova aqui.
    assert all(set(c) == _CAMPOS for c in contas)
    assert {c["tenant_id"] for c in contas} == {cenario.rest_a}

    await ativar_conta(client, cenario.caixa, "func@x.com")
    assert {c["status"] for c in await _listar(client, cenario.dono)} == {"active"}


async def test_cada_papel_ve_o_que_alcanca(client: AsyncClient, cenario: _Cenario) -> None:
    await _convidar(client, cenario.dono, "praia@x.com", "employee", [cenario.praia])
    await ativar_conta(client, cenario.caixa, "func@x.com")
    gerente = await fazer_login(client, "gerente@x.com")
    funcionario = await fazer_login(client, "func@x.com")

    assert [c["email"] for c in await _listar(client, gerente)] == ["func@x.com", "gerente@x.com"]
    assert [c["email"] for c in await _listar(client, cenario.dono_b)] == ["dono-b@x.com"]
    recusa = await client.get(f"{API}/users", headers=auth(funcionario))
    assert recusa.status_code == HTTPStatus.FORBIDDEN


async def test_editar_muda_o_acesso_na_requisicao_seguinte_e_derruba_as_sessoes(
    client: AsyncClient, cenario: _Cenario
) -> None:
    gerente = await fazer_login(client, "gerente@x.com")
    assert len(await _listar(client, gerente)) > 0

    resposta = await _editar(
        client,
        cenario.dono,
        cenario.ids["gerente@x.com"],
        role="employee",
        unit_ids=[cenario.praia],
    )

    assert resposta.status_code == HTTPStatus.OK, resposta.text
    assert set(resposta.json()) == _CAMPOS
    assert (resposta.json()["role"], resposta.json()["unit_ids"]) == ("employee", [cenario.praia])
    # O access token ainda não venceu, e o papel novo já vale.
    antes_do_vencimento = await client.get(f"{API}/users", headers=auth(gerente))
    assert antes_do_vencimento.status_code == HTTPStatus.FORBIDDEN
    renovacao = await client.post(
        f"{API}/auth/refresh", json={"refresh_token": gerente["refresh_token"]}
    )
    assert renovacao.status_code == HTTPStatus.UNAUTHORIZED
    # A conta continua entrando com a mesma senha.
    await fazer_login(client, "gerente@x.com")


async def test_acesso_que_aumenta_nao_derruba_a_sessao(
    client: AsyncClient, cenario: _Cenario
) -> None:
    gerente = await fazer_login(client, "gerente@x.com")

    resposta = await _editar(
        client,
        cenario.dono,
        cenario.ids["gerente@x.com"],
        unit_ids=[cenario.centro, cenario.praia],
    )

    assert resposta.status_code == HTTPStatus.OK, resposta.text
    renovacao = await client.post(
        f"{API}/auth/refresh", json={"refresh_token": gerente["refresh_token"]}
    )
    assert renovacao.status_code == HTTPStatus.OK


async def test_toda_recusa_de_permissao_tem_o_mesmo_corpo(
    client: AsyncClient, cenario: _Cenario
) -> None:
    """Conta alheia, inexistente, papel que não se concede e unidade que não se vê: quem
    pede não distingue uma da outra."""
    gerente = await fazer_login(client, "gerente@x.com")
    func = cenario.ids["func@x.com"]

    recusas = [
        await _editar(client, cenario.dono, cenario.ids["dono-b@x.com"], role="employee"),
        await _editar(client, cenario.dono, "conta-que-nao-existe", role="employee"),
        await _editar(client, cenario.dono, func, unit_ids=[cenario.unidade_b]),
        await _editar(client, cenario.dono, func, unit_ids=["unidade-que-nao-existe"]),
        await _editar(client, cenario.dono, func, role="platform_admin"),
        await _editar(client, gerente, func, role="owner"),
        await _editar(client, gerente, cenario.ids["dono-a@x.com"], role="employee"),
        await _editar(client, gerente, func, unit_ids=[cenario.centro, cenario.praia]),
    ]

    assert {r.status_code for r in recusas} == {HTTPStatus.FORBIDDEN}
    assert len({r.content for r in recusas}) == 1
    depois = {c["email"]: c["role"] for c in await _listar(client, cenario.dono)}
    assert depois == {
        "dono-a@x.com": "owner",
        "func@x.com": "employee",
        "gerente@x.com": "manager",
    }


async def test_o_proprio_acesso_e_o_unico_dono_respondem_409(
    client: AsyncClient, cenario: _Cenario
) -> None:
    acesso = await client.post(
        f"{API}/auth/impersonation",
        json={"restaurant_id": cenario.rest_a},
        headers=auth(cenario.admin),
    )
    como_dono = dict(acesso.json())
    dono_a = cenario.ids["dono-a@x.com"]

    proprio = await _editar(client, cenario.dono, dono_a, role="manager", unit_ids=[cenario.centro])
    ultimo = await _editar(client, como_dono, dono_a, role="manager", unit_ids=[cenario.centro])

    assert (proprio.status_code, ultimo.status_code) == (HTTPStatus.CONFLICT, HTTPStatus.CONFLICT)
    assert proprio.json() != ultimo.json()

    # Com um segundo dono ativo, o admin agindo como dono rebaixa o primeiro (ADR 0.0.0029).
    promovido = await _editar(client, como_dono, cenario.ids["gerente@x.com"], role="owner")
    assert promovido.status_code == HTTPStatus.OK, promovido.text
    rebaixado = await _editar(client, como_dono, dono_a, role="manager", unit_ids=[cenario.centro])
    assert rebaixado.status_code == HTTPStatus.OK, rebaixado.text


@pytest.mark.parametrize(
    "corpo",
    [
        {},
        {"role": None, "unit_ids": None},
        {"role": "chefe"},
        {"unit_ids": ["a\x00b"]},
        {"unit_ids": "centro"},
    ],
)
async def test_corpo_invalido_responde_422(
    client: AsyncClient, cenario: _Cenario, corpo: dict[str, Any]
) -> None:
    resposta = await _editar(client, cenario.dono, cenario.ids["func@x.com"], **corpo)

    assert resposta.status_code == HTTPStatus.UNPROCESSABLE_ENTITY


async def test_id_de_conta_com_byte_nul_responde_422(
    client: AsyncClient, cenario: _Cenario
) -> None:
    resposta = await _editar(client, cenario.dono, "a%00b", role="employee")

    assert resposta.status_code == HTTPStatus.UNPROCESSABLE_ENTITY
