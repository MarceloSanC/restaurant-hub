"""`GET /me` pela app real contra o Postgres (issue #258, ADR 0.0.0026).

A cadeia é a da API: admin provisiona dois restaurantes, cada dono cria unidades e o
dono de A cria os membros. Cada papel lê a si mesmo: o dono vê todas as unidades do
seu restaurante (sem vínculo nenhum), o membro só as dos seus vínculos, ninguém vê
unidade de outro restaurante, e o `platform_admin` não tem restaurante. O que o
pedido não pode mudar — query com outro `user_id` ou tenant — é ignorado.
"""

from datetime import UTC, datetime, timedelta
from http import HTTPStatus

import pytest
from httpx import AsyncClient

from restaurant_hub.features.identity.adapters.out.security.jwt_issuer import JwtTokenIssuer
from restaurant_hub.features.identity.application.dtos.identifiers import SessionId
from restaurant_hub.features.identity.application.dtos.tokens import AccessTokenClaims
from restaurant_hub.features.identity.domain.entities.user import User
from restaurant_hub.features.identity.domain.value_objects.identifiers import (
    RestaurantId,
    UserId,
)
from restaurant_hub.features.identity.domain.value_objects.role import Role
from restaurant_hub.shared.infrastructure.config.settings import Settings
from tests.e2e.features.identity.conftest import (
    API,
    SENHA_PADRAO,
    auth,
    corpo_tenant,
    fazer_login,
    login_do_dono,
)
from tests.fakes.shared.recording_email_sender import RecordingEmailSender

pytestmark = pytest.mark.e2e


async def _restaurante(  # noqa: PLR0913 — cliente, admin e caixa, mais os três dados do restaurante
    client: AsyncClient,
    admin: dict,
    caixa: RecordingEmailSender,
    nome: str,
    email_dono: str,
    unidades: tuple[str, ...],
) -> tuple[str, dict, dict[str, str]]:
    """Provisiona o restaurante, ativa o dono e cria as unidades pelo dono."""
    criado = await client.post(
        f"{API}/restaurants", json=corpo_tenant(nome, email_dono), headers=auth(admin)
    )
    assert criado.status_code == HTTPStatus.CREATED, criado.text
    restaurante = criado.json()["id"]
    dono = await login_do_dono(client, caixa, email_dono)
    ids = {}
    for unidade in unidades:
        resposta = await client.post(
            f"{API}/restaurants/{restaurante}/units",
            json={"name": unidade, "timezone": "America/Manaus"},
            headers=auth(dono),
        )
        assert resposta.status_code == HTTPStatus.CREATED, resposta.text
        ids[unidade] = resposta.json()["id"]
    return restaurante, dono, ids


async def _membro(
    client: AsyncClient, dono: dict, email: str, role: str, unit_ids: list[str]
) -> dict:
    criado = await client.post(
        f"{API}/users",
        json={"email": email, "password": SENHA_PADRAO, "role": role, "unit_ids": unit_ids},
        headers=auth(dono),
    )
    assert criado.status_code == HTTPStatus.CREATED, criado.text
    return await fazer_login(client, email)


