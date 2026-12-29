"""Mesas, atendimento e fila da cozinha pela API contra o Postgres: o aceite da issue #354."""

import asyncio
from collections import Counter
from http import HTTPStatus
from typing import Any
from uuid import uuid4

import pytest
from httpx import AsyncClient, Response

from tests.e2e.features.ordering.conftest import Cardapio
from tests.e2e.features.staff.conftest import (
    ADMIN_EMAIL,
    API,
    SENHA_PADRAO,
    Cenario,
    auth,
    fazer_login,
)

pytestmark = pytest.mark.e2e

_CORPO_403 = {"detail": "acesso negado", "type": "forbidden"}


async def _pede(  # noqa: PLR0913 — quem, onde e o quê
    client: AsyncClient,
    tokens: dict[str, Any],
    unidade: str,
    metodo: str,
    caminho: str,
    corpo: object = None,
) -> Response:
    return await client.request(
        metodo, f"{API}/units/{unidade}{caminho}", json=corpo, headers=auth(tokens)
    )


async def _ok(  # noqa: PLR0913 — idem
    client: AsyncClient,
    tokens: dict[str, Any],
    unidade: str,
    metodo: str,
    caminho: str,
    corpo: object = None,
) -> Any:  # noqa: ANN401 — o JSON da resposta
    resposta = await _pede(client, tokens, unidade, metodo, caminho, corpo)
    assert resposta.is_success, f"{metodo} {caminho}: {resposta.status_code} {resposta.text}"
    return resposta.json()


async def _conta(client: AsyncClient, cenario: Cenario, papel: str, unidade: str) -> dict[str, Any]:
    email = f"{papel}-{unidade[:8]}@cantina.com"
    resposta = await client.post(
        f"{API}/users",
        json={"email": email, "password": SENHA_PADRAO, "role": papel, "unit_ids": [unidade]},
        headers=auth(cenario.owner),
    )
    assert resposta.status_code == HTTPStatus.CREATED, resposta.text
    return await fazer_login(client, email)


async def _mesa_aberta(
    client: AsyncClient, cenario: Cenario, cardapio: Cardapio, nome: str
) -> dict[str, Any]:
    """Uma mesa com atendimento aberto e um pedido recebido, pelo gerente."""
    quem, onde = cenario.manager, cenario.unidade_a
    mesa = await _ok(client, quem, onde, "POST", "/tables", {"name": nome})
    aberto = await _ok(client, quem, onde, "POST", f"/tables/{mesa['table_id']}/services")
    pedido = await _ok(
        client,
        quem,
        onde,
        "POST",
        f"/table-services/{aberto['service_id']}/orders",
        {"items": [cardapio.moqueca]},
    )
    return {"mesa": mesa, "servico": aberto["service_id"], "pedido": pedido}


