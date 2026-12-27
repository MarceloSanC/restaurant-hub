"""O admin da plataforma acessa um restaurante como dono — pela API real (issue #282).

ADR 0.0.0029. O fluxo inteiro, com o grafo de produção e o Postgres da worktree:
listar o diretório, abrir o acesso, agir como dono em identity, staff e scheduling,
renovar, sair — e o que não muda: o isolamento entre tenants, as rotas de plataforma
fechadas para a sessão de acesso, as sessões normais de dono, gerente, RH e
funcionário, e a sessão do admin, que sobrevive ao logout do acesso.
"""

from dataclasses import dataclass
from http import HTTPStatus
from typing import Any

import pytest
from httpx import AsyncClient

from restaurant_hub.features.identity.domain.entities.user import User
from tests.e2e.features.identity.conftest import (
    ADMIN_EMAIL,
    API,
    auth,
    corpo_tenant,
    fazer_login,
    login_do_dono,
)
from tests.fakes.shared.recording_email_sender import RecordingEmailSender

pytestmark = [pytest.mark.e2e]

_SEGUNDA = "2030-01-07"
_DOMINGO = "2030-01-13"


@dataclass
class _Plataforma:
    admin: dict[str, Any]
    rest_a: str
    rest_b: str
    dono_a: dict[str, Any]
    dono_b: dict[str, Any]
    unidades_a: dict[str, str]
    unidade_b: str


async def _provisionar(client: AsyncClient, admin: dict[str, Any], nome: str, email: str) -> str:
    resposta = await client.post(
        f"{API}/restaurants", json=corpo_tenant(nome, email), headers=auth(admin)
    )
    assert resposta.status_code == HTTPStatus.CREATED, resposta.text
    return str(resposta.json()["id"])


async def _unidade(client: AsyncClient, tokens: dict[str, Any], restaurante: str, nome: str) -> str:
    resposta = await client.post(
        f"{API}/restaurants/{restaurante}/units", json={"name": nome}, headers=auth(tokens)
    )
    assert resposta.status_code == HTTPStatus.CREATED, resposta.text
    return str(resposta.json()["id"])


@pytest.fixture
async def plataforma(
    client: AsyncClient, admin_semeado: User, caixa_de_entrada: RecordingEmailSender
) -> _Plataforma:
    admin = await fazer_login(client, ADMIN_EMAIL)
    # Nomes fora de ordem: o diretório ordena.
    rest_b = await _provisionar(client, admin, "Zeca Bar", "dono-b@x.com")
    rest_a = await _provisionar(client, admin, "Cantina", "dono-a@x.com")
    dono_a = await login_do_dono(client, caixa_de_entrada, "dono-a@x.com")
    dono_b = await login_do_dono(client, caixa_de_entrada, "dono-b@x.com")
    praia = await _unidade(client, dono_a, rest_a, "Praia")
    centro = await _unidade(client, dono_a, rest_a, "Centro")
    unidade_b = await _unidade(client, dono_b, rest_b, "Sé")
    return _Plataforma(
        admin=admin,
        rest_a=rest_a,
        rest_b=rest_b,
        dono_a=dono_a,
        dono_b=dono_b,
        unidades_a={"Centro": centro, "Praia": praia},
        unidade_b=unidade_b,
    )


async def _acessar(client: AsyncClient, tokens: dict[str, Any], restaurante: str) -> dict[str, Any]:
    resposta = await client.post(
        f"{API}/auth/impersonation", json={"restaurant_id": restaurante}, headers=auth(tokens)
    )
    assert resposta.status_code == HTTPStatus.OK, resposta.text
    return dict(resposta.json())


async def test_admin_lista_o_diretorio_em_ordem_de_nome(
    client: AsyncClient, plataforma: _Plataforma
) -> None:
    resposta = await client.get(f"{API}/platform/restaurants", headers=auth(plataforma.admin))

    assert resposta.status_code == HTTPStatus.OK, resposta.text
    corpo = resposta.json()
    assert [(r["id"], r["name"]) for r in corpo] == [
        (plataforma.rest_a, "Cantina"),
        (plataforma.rest_b, "Zeca Bar"),
    ]
    assert corpo[0]["units"] == [
        {"id": plataforma.unidades_a["Centro"], "name": "Centro", "timezone": "America/Sao_Paulo"},
        {"id": plataforma.unidades_a["Praia"], "name": "Praia", "timezone": "America/Sao_Paulo"},
    ]


async def test_acesso_tem_o_formato_do_login_e_nao_fica_em_cache(
    client: AsyncClient, plataforma: _Plataforma
) -> None:
    resposta = await client.post(
        f"{API}/auth/impersonation",
        json={"restaurant_id": plataforma.rest_a},
        headers=auth(plataforma.admin),
    )

    assert resposta.status_code == HTTPStatus.OK, resposta.text
    assert set(resposta.json()) == {
        "access_token",
        "refresh_token",
        "token_type",
        "access_token_expires_at",
        "refresh_token_expires_at",
    }
    assert resposta.json()["token_type"] == "bearer"
    assert resposta.headers["cache-control"] == "no-store"