async def test_cada_papel_le_a_propria_conta_e_as_unidades_que_enxerga(
    client: AsyncClient, admin_semeado: User, caixa_de_entrada: RecordingEmailSender
) -> None:
    admin = await fazer_login(client, admin_semeado.email.value)
    rest_a, dono_a, unidades_a = await _restaurante(
        client, admin, caixa_de_entrada, "Cantina", "dono-a@x.com", ("Praia", "Centro", "Bairro")
    )
    _, _, unidades_b = await _restaurante(
        client, admin, caixa_de_entrada, "Outra", "dono-b@x.com", ("Alheia",)
    )

    # O dono: todas as do restaurante, em ordem de nome, sem vínculo nenhum.
    resposta = await client.get(f"{API}/me", headers=auth(dono_a))
    assert resposta.status_code == HTTPStatus.OK, resposta.text
    corpo = resposta.json()
    assert corpo["email"] == "dono-a@x.com"
    assert corpo["role"] == "owner"
    assert corpo["restaurant"] == {"id": rest_a, "name": "Cantina"}
    assert corpo["units"] == [
        {"id": unidades_a[nome], "name": nome, "timezone": "America/Manaus"}
        for nome in ("Bairro", "Centro", "Praia")
    ]
    # `impersonated_by` desde a issue #282 (ADR 0.0.0029): sempre presente, nulo aqui.
    assert set(corpo) == {
        "user_id",
        "email",
        "name",
        "role",
        "restaurant",
        "units",
        "impersonated_by",
    }
    assert corpo["impersonated_by"] is None

    # Membros: só as unidades dos vínculos — e nunca a do outro restaurante.
    for papel in ("manager", "hr", "employee"):
        membro = await _membro(
            client,
            dono_a,
            f"{papel}@x.com",
            papel,
            [unidades_a["Praia"], unidades_a["Bairro"]],
        )
        lido = (await client.get(f"{API}/me", headers=auth(membro))).json()
        assert lido["role"] == papel
        assert lido["restaurant"] == {"id": rest_a, "name": "Cantina"}
        assert [u["id"] for u in lido["units"]] == [unidades_a["Bairro"], unidades_a["Praia"]]
        assert unidades_b["Alheia"] not in {u["id"] for u in lido["units"]}


async def test_platform_admin_nao_tem_restaurante_nem_unidade(
    client: AsyncClient, admin_semeado: User, caixa_de_entrada: RecordingEmailSender
) -> None:
    admin = await fazer_login(client, admin_semeado.email.value)
    await _restaurante(client, admin, caixa_de_entrada, "Cantina", "dono@x.com", ("Centro",))

    corpo = (await client.get(f"{API}/me", headers=auth(admin))).json()

    assert corpo["user_id"] == admin_semeado.id
    assert corpo["role"] == "platform_admin"
    assert corpo["restaurant"] is None
    assert corpo["units"] == []


async def test_o_pedido_nao_escolhe_de_quem_e_a_conta(
    client: AsyncClient, admin_semeado: User, caixa_de_entrada: RecordingEmailSender
) -> None:
    """Tenant e ator vêm do token: `user_id`/`tenant_id` na query não mudam nada."""
    admin = await fazer_login(client, admin_semeado.email.value)
    _, dono_a, unidades_a = await _restaurante(
        client, admin, caixa_de_entrada, "Cantina", "dono-a@x.com", ("Centro", "Praia")
    )
    rest_b, _, _ = await _restaurante(
        client, admin, caixa_de_entrada, "Outra", "dono-b@x.com", ("Alheia",)
    )
    funcionario = await _membro(client, dono_a, "f@x.com", "employee", [unidades_a["Centro"]])
    proprio = (await client.get(f"{API}/me", headers=auth(funcionario))).json()

    resposta = await client.get(
        f"{API}/me",
        params={"user_id": admin_semeado.id, "tenant_id": rest_b},
        headers=auth(funcionario),
    )

    assert resposta.status_code == HTTPStatus.OK
    assert resposta.json() == proprio
    assert [u["id"] for u in proprio["units"]] == [unidades_a["Centro"]]


async def test_sem_credencial_e_401(client: AsyncClient) -> None:
    resposta = await client.get(f"{API}/me")

    assert resposta.status_code == HTTPStatus.UNAUTHORIZED


def _token_assinado(settings: Settings, subject: str, role: Role, tenant: str | None) -> str:
    """Um access token **válido** (assinado com o segredo da app) com as claims escolhidas.

    É o que um token antigo produziria depois de a conta mudar ou sumir: a assinatura
    confere, e é o banco que tem de negar.
    """
    issuer = JwtTokenIssuer(secret_key=settings.jwt_secret_key, algorithm=settings.jwt_algorithm)
    return issuer.issue_access_token(
        AccessTokenClaims(
            subject=UserId(subject),
            role=role,
            tenant_id=RestaurantId(tenant) if tenant is not None else None,
            session_id=SessionId("sessao-forjada"),
            expires_at=datetime.now(UTC) + timedelta(minutes=5),
        )
    )