async def test_o_funcionario_atende_a_mesa_do_inicio_ao_fim(
    client: AsyncClient, cenario: Cenario, cardapio: Cardapio
) -> None:
    unidade = cenario.unidade_a
    garcom = await _conta(client, cenario, "employee", unidade)
    eu = (await client.get(f"{API}/me", headers=auth(garcom))).json()["user_id"]
    mesa = await _ok(client, cenario.manager, unidade, "POST", "/tables", {"name": "12"})
    assert len(mesa["code"]) >= 22  # noqa: PLR2004 — 128 bits em base64url
    assert mesa["table_id"] not in mesa["code"]

    aberto = await _ok(client, garcom, unidade, "POST", f"/tables/{mesa['table_id']}/services")
    conta = f"/table-services/{aberto['service_id']}"
    agua = cardapio.agua
    primeiro = await _ok(
        client,
        garcom,
        unidade,
        "POST",
        f"{conta}/orders",
        {"items": [{**cardapio.moqueca, "note": "sem coentro"}, agua]},
    )
    segundo = await _ok(client, garcom, unidade, "POST", f"{conta}/orders", {"items": [agua]})
    assert (primeiro["author_kind"], primeiro["author_id"]) == ("attendant", eu)
    assert (primeiro["total"], primeiro["status"], primeiro["version"]) == ("184.80", "received", 1)

    fila = await _ok(client, garcom, unidade, "GET", "/kitchen-queue")
    assert fila == [
        {"table_name": "12", "order": {**primeiro, "author_name": None}},
        {"table_name": "12", "order": {**segundo, "author_name": None}},
    ]
    pendente = await _pede(client, garcom, unidade, "POST", f"{conta}/close")
    assert (pendente.status_code, pendente.json()["code"]) == (409, "pending_orders")

    for versao, estado in enumerate(("preparing", "ready", "delivered"), start=1):
        await _ok(
            client,
            garcom,
            unidade,
            "PATCH",
            f"/orders/{primeiro['order_id']}",
            {"status": estado, "expected_version": versao},
        )
    await _ok(
        client,
        garcom,
        unidade,
        "PATCH",
        f"/orders/{segundo['order_id']}",
        {"status": "cancelled", "expected_version": 1},
    )
    assert await _ok(client, garcom, unidade, "GET", "/kitchen-queue") == []
    # O nome vale também para o que já estava lançado (issue #437).
    await client.put(f"{API}/me/name", json={"name": "Gil"}, headers=auth(garcom))
    detalhe = await _ok(client, garcom, unidade, "GET", conta)
    assert [(o["status"], o["author_name"]) for o in detalhe["orders"]] == [
        ("delivered", "Gil"),
        ("cancelled", "Gil"),
    ]
    assert (detalhe["total"], detalhe["orders"][0]["items"]) == ("184.80", primeiro["items"])

    fechado = await _ok(client, garcom, unidade, "POST", f"{conta}/close")
    assert fechado["closed_by"] == eu
    [livre] = await _ok(client, garcom, unidade, "GET", "/tables")
    assert livre == {**mesa, "open_service": None}
    tarde = await _pede(client, garcom, unidade, "POST", f"{conta}/orders", {"items": [agua]})
    assert (tarde.status_code, tarde.json()["code"]) == (409, "table_service_closed")


async def test_pessoas_ao_mesmo_tempo_nao_se_atropelam(
    client: AsyncClient, cenario: Cenario, cardapio: Cardapio
) -> None:
    quem, onde = cenario.manager, cenario.unidade_a
    mesa = await _ok(client, quem, onde, "POST", "/tables", {"name": "12"})
    abrir = f"/tables/{mesa['table_id']}/services"

    aberturas = await asyncio.gather(*(_pede(client, quem, onde, "POST", abrir) for _ in range(8)))

    assert Counter(r.status_code for r in aberturas) == {201: 1, 409: 7}
    servico = next(r.json()["service_id"] for r in aberturas if r.is_success)
    pedido = await _ok(
        client,
        quem,
        onde,
        "POST",
        f"/table-services/{servico}/orders",
        {"items": [cardapio.moqueca]},
    )
    mudancas = await asyncio.gather(
        *(
            _pede(
                client,
                quem,
                onde,
                "PATCH",
                f"/orders/{pedido['order_id']}",
                {"status": estado, "expected_version": 1},
            )
            for estado in ("preparing", "cancelled") * 4
        )
    )
    assert Counter(r.status_code for r in mudancas) == {200: 1, 409: 7}


async def test_o_envio_repetido_do_atendente_cria_um_pedido(
    client: AsyncClient, cenario: Cenario, cardapio: Cardapio
) -> None:
    quem, onde = cenario.manager, cenario.unidade_a
    aberta = await _mesa_aberta(client, cenario, cardapio, "12")
    caminho = f"/table-services/{aberta['servico']}/orders"
    corpo = {"items": [cardapio.agua], "request_id": str(uuid4())}

    respostas = await asyncio.gather(
        *(_pede(client, quem, onde, "POST", caminho, corpo) for _ in range(4))
    )
    outro = await _pede(client, quem, onde, "POST", caminho, {**corpo, "items": [cardapio.moqueca]})

    assert {r.status_code for r in respostas} == {HTTPStatus.CREATED}
    assert len({r.text for r in respostas}) == 1
    assert (outro.status_code, outro.json()["code"]) == (409, "order_request_reused")
    fila = await _ok(client, quem, onde, "GET", "/kitchen-queue")
    assert len(fila) == 2  # noqa: PLR2004 — o de `_mesa_aberta` e este


