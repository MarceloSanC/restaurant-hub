"""Toda rota que grava está atrás da porta da escrita, ou na lista curta com motivo (ADR 13.4.0001).

A enumeração sai do OpenAPI da app real, como em `tests/e2e/test_deny_by_default.py`, e por isso
uma rota nova é cobrada no dia em que nasce. O banco não está no ar: a porta decide antes da
rota, então a recusa prova que nada depois dela rodou.

**Rota nova sem login reprova aqui.** As duas saídas, em `OPEN_WRITES` (`write_gate.py`):

- a rota tem de funcionar para o restaurante suspenso (aviso de pagamento): declare o motivo;
- a rota grava num restaurante (pedido pelo código da mesa): o caso de uso pergunta
  `BillingWriteAccessFacade.accepts_writes` pelo restaurante do recurso, e o motivo diz isso.
"""

from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from http import HTTPStatus

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import SecretStr

from restaurant_hub.features.billing.application.facade import (
    BillingReadFacade,
    SubscriptionState,
)
from restaurant_hub.features.identity.adapters.inbound.http.dependencies import IdentityGuard
from restaurant_hub.features.identity.adapters.out.security.jwt_issuer import (
    JwtTokenIssuer,
)
from restaurant_hub.features.identity.application.dtos.identifiers import SessionId
from restaurant_hub.features.identity.application.dtos.tokens import AccessTokenClaims
from restaurant_hub.features.identity.domain.value_objects.identifiers import (
    RestaurantId,
    UserId,
)
from restaurant_hub.features.identity.domain.value_objects.role import Role
from restaurant_hub.shared.infrastructure.config.settings import Settings
from restaurant_hub.shared.infrastructure.http.app import API_PREFIX, create_app
from restaurant_hub.shared.infrastructure.http.write_gate import OPEN_WRITES, READ_METHODS

pytestmark = pytest.mark.unit

_SEGREDO = "segredo-de-teste-da-porta-com-32-bytes-ou-mais"
_TAMANHO_MINIMO_DO_MOTIVO = 4
_TOKEN_DO_PROVEDOR = "t" * 32


def _app(*, blocks_writes: bool = True) -> FastAPI:
    return create_app(
        Settings(
            _env_file=None,  # type: ignore[call-arg]
            database_url="postgresql+psycopg://x:x@localhost:1/x",
            jwt_secret_key=_SEGREDO,
            billing_blocks_writes=blocks_writes,
            # As rotas que só existem com a configuração delas também são cobradas.
            signup_enabled=True,
            signup_terms_version="2027-01",
            asaas_api_key=SecretStr("$aact_hmlg_0123456789"),
            asaas_webhook_token=SecretStr(_TOKEN_DO_PROVEDOR),
        )
    )


def _escritas() -> list[tuple[str, str]]:
    return sorted(
        (metodo.upper(), caminho)
        for caminho, operacoes in _app().openapi()["paths"].items()
        for metodo in operacoes
        if metodo.upper() not in READ_METHODS
    )


_ABERTAS = {(metodo, API_PREFIX + caminho) for metodo, caminho in OPEN_WRITES}
_TODAS = _escritas()
_FECHADAS = [rota for rota in _TODAS if rota not in _ABERTAS]


def _id(rota: tuple[str, str]) -> str:
    return " ".join(rota)


def _token(role: Role, tenant_id: str | None, act_subject: str | None = None) -> dict[str, str]:
    claims = AccessTokenClaims(
        subject=UserId("u1"),
        role=role,
        tenant_id=None if tenant_id is None else RestaurantId(tenant_id),
        session_id=SessionId("s1"),
        expires_at=datetime.now(UTC) + timedelta(minutes=5),
        act_subject=None if act_subject is None else UserId(act_subject),
    )
    return {"Authorization": f"Bearer {JwtTokenIssuer(_SEGREDO).issue_access_token(claims)}"}


@pytest.fixture(scope="module")
def client() -> Iterator[TestClient]:
    with TestClient(_app(), raise_server_exceptions=False) as cliente:
        yield cliente


@pytest.fixture(scope="module")
def sem_porta() -> Iterator[TestClient]:
    """A app com o bloqueio desligado, como sai de fábrica."""
    with TestClient(_app(blocks_writes=False), raise_server_exceptions=False) as cliente:
        yield cliente


