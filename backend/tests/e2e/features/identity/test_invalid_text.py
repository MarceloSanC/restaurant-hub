"""Texto que o Postgres ou a codificação recusam nunca vira 500 (issue #425).

Varre **cada texto** que identity e o cadastro público recebem, no corpo e no caminho, com quatro
valores: o byte NUL e o surrogate solto, que o JSON aceita e o driver do banco não; o texto
comprido demais para uma chave de índice; e o vazio.

As rotas são conferidas contra a app: rota nova destes dois módulos reprova até entrar aqui.
"""

import hashlib
import itertools
import json
from collections.abc import Iterator
from http import HTTPStatus
from typing import Any
from urllib.parse import quote

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient, Response

from restaurant_hub.features.billing.adapters.inbound.http import (
    signup_availability_router,
    signup_router,
)
from restaurant_hub.features.identity.adapters.inbound.http import router as identity_router
from restaurant_hub.features.identity.domain.entities.user import User
from restaurant_hub.shared.infrastructure.config.settings import Settings
from tests.e2e.features.identity.conftest import (
    ADMIN_EMAIL,
    API,
    SENHA_PADRAO,
    auth,
    corpo_tenant,
    fazer_login,
    login_do_dono,
)
from tests.fakes.shared.recording_email_sender import RecordingEmailSender

pytestmark = pytest.mark.e2e

_DONO = "dono@cantina.com"

# Sem repetição: o Postgres comprime o texto repetido, e ele caberia no índice.
_COMPRIDO = "".join(hashlib.sha256(str(i).encode()).hexdigest() for i in range(200))
_INVALIDOS = {
    "nul": "a\x00b",
    "surrogate": "a\ud800b",
    "comprido": _COMPRIDO,
    "vazio": "",
}

# (método, caminho) -> quem chama e o corpo válido. Os ids vêm do cenário, e `{novo}` é um e-mail
# diferente a cada pedido: repetido, o 409 esconderia o campo que se quer testar.
_CORPOS: dict[tuple[str, str], tuple[str | None, dict[str, Any]]] = {
    ("POST", "/auth/login"): (None, {"email": _DONO, "password": "senha-errada"}),
    ("POST", "/auth/refresh"): (None, {"refresh_token": "x"}),
    ("POST", "/auth/logout"): (None, {"refresh_token": "x"}),
    ("POST", "/auth/password-reset-requests"): (None, {"email": _DONO}),
    ("POST", "/auth/password"): (None, {"token": "x", "password": SENHA_PADRAO}),
    ("POST", "/auth/impersonation"): ("admin", {"restaurant_id": "{restaurant_id}"}),
    ("GET", "/platform/restaurants"): ("admin", {}),
    ("POST", "/restaurants"): (
        "admin",
        {"name": "Bistrô", "owner": {"email": "{novo}", "name": "Ana"}},
    ),
    ("POST", "/restaurants/{restaurant_id}/owners"): ("admin", {"email": "{novo}", "name": "Ana"}),
    ("PATCH", "/restaurants/{restaurant_id}/owners/{user_id}"): ("admin", {"email": "{novo}"}),
    ("POST", "/restaurants/{restaurant_id}/units"): (
        "dono",
        {"name": "Centro", "timezone": "America/Manaus"},
    ),
    ("PATCH", "/restaurants/{restaurant_id}/units/{unit_id}"): (
        "dono",
        {"name": "Centro", "timezone": "America/Manaus"},
    ),
    ("GET", "/me"): ("dono", {}),
    ("PUT", "/me/name"): ("dono", {"name": "Ana"}),
    ("GET", "/users"): ("dono", {}),
    ("POST", "/users"): (
        "dono",
        {
            "email": "{novo}",
            "password": SENHA_PADRAO,
            "role": "manager",
            "unit_ids": ["{unit_id}"],
            "name": "Bia",
        },
    ),
    ("POST", "/users/invitations"): (
        "dono",
        {"email": "{novo}", "role": "manager", "unit_ids": ["{unit_id}"], "name": "Bia"},
    ),
    ("PATCH", "/users/{user_id}"): ("dono", {"role": "manager", "unit_ids": ["{unit_id}"]}),
    ("POST", "/users/{user_id}/deactivation"): ("dono", {}),
    ("POST", "/users/{user_id}/reactivation"): ("dono", {}),
    ("POST", "/users/{user_id}/setup-link"): ("dono", {}),
    ("GET", "/module-settings"): ("dono", {}),
    ("PUT", "/module-settings"): ("dono", {"modules": {"scheduling": True}, "expected_version": 0}),
    ("GET", "/signups/availability"): (None, {}),
    ("POST", "/signups"): (
        None,
        {
            "restaurant_name": "Bistrô",
            "owner_name": "Ana",
            "email": "ana@bistro.com",
            "accepted_terms_version": "2027-01",
        },
    ),
    ("POST", "/signups/confirmations"): (None, {"token": "x"}),
}