async def test_as_recusas_de_negocio(
    client: AsyncClient, cenario: Cenario, cardapio: Cardapio
) -> None:
    quem, onde = cenario.manager, cenario.unidade_a
    ocupada = await _mesa_aberta(client, cenario, cardapio, "12")
    mesa, pedido = ocupada["mesa"]["table_id"], ocupada["pedido"]["order_id"]
    velha = await _ok(client, quem, onde, "POST", "/tables", {"name": "13"})
    await _ok(client, quem, onde, "PATCH", f"/tables/{velha['table_id']}", {"active": False})

    casos = [
        ("POST", "/tables", {"name": "12"}, 409, "duplicate_table_name"),
        ("PATCH", f"/tables/{velha['table_id']}", {"name": "12"}, 409, "duplicate_table_name"),
        ("PATCH", f"/tables/{mesa}", {"active": False}, 409, "table_occupied"),
        ("POST", f"/tables/{velha['table_id']}/services", None, 409, "inactive_table"),
        ("POST", f"/tables/{mesa}/services", None, 409, "table_already_open"),
        ("POST", "/tables/nada/services", None, 404, "dining_table_not_found"),
        ("GET", "/table-services/nada", None, 404, "table_service_not_found"),
        (
            "PATCH",
            f"/orders/{pedido}",
            {"status": "delivered", "expected_version": 1},
            409,
            "invalid_status_transition",
        ),
        (
            "PATCH",
            f"/orders/{pedido}",
            {"status": "preparing", "expected_version": 2},
            409,
            "order_version_conflict",
        ),
        (
            "PATCH",
            "/orders/nada",
            {"status": "preparing", "expected_version": 1},
            404,
            "order_not_found",
        ),
        (
            "POST",
            f"/table-services/{ocupada['servico']}/orders",
            {"items": []},
            422,
            "invalid_order",
        ),
        (
            "POST",
            f"/table-services/{ocupada['servico']}/orders",
            {"items": [{**cardapio.moqueca, "product_id": "nada"}]},
            409,
            "product_not_on_menu",
        ),
    ]
    for metodo, caminho, corpo, status, code in casos:
        resposta = await _pede(client, quem, onde, metodo, caminho, corpo)
        assert (resposta.status_code, resposta.json()["code"]) == (status, code), caminho


async def test_trocar_o_codigo_e_a_mesa_alheia(
    client: AsyncClient, cenario: Cenario, cardapio: Cardapio
) -> None:
    quem, onde = cenario.manager, cenario.unidade_a
    ocupada = await _mesa_aberta(client, cenario, cardapio, "12")
    mesa = ocupada["mesa"]

    trocada = await _ok(client, quem, onde, "POST", f"/tables/{mesa['table_id']}/code")
    assert trocada == {**mesa, "code": trocada["code"]}
    assert trocada["code"] != mesa["code"]

    # A mesa, o atendimento e o pedido da unidade A não existem para quem os pede pela B.
    alheios = [
        ("PATCH", f"/tables/{mesa['table_id']}", {"name": "x"}),
        ("GET", f"/table-services/{ocupada['servico']}", None),
        ("POST", f"/table-services/{ocupada['servico']}/close", None),
        (
            "PATCH",
            f"/orders/{ocupada['pedido']['order_id']}",
            {"status": "preparing", "expected_version": 1},
        ),
    ]
    for metodo, caminho, corpo in alheios:
        resposta = await _pede(client, cenario.owner, cenario.unidade_b, metodo, caminho, corpo)
        assert resposta.status_code == HTTPStatus.NOT_FOUND, caminho
    assert await _ok(client, cenario.owner, cenario.unidade_b, "GET", "/kitchen-queue") == []