async def test_token_valido_de_sujeito_que_nao_existe_e_401(
    client: AsyncClient, settings_e2e: Settings
) -> None:
    token = _token_assinado(settings_e2e, "sumiu", Role.EMPLOYEE, "rest-qualquer")

    resposta = await client.get(f"{API}/me", headers={"Authorization": f"Bearer {token}"})

    assert resposta.status_code == HTTPStatus.UNAUTHORIZED
    assert resposta.json() == {"detail": "não autenticado", "type": "unauthorized"}


async def test_token_com_tenant_diferente_do_gravado_e_403(
    client: AsyncClient,
    admin_semeado: User,
    caixa_de_entrada: RecordingEmailSender,
    settings_e2e: Settings,
) -> None:
    """O sujeito existe em A; o token alega B. Nega como o passo 3 nega nas demais rotas."""
    admin = await fazer_login(client, admin_semeado.email.value)
    _, dono_a, _ = await _restaurante(
        client, admin, caixa_de_entrada, "Cantina", "dono-a@x.com", ("Centro",)
    )
    rest_b, _, _ = await _restaurante(
        client, admin, caixa_de_entrada, "Outra", "dono-b@x.com", ("Alheia",)
    )
    sujeito = (await client.get(f"{API}/me", headers=auth(dono_a))).json()["user_id"]
    token = _token_assinado(settings_e2e, sujeito, Role.OWNER, rest_b)

    resposta = await client.get(f"{API}/me", headers={"Authorization": f"Bearer {token}"})

    assert resposta.status_code == HTTPStatus.FORBIDDEN
    assert resposta.json() == {"detail": "acesso negado", "type": "forbidden"}


async def test_o_nome_da_conta_do_convite_a_troca_pela_propria_pessoa(
    client: AsyncClient, admin_semeado: User, caixa_de_entrada: RecordingEmailSender
) -> None:
    """Issue #437 — cada um troca só o próprio, e quem lista contas o vê."""
    admin = await fazer_login(client, admin_semeado.email.value)
    criado = await client.post(
        f"{API}/restaurants",
        json={"name": "Cantina", "owner": {"email": "dono@x.com", "name": "Zé"}},
        headers=auth(admin),
    )
    assert criado.json()["owner"]["name"] == "Zé"
    dono = auth(await login_do_dono(client, caixa_de_entrada, "dono@x.com"))
    convite = {"email": "rh@x.com", "role": "owner", "name": "Rita"}
    convidada = await client.post(f"{API}/users/invitations", json=convite, headers=dono)
    assert (convidada.status_code, convidada.json()["name"]) == (HTTPStatus.CREATED, "Rita")
    ana_id = (
        await client.post(
            f"{API}/users",
            json={"email": "ana@x.com", "password": SENHA_PADRAO, "role": "owner"},
            headers=dono,
        )
    ).json()["id"]
    ana = auth(await fazer_login(client, "ana@x.com"))
    assert (await client.get(f"{API}/me", headers=ana)).json()["name"] is None

    for corpo, esperado in (
        ({"name": "Ana Ø", "user_id": "outro"}, HTTPStatus.NO_CONTENT),
        ({"name": "  "}, HTTPStatus.UNPROCESSABLE_ENTITY),
        ({"name": "a" * 121}, HTTPStatus.UNPROCESSABLE_ENTITY),
        ({}, HTTPStatus.UNPROCESSABLE_ENTITY),
    ):
        troca = await client.put(f"{API}/me/name", json=corpo, headers=ana)
        assert troca.status_code == esperado, corpo
        assert "Ana" not in troca.text

    assert (await client.get(f"{API}/me", headers=ana)).json()["name"] == "Ana Ø"
    contas = (await client.get(f"{API}/users", headers=dono)).json()
    assert {c["email"]: c["name"] for c in contas} == {
        "ana@x.com": "Ana Ø",
        "dono@x.com": "Zé",
        "rh@x.com": "Rita",
    }
    # Desativar guarda o nome, e quem está fora não o troca.
    fora = await client.post(f"{API}/users/{ana_id}/deactivation", headers=dono)
    assert (fora.json()["status"], fora.json()["name"]) == ("disabled", "Ana Ø")
    recusa = await client.put(f"{API}/me/name", json={"name": None}, headers=ana)
    assert recusa.status_code == HTTPStatus.UNAUTHORIZED
