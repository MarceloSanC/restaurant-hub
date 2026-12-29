"""Listar as contas, editar papel e unidades, desativar e reativar, pela API real.

Issues #328 (ADR 0.0.0035) e #259 (ADR 0.0.0036).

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
    SENHA_PADRAO,
    ativar_conta,
    auth,
    corpo_tenant,
    fazer_login,
    login_do_dono,
    token_do_convite,
)
from tests.fakes.shared.recording_email_sender import RecordingEmailSender

pytestmark = [pytest.mark.e2e]

_CAMPOS = {"id", "email", "name", "role", "tenant_id", "unit_ids", "status"}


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


# ---------------------------------------------------------------------------
# Issue #259 — desativar e reativar (ADR 0.0.0036)
# ---------------------------------------------------------------------------


async def _situacao(
    client: AsyncClient, tokens: dict[str, Any], user_id: str, acao: str
) -> Response:
    """`acao` é `deactivation` ou `reactivation`."""
    return await client.post(f"{API}/users/{user_id}/{acao}", headers=auth(tokens))


async def _login_cru(client: AsyncClient, email: str, senha: str) -> Response:
    return await client.post(f"{API}/auth/login", json={"email": email, "password": senha})


async def test_a_conta_desativada_perde_o_acesso_na_hora_e_a_reativada_o_recupera(
    client: AsyncClient, cenario: _Cenario
) -> None:
    gerente = await fazer_login(client, "gerente@x.com")
    gerente_id = cenario.ids["gerente@x.com"]

    resposta = await _situacao(client, cenario.dono, gerente_id, "deactivation")

    assert resposta.status_code == HTTPStatus.OK, resposta.text
    assert set(resposta.json()) == _CAMPOS
    assert (resposta.json()["status"], resposta.json()["unit_ids"]) == (
        "disabled",
        [cenario.centro],
    )
    situacoes = {c["email"]: c["status"] for c in await _listar(client, cenario.dono)}
    assert situacoes["gerente@x.com"] == "disabled"

    # O access token ainda não venceu, e já não vale — nem para ler a própria conta.
    for rota in ("/me", "/users", f"/units/{cenario.centro}/employees"):
        com_token_vivo = await client.get(f"{API}{rota}", headers=auth(gerente))
        assert com_token_vivo.status_code == HTTPStatus.UNAUTHORIZED, rota
    renovacao = await client.post(
        f"{API}/auth/refresh", json={"refresh_token": gerente["refresh_token"]}
    )
    assert renovacao.status_code == HTTPStatus.UNAUTHORIZED

    reativada = await _situacao(client, cenario.dono, gerente_id, "reactivation")
    assert (reativada.status_code, reativada.json()["status"]) == (HTTPStatus.OK, "active")
    # A sessão antiga continua morta; a senha é a mesma.
    renovacao = await client.post(
        f"{API}/auth/refresh", json={"refresh_token": gerente["refresh_token"]}
    )
    assert renovacao.status_code == HTTPStatus.UNAUTHORIZED
    await fazer_login(client, "gerente@x.com")


async def test_a_resposta_publica_nao_revela_a_conta_desativada(
    client: AsyncClient, cenario: _Cenario
) -> None:
    """Login, redefinição de senha e convite: o mesmo status e o mesmo corpo de quem não
    tem conta (ou de um token que nunca existiu), e nenhum e-mail."""
    convite = token_do_convite(cenario.caixa, "func@x.com")
    for email in ("gerente@x.com", "func@x.com"):
        desativada = await _situacao(client, cenario.dono, cenario.ids[email], "deactivation")
        assert desativada.status_code == HTTPStatus.OK, desativada.text
    enviados = len(cenario.caixa.sent)

    def visto(resposta: Response) -> tuple[int, bytes]:
        return resposta.status_code, resposta.content

    logins = [
        await _login_cru(client, "gerente@x.com", SENHA_PADRAO),
        await _login_cru(client, "ninguem@x.com", SENHA_PADRAO),
    ]
    resets = [
        await client.post(f"{API}/auth/password-reset-requests", json={"email": email})
        for email in ("gerente@x.com", "ninguem@x.com")
    ]
    convites = [
        await client.post(f"{API}/auth/password", json={"token": t, "password": SENHA_PADRAO})
        for t in (convite, "token-que-nunca-existiu")
    ]

    assert logins[0].status_code == HTTPStatus.UNAUTHORIZED
    assert visto(logins[0]) == visto(logins[1])
    assert resets[0].status_code == HTTPStatus.ACCEPTED
    assert visto(resets[0]) == visto(resets[1])
    assert convites[0].is_client_error
    assert visto(convites[0]) == visto(convites[1])
    assert len(cenario.caixa.sent) == enviados

    # Reativada, a convidada volta a pendente e o mesmo convite serve.
    reativada = await _situacao(client, cenario.dono, cenario.ids["func@x.com"], "reactivation")
    assert reativada.json()["status"] == "pending"
    await ativar_conta(client, cenario.caixa, "func@x.com")
    await fazer_login(client, "func@x.com")


async def test_o_rh_desativa_gerente_e_funcionario_e_toda_recusa_tem_o_mesmo_corpo(
    client: AsyncClient, cenario: _Cenario
) -> None:
    for email in ("rh@x.com", "outro-rh@x.com"):
        cenario.ids[email] = await _convidar(client, cenario.dono, email, "hr", [cenario.centro])
    da_praia = await _convidar(client, cenario.dono, "praia@x.com", "employee", [cenario.praia])
    await ativar_conta(client, cenario.caixa, "rh@x.com")
    rh = await fazer_login(client, "rh@x.com")
    gerente = await fazer_login(client, "gerente@x.com")
    func, gerente_id = cenario.ids["func@x.com"], cenario.ids["gerente@x.com"]

    recusas = [
        await _situacao(client, ator, alvo, acao)
        for acao in ("deactivation", "reactivation")
        for ator, alvo in (
            (rh, cenario.ids["dono-a@x.com"]),
            (rh, cenario.ids["outro-rh@x.com"]),
            (rh, da_praia),
            (rh, cenario.ids["dono-b@x.com"]),
            (gerente, func),
            (cenario.dono, cenario.ids["dono-b@x.com"]),
            (cenario.dono, "conta-que-nao-existe"),
        )
    ]
    assert {r.status_code for r in recusas} == {HTTPStatus.FORBIDDEN}
    assert len({r.content for r in recusas}) == 1
    assert "disabled" not in {c["status"] for c in await _listar(client, cenario.dono)}

    for alvo in (func, gerente_id):
        assert (await _situacao(client, rh, alvo, "deactivation")).json()["status"] == "disabled"
    assert (await _situacao(client, rh, gerente_id, "reactivation")).json()["status"] == "active"


async def test_a_propria_conta_e_a_do_unico_dono_respondem_409(
    client: AsyncClient, cenario: _Cenario
) -> None:
    acesso = await client.post(
        f"{API}/auth/impersonation",
        json={"restaurant_id": cenario.rest_a},
        headers=auth(cenario.admin),
    )
    como_dono = dict(acesso.json())
    dono_a = cenario.ids["dono-a@x.com"]

    propria = await _situacao(client, cenario.dono, dono_a, "deactivation")
    ultimo = await _situacao(client, como_dono, dono_a, "deactivation")

    assert (propria.status_code, ultimo.status_code) == (HTTPStatus.CONFLICT, HTTPStatus.CONFLICT)
    assert propria.json() != ultimo.json()
    # O admin como dono desativa quem o dono desativaria (ADR 0.0.0029).
    outro = await _situacao(client, como_dono, cenario.ids["gerente@x.com"], "deactivation")
    assert (outro.status_code, outro.json()["status"]) == (HTTPStatus.OK, "disabled")


@pytest.mark.parametrize("acao", ["deactivation", "reactivation"])
async def test_mudar_a_situacao_com_byte_nul_no_id_responde_422(
    client: AsyncClient, cenario: _Cenario, acao: str
) -> None:
    resposta = await _situacao(client, cenario.dono, "a%00b", acao)

    assert resposta.status_code == HTTPStatus.UNPROCESSABLE_ENTITY