async def test_matriz_papel_por_rota(
    client: AsyncClient, cenario: Cenario, cardapio: Cardapio
) -> None:
    """Todo papel do restaurante opera na unidade dele; mesa é de dono e gerente (ADR 11.1.0002)."""
    admin = await fazer_login(client, ADMIN_EMAIL)
    como_dono = await client.post(
        f"{API}/auth/impersonation",
        json={"restaurant_id": cenario.restaurante_id},
        headers=auth(admin),
    )
    assert como_dono.status_code == HTTPStatus.OK, como_dono.text
    aqui, outra = cenario.unidade_a, cenario.unidade_b
    # ator → (opera pedido na unidade A, cadastra mesa nela)
    atores: dict[str, tuple[dict[str, Any], bool, bool]] = {
        "dono": (cenario.owner, True, True),
        "gerente da unidade": (await _conta(client, cenario, "manager", aqui), True, True),
        "rh da unidade": (await _conta(client, cenario, "hr", aqui), True, False),
        "funcionario da unidade": (await _conta(client, cenario, "employee", aqui), True, False),
        "gerente de outra": (await _conta(client, cenario, "manager", outra), False, False),
        "rh de outra": (await _conta(client, cenario, "hr", outra), False, False),
        "funcionario de outra": (await _conta(client, cenario, "employee", outra), False, False),
        "admin": (admin, False, False),
        "admin como dono": (como_dono.json(), True, True),
    }

    for numero, (ator, (tokens, opera, cadastra)) in enumerate(atores.items()):
        ocupada = await _mesa_aberta(client, cenario, cardapio, f"Ocupada {numero}")
        livre = await _ok(
            client, cenario.manager, aqui, "POST", "/tables", {"name": f"Livre {numero}"}
        )
        servico = f"/table-services/{ocupada['servico']}"
        rotas: list[tuple[str, str, Any, HTTPStatus, bool]] = [
            ("GET", "/tables", None, HTTPStatus.OK, opera),
            ("GET", "/kitchen-queue", None, HTTPStatus.OK, opera),
            ("GET", servico, None, HTTPStatus.OK, opera),
            ("POST", f"/tables/{livre['table_id']}/services", None, HTTPStatus.CREATED, opera),
            ("POST", f"{servico}/orders", {"items": [cardapio.moqueca]}, HTTPStatus.CREATED, opera),
            (
                "PATCH",
                f"/orders/{ocupada['pedido']['order_id']}",
                {"status": "cancelled", "expected_version": 1},
                HTTPStatus.OK,
                opera,
            ),
            # Autorizado, para em 409: há pedido por entregar, o que esta tabela lançou.
            ("POST", f"{servico}/close", None, HTTPStatus.CONFLICT, opera),
            ("POST", "/tables", {"name": f"Nova {numero}"}, HTTPStatus.CREATED, cadastra),
            (
                "PATCH",
                f"/tables/{livre['table_id']}",
                {"name": f"Outra {numero}"},
                HTTPStatus.OK,
                cadastra,
            ),
            ("POST", f"/tables/{livre['table_id']}/code", None, HTTPStatus.OK, cadastra),
        ]
        for metodo, caminho, corpo, sucesso, permitido in rotas:
            resposta = await _pede(client, tokens, aqui, metodo, caminho, corpo)
            caso = f"{ator}: {metodo} {caminho} -> {resposta.status_code} {resposta.text}"
            assert resposta.status_code == (sucesso if permitido else HTTPStatus.FORBIDDEN), caso
            if not permitido:
                assert resposta.json() == _CORPO_403, caso


async def test_unidade_inexistente_e_403_como_a_alheia(
    client: AsyncClient, cenario: Cenario
) -> None:
    resposta = await _pede(client, cenario.owner, "nao-existe", "GET", "/tables")

    assert (resposta.status_code, resposta.json()) == (HTTPStatus.FORBIDDEN, _CORPO_403)


async def test_rh_continua_criando_gerente(client: AsyncClient, cenario: Cenario) -> None:
    """`manage_tables` é do gerente e não do RH; a decisão da issue #269 segue valendo."""
    rh = await _conta(client, cenario, "hr", cenario.unidade_a)
    resposta = await client.post(
        f"{API}/users",
        json={
            "email": "gerente-do-rh@cantina.com",
            "password": SENHA_PADRAO,
            "role": "manager",
            "unit_ids": [cenario.unidade_a],
        },
        headers=auth(rh),
    )

    assert resposta.status_code == HTTPStatus.CREATED, resposta.text