async def test_me_da_sessao_de_acesso_e_o_do_dono_com_o_admin(
    client: AsyncClient, plataforma: _Plataforma, admin_semeado: User
) -> None:
    acesso = await _acessar(client, plataforma.admin, plataforma.rest_a)

    me = (await client.get(f"{API}/me", headers=auth(acesso))).json()
    me_do_dono = (await client.get(f"{API}/me", headers=auth(plataforma.dono_a))).json()

    assert me["role"] == "owner"
    assert me["user_id"] == admin_semeado.id
    assert me["restaurant"] == {"id": plataforma.rest_a, "name": "Cantina"}
    assert me["units"] == me_do_dono["units"]
    assert [u["name"] for u in me["units"]] == ["Centro", "Praia"]
    assert me["impersonated_by"] == {"user_id": admin_semeado.id, "email": ADMIN_EMAIL}


async def test_sessoes_normais_tem_impersonated_by_nulo(
    client: AsyncClient, plataforma: _Plataforma
) -> None:
    for tokens in (plataforma.admin, plataforma.dono_a):
        corpo = (await client.get(f"{API}/me", headers=auth(tokens))).json()
        assert "impersonated_by" in corpo
        assert corpo["impersonated_by"] is None


async def test_acesso_age_como_dono_em_identity_staff_e_scheduling(
    client: AsyncClient, plataforma: _Plataforma
) -> None:
    acesso = await _acessar(client, plataforma.admin, plataforma.rest_a)
    centro = plataforma.unidades_a["Centro"]
    praia = plataforma.unidades_a["Praia"]

    # identity: cria unidade e convida gerente, como o dono.
    nova = await _unidade(client, acesso, plataforma.rest_a, "Filial")
    convite = await client.post(
        f"{API}/users/invitations",
        json={"email": "gerente-novo@x.com", "role": "manager", "unit_ids": [centro]},
        headers=auth(acesso),
    )
    assert convite.status_code == HTTPStatus.CREATED, convite.text
    assert convite.json()["tenant_id"] == plataforma.rest_a

    # staff: função e funcionário em duas unidades, sem vínculo de unidade.
    funcao = await client.post(
        f"{API}/job-functions",
        json={"name": "Cozinheiro", "unit_ids": [centro, praia, nova]},
        headers=auth(acesso),
    )
    assert funcao.status_code == HTTPStatus.CREATED, funcao.text
    for unidade in (centro, praia):
        funcionario = await client.post(
            f"{API}/units/{unidade}/employees",
            json={
                "name": "Ana",
                "workload_profile": {"type": "on_demand"},
                "job_function_ids": [funcao.json()["id"]],
            },
            headers=auth(acesso),
        )
        assert funcionario.status_code == HTTPStatus.CREATED, funcionario.text
    lista = await client.get(f"{API}/units/{praia}/employees", headers=auth(acesso))
    assert lista.status_code == HTTPStatus.OK, lista.text

    # scheduling: cria escala; "minha escala" do admin é vazia (ele não é funcionário).
    escala = await client.post(
        f"{API}/units/{centro}/schedules", json={"first_day": _SEGUNDA}, headers=auth(acesso)
    )
    assert escala.status_code == HTTPStatus.CREATED, escala.text
    minha = await client.get(
        f"{API}/units/{centro}/my-schedule",
        params={"first_day": _SEGUNDA, "last_day": _DOMINGO},
        headers=auth(acesso),
    )
    assert minha.status_code == HTTPStatus.OK, minha.text
    assert minha.json()["shifts"] == []

    # O que o acesso fez é visível ao dono de verdade.
    do_dono = await client.get(f"{API}/units/{praia}/employees", headers=auth(plataforma.dono_a))
    assert do_dono.status_code == HTTPStatus.OK
    assert do_dono.json() == lista.json()


async def test_acesso_nao_alcanca_outro_restaurante(
    client: AsyncClient, plataforma: _Plataforma
) -> None:
    acesso = await _acessar(client, plataforma.admin, plataforma.rest_a)

    unidade = await client.post(
        f"{API}/restaurants/{plataforma.rest_b}/units", json={"name": "X"}, headers=auth(acesso)
    )
    funcionarios = await client.get(
        f"{API}/units/{plataforma.unidade_b}/employees", headers=auth(acesso)
    )
    escala = await client.post(
        f"{API}/units/{plataforma.unidade_b}/schedules",
        json={"first_day": _SEGUNDA},
        headers=auth(acesso),
    )

    assert unidade.status_code == HTTPStatus.FORBIDDEN, unidade.text
    assert funcionarios.status_code == HTTPStatus.FORBIDDEN, funcionarios.text
    assert escala.status_code == HTTPStatus.FORBIDDEN, escala.text


