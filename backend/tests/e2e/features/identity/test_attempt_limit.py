"""O limite de tentativas pela API real (issue #425, ADR 0.0.0038)."""

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient

from restaurant_hub.features.identity.domain.entities.user import User
from restaurant_hub.shared.infrastructure.config.settings import Settings
from restaurant_hub.shared.infrastructure.limits.in_memory_request_limiter import (
    InMemoryRequestLimiter,
)
from tests.e2e.features.identity.conftest import ADMIN_EMAIL, API, SENHA_PADRAO

pytestmark = pytest.mark.e2e


@pytest.fixture
def settings_e2e(settings_e2e: Settings, monkeypatch: pytest.MonkeyPatch) -> Settings:
    """Limites pequenos, e o relógio do limitador parado: o minuto não vira no meio do teste."""
    monkeypatch.setattr(InMemoryRequestLimiter.__init__, "__defaults__", (lambda: 30.0,))
    return settings_e2e.model_copy(
        update={
            "login_account_limit": 2,
            "password_reset_account_limit": 1,
        }
    )


def _de(app: FastAPI, endereco: str) -> AsyncClient:
    return AsyncClient(
        transport=ASGITransport(app=app, client=(endereco, 4000)), base_url="http://testserver"
    )


async def test_o_limite_nao_diz_se_ha_conta_nem_tranca_a_conta_de_outro_lugar(
    app_e2e: FastAPI, admin_semeado: User
) -> None:
    async with _de(app_e2e, "203.0.113.7") as ataque, _de(app_e2e, "198.51.100.9") as dono:
        vistas = []
        for email in (ADMIN_EMAIL, "ninguem@x.com"):
            corpo = {"email": email, "password": "errada"}
            respostas = [await ataque.post(f"{API}/auth/login", json=corpo) for _ in range(3)]
            assert int(respostas[-1].headers["Retry-After"]) >= 1
            vistas.append([(r.status_code, r.content) for r in respostas])
        certa = {"email": ADMIN_EMAIL, "password": SENHA_PADRAO}

        assert vistas[0] == vistas[1]
        assert [status for status, _ in vistas[0]] == [401, 401, 429]
        assert (await ataque.post(f"{API}/auth/login", json=certa)).status_code == 429  # noqa: PLR2004
        assert (await dono.post(f"{API}/auth/login", json=certa)).status_code == 200  # noqa: PLR2004


async def test_a_redefinicao_responde_igual_com_conta_e_sem(
    app_e2e: FastAPI, admin_semeado: User
) -> None:
    async with _de(app_e2e, "203.0.113.7") as client:
        vistas = []
        for email in (ADMIN_EMAIL, "ninguem@x.com"):
            rota = f"{API}/auth/password-reset-requests"
            respostas = [await client.post(rota, json={"email": email}) for _ in range(2)]
            vistas.append([(r.status_code, r.content) for r in respostas])

    assert vistas[0] == vistas[1]
    assert [status for status, _ in vistas[0]] == [202, 429]
