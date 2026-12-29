"""O restaurante em atraso pela API contra o Postgres, com o bloqueio ligado: o aceite da #368."""

from datetime import date, timedelta
from http import HTTPStatus
from typing import Any

import pytest
from httpx import AsyncClient
from sqlalchemy import Engine, text

from restaurant_hub.features.billing.domain.value_objects.billing_calendar import billing_date
from restaurant_hub.shared.infrastructure.clock.system_clock import SystemClock
from restaurant_hub.shared.infrastructure.config.settings import Settings
from tests.e2e.features.staff.conftest import (
    ADMIN_EMAIL,
    API,
    Cenario,
    auth,
    fazer_login,
)

pytestmark = pytest.mark.e2e

_SO_CONSULTA = {
    "detail": "a assinatura do restaurante não está em dia: só é possível consultar",
    "type": "billing_error",
    "code": "subscription_read_only",
}


@pytest.fixture
def settings_e2e(database_url: str) -> Settings:
    """As da suíte de staff, com o bloqueio ligado."""
    return Settings(
        _env_file=None,  # type: ignore[call-arg]
        database_url=database_url,
        jwt_secret_key="segredo-de-teste-e2e-com-32-bytes-ou-mais",
        billing_blocks_writes=True,
    )


def _pago_ate(engine: Engine, cenario: Cenario, dia: date) -> None:
    with engine.begin() as conexao:
        conexao.execute(
            text("INSERT INTO subscriptions VALUES (:t, NULL, :dia, 1, NULL)"),
            {"t": cenario.restaurante_id, "dia": dia},
        )


async def _cria_funcao(client: AsyncClient, tokens: dict[str, Any], nome: str) -> Any:  # noqa: ANN401
    return await client.post(f"{API}/job-functions", json={"name": nome}, headers=auth(tokens))


async def test_em_atraso_grava_e_o_dono_ve_a_data(
    client: AsyncClient, cenario: Cenario, engine: Engine
) -> None:
    hoje = billing_date(SystemClock().now())
    _pago_ate(engine, cenario, hoje - timedelta(days=1))

    assert (await _cria_funcao(client, cenario.owner, "Garçom")).status_code == HTTPStatus.CREATED
    corpo = (await client.get(f"{API}/subscription", headers=auth(cenario.owner))).json()

    assert (corpo["status"], corpo["read_only"]) == ("overdue", False)
    assert corpo["read_only_from"] == (hoje + timedelta(days=7)).isoformat()


async def test_suspenso_so_consulta_e_pago_volta_na_hora(
    client: AsyncClient, cenario: Cenario, engine: Engine
) -> None:
    _pago_ate(engine, cenario, date(2026, 1, 31))
    admin = await fazer_login(client, ADMIN_EMAIL)
    acesso = await client.post(
        f"{API}/auth/impersonation",
        json={"restaurant_id": cenario.restaurante_id},
        headers=auth(admin),
    )
    assert acesso.status_code == HTTPStatus.OK, "o admin entra no restaurante suspenso"

    for tokens in (cenario.owner, cenario.manager, acesso.json()):
        recusa = await _cria_funcao(client, tokens, "Garçom")
        assert (recusa.status_code, recusa.json()) == (HTTPStatus.FORBIDDEN, _SO_CONSULTA)
    for caminho in ("me", "job-functions", f"units/{cenario.unidade_a}/employees", "subscription"):
        leitura = await client.get(f"{API}/{caminho}", headers=auth(cenario.owner))
        assert leitura.status_code == HTTPStatus.OK, leitura.text

    dono = await fazer_login(client, "gerente@cantina.com")
    renovada = await client.post(
        f"{API}/auth/refresh", json={"refresh_token": dono["refresh_token"]}, headers=auth(dono)
    )
    saida = await client.post(
        f"{API}/auth/logout",
        json={"refresh_token": renovada.json()["refresh_token"]},
        headers=auth(dono),
    )
    assert (renovada.status_code, saida.status_code) == (HTTPStatus.OK, HTTPStatus.NO_CONTENT)

    vista = (await client.get(f"{API}/subscription", headers=auth(cenario.owner))).json()
    assert (vista["status"], vista["read_only"], vista["read_only_from"]) == (
        "suspended",
        True,
        None,
    )
    pagamento = await client.put(
        f"{API}/platform/subscriptions/{cenario.restaurante_id}/payments/"
        f"{vista['next_period']['starts_on']}",
        json={"amount": "20.00", "received_on": "2026-02-01"},
        headers=auth(admin),
    )
    assert pagamento.status_code == HTTPStatus.OK, pagamento.text

    # O mesmo token de antes: ninguém precisa entrar de novo.
    volta = await _cria_funcao(client, cenario.owner, "Garçom")
    assert volta.status_code == HTTPStatus.CREATED, volta.text


async def test_a_conta_desativada_recebe_401_e_nao_a_assinatura(
    client: AsyncClient, cenario: Cenario, engine: Engine
) -> None:
    """O access token ainda não venceu; o 401 é o que faz a tela encerrar a sessão."""
    _pago_ate(engine, cenario, date(2026, 1, 31))
    with engine.begin() as conexao:
        conexao.execute(
            text("UPDATE users SET is_active = false WHERE email = 'gerente@cantina.com'")
        )

    recusa = await _cria_funcao(client, cenario.manager, "Garçom")

    assert recusa.status_code == HTTPStatus.UNAUTHORIZED
    assert "code" not in recusa.json()


async def test_assinatura_ilegivel_nao_para_o_restaurante(
    client: AsyncClient, cenario: Cenario, engine: Engine
) -> None:
    """A tabela some no meio da operação: a escrita segue, e a consulta da assinatura não."""
    with engine.begin() as conexao:
        conexao.execute(text("ALTER TABLE subscriptions RENAME TO subscriptions_fora"))
    try:
        resposta = await _cria_funcao(client, cenario.owner, "Garçom")
    finally:
        with engine.begin() as conexao:
            conexao.execute(text("ALTER TABLE subscriptions_fora RENAME TO subscriptions"))

    assert resposta.status_code == HTTPStatus.CREATED, resposta.text