async def test_sessao_de_acesso_nao_chama_rota_de_plataforma(
    client: AsyncClient, plataforma: _Plataforma
) -> None:
    acesso = await _acessar(client, plataforma.admin, plataforma.rest_a)

    outra = await client.post(
        f"{API}/auth/impersonation",
        json={"restaurant_id": plataforma.rest_b},
        headers=auth(acesso),
    )
    diretorio = await client.get(f"{API}/platform/restaurants", headers=auth(acesso))
    provisionar = await client.post(
        f"{API}/restaurants", json=corpo_tenant("Novo", "novo@x.com"), headers=auth(acesso)
    )
    dono = await client.post(
        f"{API}/restaurants/{plataforma.rest_a}/owners",
        json={"email": "outro-dono@x.com"},
        headers=auth(acesso),
    )

    for resposta in (outra, diretorio, provisionar, dono):
        assert resposta.status_code == HTTPStatus.FORBIDDEN, resposta.text


async def test_papeis_de_restaurante_nao_acessam_nem_listam(
    client: AsyncClient, plataforma: _Plataforma
) -> None:
    """O dono de verdade (e por extensão gerente/RH/funcionário) recebe 403."""
    convite = await client.post(
        f"{API}/users",
        json={
            "email": "rh@x.com",
            "password": "s3nha-de-teste-e2e",
            "role": "hr",
            "unit_ids": [plataforma.unidades_a["Centro"]],
        },
        headers=auth(plataforma.dono_a),
    )
    assert convite.status_code == HTTPStatus.CREATED, convite.text
    rh = await fazer_login(client, "rh@x.com")

    for tokens in (plataforma.dono_a, rh):
        lista = await client.get(f"{API}/platform/restaurants", headers=auth(tokens))
        acesso = await client.post(
            f"{API}/auth/impersonation",
            json={"restaurant_id": plataforma.rest_a},
            headers=auth(tokens),
        )
        assert lista.status_code == HTTPStatus.FORBIDDEN, lista.text
        assert acesso.status_code == HTTPStatus.FORBIDDEN, acesso.text


async def test_restaurante_inexistente_e_404(client: AsyncClient, plataforma: _Plataforma) -> None:
    resposta = await client.post(
        f"{API}/auth/impersonation",
        json={"restaurant_id": "nao-existe"},
        headers=auth(plataforma.admin),
    )

    assert resposta.status_code == HTTPStatus.NOT_FOUND, resposta.text


async def test_refresh_mantem_o_acesso_e_logout_encerra_so_ele(
    client: AsyncClient, plataforma: _Plataforma
) -> None:
    acesso = await _acessar(client, plataforma.admin, plataforma.rest_a)

    renovado = await client.post(
        f"{API}/auth/refresh", json={"refresh_token": acesso["refresh_token"]}
    )
    assert renovado.status_code == HTTPStatus.OK, renovado.text
    tokens = renovado.json()
    me = (await client.get(f"{API}/me", headers=auth(tokens))).json()
    assert me["role"] == "owner"
    assert me["restaurant"]["id"] == plataforma.rest_a
    assert me["impersonated_by"] is not None

    saida = await client.post(f"{API}/auth/logout", json={"refresh_token": tokens["refresh_token"]})
    assert saida.status_code == HTTPStatus.NO_CONTENT

    # A sessão do admin, de onde o acesso saiu, continua: token e refresh.
    diretorio = await client.get(f"{API}/platform/restaurants", headers=auth(plataforma.admin))
    assert diretorio.status_code == HTTPStatus.OK
    admin_renovado = await client.post(
        f"{API}/auth/refresh", json={"refresh_token": plataforma.admin["refresh_token"]}
    )
    assert admin_renovado.status_code == HTTPStatus.OK, admin_renovado.text
    me_admin = (await client.get(f"{API}/me", headers=auth(admin_renovado.json()))).json()
    assert me_admin["role"] == "platform_admin"
    assert me_admin["impersonated_by"] is None

    # Por último: o refresh do acesso encerrado não renova mais. Reapresentá-lo é reuso
    # (ADR 2.2.0001), que derruba todas as sessões da conta — a do admin inclusive.
    morto = await client.post(
        f"{API}/auth/refresh", json={"refresh_token": tokens["refresh_token"]}
    )
    assert morto.status_code == HTTPStatus.UNAUTHORIZED


async def test_access_token_de_admin_depois_do_logout_nao_abre_acesso(
    client: AsyncClient, plataforma: _Plataforma
) -> None:
    """O access token ainda não expirou, mas a sessão de admin de origem acabou."""
    saida = await client.post(
        f"{API}/auth/logout", json={"refresh_token": plataforma.admin["refresh_token"]}
    )
    assert saida.status_code == HTTPStatus.NO_CONTENT

    resposta = await client.post(
        f"{API}/auth/impersonation",
        json={"restaurant_id": plataforma.rest_a},
        headers=auth(plataforma.admin),
    )

    assert resposta.status_code == HTTPStatus.UNAUTHORIZED, resposta.text


async def test_restaurant_id_com_byte_nul_e_422(
    client: AsyncClient, plataforma: _Plataforma
) -> None:
    resposta = await client.post(
        f"{API}/auth/impersonation",
        json={"restaurant_id": "abc\u0000"},
        headers=auth(plataforma.admin),
    )

    assert resposta.status_code == HTTPStatus.UNPROCESSABLE_ENTITY, resposta.text