@pytest.fixture
def lidos(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """Todo restaurante está suspenso e toda conta vale; devolve de quais se leu a assinatura."""
    pedidos: list[str] = []

    def suspensa(self: BillingReadFacade, tenant_id: str) -> SubscriptionState:
        pedidos.append(tenant_id)
        return SubscriptionState("suspended", None, None, None, None, read_only=True)

    monkeypatch.setattr(BillingReadFacade, "subscription_state", suspensa)
    monkeypatch.setattr(IdentityGuard, "authorize", lambda *args, **kwargs: None)
    return pedidos


def test_ha_escrita_a_cobrar_dos_dois_lados() -> None:
    """Sem isto, uma enumeração quebrada daria zero testes e sucesso."""
    assert len(_FECHADAS) > len(_ABERTAS) > 0


def test_a_lista_de_escritas_abertas_e_exata() -> None:
    """Abrir uma escrita ao restaurante suspenso custa duas edições, e a segunda é aqui."""
    assert set(OPEN_WRITES) == {
        ("POST", "/auth/login"),
        ("POST", "/auth/refresh"),
        ("POST", "/auth/logout"),
        ("POST", "/auth/password-reset-requests"),
        ("POST", "/auth/password"),
        ("POST", "/subscription/charges"),
        ("POST", "/webhooks/asaas"),
        ("POST", "/signups"),
        ("POST", "/signups/confirmations"),
        ("POST", "/table-ordering/orders"),
        # Stage 12.4: grava mesmo no suspenso, e só o desfecho do que já saiu.
        ("PUT", "/courier-run/stops/{delivery_id}/outcome"),
    }


def test_nenhuma_escrita_aberta_esta_morta_ou_sem_motivo() -> None:
    assert _ABERTAS.issubset(_TODAS)
    assert all(len(motivo) >= _TAMANHO_MINIMO_DO_MOTIVO for motivo in OPEN_WRITES.values())


@pytest.mark.parametrize("rota", _FECHADAS, ids=_id)
def test_o_suspenso_nao_grava(client: TestClient, lidos: list[str], rota: tuple[str, str]) -> None:
    """Corpo vazio de propósito: a recusa vem antes da validação e da permissão."""
    resposta = client.request(*rota, json={}, headers=_token(Role.OWNER, "t1"))

    assert resposta.status_code == HTTPStatus.FORBIDDEN, f"{_id(rota)}: {resposta.text}"
    assert resposta.json() == {
        "detail": "a assinatura do restaurante não está em dia: só é possível consultar",
        "type": "billing_error",
        "code": "subscription_read_only",
    }
    assert lidos == ["t1"], "uma leitura por escrita"


@pytest.mark.parametrize("rota", _FECHADAS, ids=_id)
def test_escrita_sem_login_nao_passa_calada(
    client: TestClient, sem_porta: TestClient, lidos: list[str], rota: tuple[str, str]
) -> None:
    """Uma rota sem login fora da lista responde 401 com o bloqueio ligado, e 422 ou 2xx sem ele.

    A segunda metade é a que acusa: a app **sem** a porta mostra se a rota pede credencial.
    """
    sozinha = sem_porta.request(*rota, json={})

    assert sozinha.status_code == HTTPStatus.UNAUTHORIZED, (
        f"{_id(rota)} grava sem login e não está em OPEN_WRITES: veja o docstring deste arquivo"
    )
    assert client.request(*rota, json={}).status_code == HTTPStatus.UNAUTHORIZED
    assert lidos == []


@pytest.mark.parametrize("rota", sorted(_ABERTAS), ids=_id)
def test_a_escrita_aberta_nem_le_a_assinatura(
    client: TestClient, lidos: list[str], rota: tuple[str, str]
) -> None:
    """Com o token do suspenso no cabeçalho: o corpo vazio chega à validação da rota."""
    # O do provedor abre a rota do aviso, que o confere antes do corpo.
    headers = _token(Role.OWNER, "t1") | {"asaas-access-token": _TOKEN_DO_PROVEDOR}
    resposta = client.request(*rota, json={}, headers=headers)

    # O aviso sem cobrança dentro é recebido e ignorado: o provedor não pode ficar repetindo.
    aviso = rota[1].endswith("/webhooks/asaas")
    esperado = HTTPStatus.OK if aviso else HTTPStatus.UNPROCESSABLE_ENTITY
    assert resposta.status_code == esperado, resposta.text
    assert lidos == []


def test_o_admin_passa_e_agindo_como_dono_segue_o_restaurante(
    client: TestClient, lidos: list[str]
) -> None:
    rota = ("POST", f"{API_PREFIX}/restaurants")
    admin = client.request(*rota, json={}, headers=_token(Role.PLATFORM_ADMIN, None))
    assert (admin.status_code, lidos) == (HTTPStatus.UNPROCESSABLE_ENTITY, [])

    como_dono = client.request(*rota, json={}, headers=_token(Role.OWNER, "t1", act_subject="u1"))
    assert como_dono.json()["code"] == "subscription_read_only"
    assert lidos == ["t1"]


def test_desligado_ninguem_le_a_assinatura(sem_porta: TestClient, lidos: list[str]) -> None:
    resposta = sem_porta.post(
        f"{API_PREFIX}/restaurants", json={}, headers=_token(Role.OWNER, "t1")
    )

    assert (resposta.status_code, lidos) == (HTTPStatus.UNPROCESSABLE_ENTITY, [])