@pytest.fixture
def settings_e2e(settings_e2e: Settings) -> Settings:
    """Cadastro aberto, e os limites fora do caminho: a varredura faz dezenas de pedidos."""
    return settings_e2e.model_copy(
        update={
            "signup_enabled": True,
            "signup_terms_version": "2027-01",
            "signup_max_per_origin": 1000,
            "signup_max_per_email": 1000,
            "login_origin_limit": 1000,
            "login_account_limit": 1000,
            "password_reset_origin_limit": 1000,
            "password_reset_account_limit": 1000,
        }
    )


def _variantes(valor: Any, invalido: str) -> Iterator[Any]:  # noqa: ANN401
    """O corpo com **um** texto trocado por vez, em qualquer profundidade, chaves inclusive."""
    if isinstance(valor, str):
        yield invalido
        # Também com o resto do texto válido: um e-mail continua com cara de e-mail.
        yield f"{invalido}{valor}"
    elif isinstance(valor, dict):
        for chave, filho in valor.items():
            yield from ({**valor, chave: troca} for troca in _variantes(filho, invalido))
            yield {**valor, invalido: filho}
    elif isinstance(valor, list):
        for i, filho in enumerate(valor):
            yield from ([*valor[:i], t, *valor[i + 1 :]] for t in _variantes(filho, invalido))


_novos = itertools.count()


def _preenche(valor: Any, ids: dict[str, str]) -> Any:  # noqa: ANN401
    texto = json.dumps(valor)
    for nome, real in {**ids, "novo": f"novo{next(_novos)}@x.com"}.items():
        texto = texto.replace(f"{{{nome}}}", real)
    return json.loads(texto)


def test_toda_rota_dos_dois_routers_esta_na_varredura() -> None:
    rotas = {
        (metodo, rota.path)  # type: ignore[attr-defined]
        for router in (
            identity_router.router,
            signup_router.router,
            signup_availability_router.router,
        )
        for rota in router.routes
        for metodo in rota.methods  # type: ignore[attr-defined]
    }

    assert rotas == set(_CORPOS)


async def test_nenhum_texto_invalido_vira_500(
    app_e2e: FastAPI, admin_semeado: User, caixa_de_entrada: RecordingEmailSender
) -> None:
    async with AsyncClient(
        # Sem isto o cliente levantaria a exceção da app em vez de mostrar o 500.
        transport=ASGITransport(app=app_e2e, raise_app_exceptions=False),
        base_url="http://testserver",
    ) as client:
        admin = auth(await fazer_login(client, ADMIN_EMAIL))
        criado = await client.post(
            f"{API}/restaurants", json=corpo_tenant("Cantina", _DONO), headers=admin
        )
        dono = auth(await login_do_dono(client, caixa_de_entrada, _DONO))
        ids = {"restaurant_id": criado.json()["id"]}
        unidade = await client.post(
            f"{API}/restaurants/{ids['restaurant_id']}/units", json={"name": "Um"}, headers=dono
        )
        ids["unit_id"] = unidade.json()["id"]
        # O alvo das edições é outra conta: na própria, o 409 esconderia o resto.
        gerente = await client.post(
            f"{API}/users", json=_preenche(_CORPOS["POST", "/users"][1], ids), headers=dono
        )
        ids["user_id"] = gerente.json()["id"]
        credenciais = {"admin": admin, "dono": dono, None: {}}

        async def envia(metodo: str, caminho: str, corpo: Any, quem: str | None) -> Response:  # noqa: ANN401
            return await client.request(
                metodo,
                f"{API}{caminho}",
                # Em ASCII, com escape: o `json=` do httpx não codifica um surrogate solto.
                content=json.dumps(corpo) if corpo else None,
                headers={"Content-Type": "application/json", **credenciais[quem]},
            )

        falhas = []
        for (metodo, caminho), (quem, corpo) in _CORPOS.items():
            for nome, invalido in _INVALIDOS.items():
                pedidos = [(caminho.format(**ids), c) for c in _variantes(corpo, invalido)]
                if invalido:
                    pedidos += [
                        (
                            caminho.format(
                                **{**ids, p: quote(invalido, safe="", errors="surrogatepass")}
                            ),
                            corpo,
                        )
                        for p in ids
                        if f"{{{p}}}" in caminho
                    ]
                for alvo, enviado in pedidos:
                    resposta = await envia(metodo, alvo, _preenche(enviado, ids), quem)
                    if resposta.status_code >= HTTPStatus.INTERNAL_SERVER_ERROR:
                        falhas.append((metodo, caminho, nome, json.dumps(enviado)[:120]))

    assert falhas == []
