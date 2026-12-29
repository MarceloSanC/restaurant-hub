"""O cliente na mesa, sem login, pela API contra o Postgres: o aceite da issue #385."""

import asyncio
from collections import Counter
from http import HTTPStatus
from typing import Any
from uuid import uuid4

import pytest
from httpx import ASGITransport, AsyncClient, Response
from sqlalchemy import Engine

from restaurant_hub.shared.infrastructure.config.settings import Settings
from restaurant_hub.shared.infrastructure.http.app import create_app
from tests.e2e.features.catalog.test_products_flow import _outro_dono
from tests.e2e.features.ordering.conftest import Cardapio, por_a_venda
from tests.e2e.features.staff.conftest import API, Cenario, auth
from tests.fakes.shared.recording_email_sender import RecordingEmailSender

pytestmark = pytest.mark.e2e

_PUBLICA = f"{API}/table-ordering"


async def _equipe(
    client: AsyncClient,
    cenario: Cenario,
    metodo: str,
    caminho: str,
    corpo: object = None,
) -> Any:  # noqa: ANN401 — o JSON da resposta
    """Uma ação do gerente na unidade A, que tem de dar certo."""
    resposta = await client.request(
        metodo,
        f"{API}/units/{cenario.unidade_a}{caminho}",
        json=corpo,
        headers=auth(cenario.manager),
    )
    assert resposta.is_success, f"{metodo} {caminho}: {resposta.status_code} {resposta.text}"
    return resposta.json() if resposta.content else None


async def _modulo(client: AsyncClient, tokens: dict[str, Any], *, ligado: bool) -> None:
    """O dono liga ou desliga os pedidos em mesa."""
    atual = (await client.get(f"{API}/module-settings", headers=auth(tokens))).json()
    resposta = await client.put(
        f"{API}/module-settings",
        json={
            "modules": {**atual["modules"], "ordering": ligado},
            "expected_version": atual["version"],
        },
        headers=auth(tokens),
    )
    assert resposta.is_success, resposta.text


async def _ve(client: AsyncClient, codigo: str, caminho: str = "/orders") -> Response:
    return await client.get(f"{_PUBLICA}{caminho}", headers={"Table-Code": codigo})


async def _pede(
    client: AsyncClient, codigo: str, visita: object, *itens: object, chave: str | None = None
) -> Response:
    return await client.post(
        f"{_PUBLICA}/orders",
        json={"visit_id": visita, "request_id": chave or str(uuid4()), "items": list(itens)},
        headers={"Table-Code": codigo},
    )


@pytest.fixture
async def mesa(client: AsyncClient, cenario: Cenario, cardapio: Cardapio) -> dict[str, Any]:
    """A mesa 12, livre, num restaurante com o módulo ligado."""
    await _modulo(client, cenario.owner, ligado=True)
    criada: dict[str, Any] = await _equipe(client, cenario, "POST", "/tables", {"name": "12"})
    return criada


async def _abre(client: AsyncClient, cenario: Cenario, mesa: dict[str, Any]) -> str:
    aberto = await _equipe(client, cenario, "POST", f"/tables/{mesa['table_id']}/services")
    return str(aberto["service_id"])


async def test_o_cliente_ve_o_cardapio_pede_e_acompanha(
    client: AsyncClient, cenario: Cenario, cardapio: Cardapio, mesa: dict[str, Any]
) -> None:
    antes = (await _ve(client, mesa["code"], "/menu")).json()
    assert (antes["table_name"], antes["visit_id"]) == ("12", None)
    assert [p["name"] for g in antes["groups"] for p in g["products"]] == ["Moqueca", "Água"]
    sem_atendimento = await _pede(client, mesa["code"], "qualquer", cardapio.moqueca)
    assert (sem_atendimento.status_code, sem_atendimento.json()["code"]) == (
        409,
        "table_service_closed",
    )

    servico = await _abre(client, cenario, mesa)
    visita = (await _ve(client, mesa["code"], "/menu")).json()["visit_id"]
    assert visita == servico
    feito = await _pede(client, mesa["code"], visita, {**cardapio.moqueca, "note": "sem coentro"})
    assert feito.status_code == HTTPStatus.CREATED, feito.text
    assert feito.headers["cache-control"] == "no-store"
    assert feito.json() == {
        "items": [
            {
                "name": "Moqueca",
                "unit_price": "89.90",
                "quantity": 2,
                "note": "sem coentro",
                "total": "179.80",
            }
        ],
        "total": "179.80",
        "placed_at": feito.json()["placed_at"],
        "status": "received",
    }

    # A cozinha o recebe como pedido da mesa, e o que o atendente lança o cliente também vê.
    [na_fila] = await _equipe(client, cenario, "GET", "/kitchen-queue")
    assert (na_fila["table_name"], na_fila["order"]["author_kind"]) == ("12", "table")
    assert na_fila["order"]["author_id"] is None
    await _equipe(
        client, cenario, "POST", f"/table-services/{servico}/orders", {"items": [cardapio.agua]}
    )
    await _equipe(
        client,
        cenario,
        "PATCH",
        f"/orders/{na_fila['order']['order_id']}",
        {"status": "preparing", "expected_version": 1},
    )
    visto = (await _ve(client, mesa["code"])).json()
    assert [(o["status"], o["total"]) for o in visto["orders"]] == [
        ("preparing", "179.80"),
        ("received", "5.00"),
    ]
    assert (visto["table_name"], visto["visit_id"], visto["total"]) == ("12", servico, "184.80")


async def test_a_resposta_publica_nao_tem_dado_da_equipe_nem_id_que_nao_precisa(
    client: AsyncClient, cenario: Cenario, cardapio: Cardapio, mesa: dict[str, Any]
) -> None:
    servico = await _abre(client, cenario, mesa)
    pedido = await _equipe(
        client, cenario, "POST", f"/table-services/{servico}/orders", {"items": [cardapio.agua]}
    )
    feito = await _pede(client, mesa["code"], servico, cardapio.moqueca)
    respostas = [
        await _ve(client, mesa["code"], "/menu"),
        await _ve(client, mesa["code"]),
        feito,
    ]

    segredos = [
        cenario.restaurante_id,
        cenario.unidade_a,
        mesa["table_id"],
        mesa["code"],
        pedido["order_id"],
        pedido["author_id"],
    ]
    for resposta in respostas:
        assert resposta.is_success, resposta.text
        for segredo in segredos:
            assert segredo not in resposta.text
    assert set(feito.json()) == {"items", "total", "placed_at", "status"}


async def test_codigo_inexistente_trocado_ou_de_restaurante_fechado_respondem_igual(
    client: AsyncClient,
    cenario: Cenario,
    cardapio: Cardapio,
    mesa: dict[str, Any],
    caixa_de_entrada: RecordingEmailSender,
) -> None:
    servico = await _abre(client, cenario, mesa)
    assert (await _pede(client, mesa["code"], servico, cardapio.moqueca)).is_success
    nova = await _equipe(client, cenario, "POST", f"/tables/{mesa['table_id']}/code")
    # Um código do primeiro restaurante nunca alcança o cardápio do segundo, e vice-versa.
    outro = await _outro_dono(client, caixa_de_entrada)
    await _modulo(client, outro, ligado=True)
    await por_a_venda(client, outro, "Do outro", "1.00")

    recusas = []
    for codigo in ("n" * 22, mesa["code"], "", "curto"):
        recusas += [
            await _ve(client, codigo, "/menu"),
            await _ve(client, codigo),
            await _pede(client, codigo, servico, cardapio.moqueca),
        ]
    seguinte = (await _ve(client, nova["code"])).json()
    assert (seguinte["visit_id"], len(seguinte["orders"])) == (servico, 1)
    cardapio_visto = (await _ve(client, nova["code"], "/menu")).text
    assert "Do outro" not in cardapio_visto

    await _modulo(client, cenario.owner, ligado=False)
    recusas += [
        await _ve(client, nova["code"], "/menu"),
        await _ve(client, nova["code"]),
        await _pede(client, nova["code"], servico, cardapio.moqueca),
    ]
    assert {r.status_code for r in recusas} == {HTTPStatus.NOT_FOUND}
    assert len({r.text for r in recusas}) == 1
    # A equipe segue atendendo: o módulo desligado não fecha as rotas dela (ADR 13.6.0001 §4).
    detalhe = await _equipe(client, cenario, "GET", f"/table-services/{servico}")
    assert len(detalhe["orders"]) == 1


async def test_a_mesa_do_outro_restaurante_mostra_so_o_que_e_dele(
    client: AsyncClient,
    cenario: Cenario,
    cardapio: Cardapio,
    mesa: dict[str, Any],
    caixa_de_entrada: RecordingEmailSender,
) -> None:
    servico = await _abre(client, cenario, mesa)
    outro = await _outro_dono(client, caixa_de_entrada)
    await _modulo(client, outro, ligado=True)
    dele = await por_a_venda(client, outro, "Do outro", "1.00")
    restaurante = (await client.get(f"{API}/me", headers=auth(outro))).json()["restaurant"]["id"]
    unidade = await client.post(
        f"{API}/restaurants/{restaurante}/units", json={"name": "Centro"}, headers=auth(outro)
    )
    assert unidade.is_success, unidade.text
    criada = await client.post(
        f"{API}/units/{unidade.json()['id']}/tables", json={"name": "1"}, headers=auth(outro)
    )
    assert criada.is_success, criada.text
    codigo = criada.json()["code"]

    menu = (await _ve(client, codigo, "/menu")).json()
    assert [p["name"] for g in menu["groups"] for p in g["products"]] == ["Do outro"]
    # O atendimento e o produto de um não servem no código do outro.
    alheio = await _pede(client, codigo, servico, {"product_id": dele, "quantity": 1})
    assert (alheio.status_code, alheio.json()["code"]) == (409, "table_service_closed")
    produto = await _pede(client, mesa["code"], servico, {"product_id": dele, "quantity": 1})
    assert (produto.status_code, produto.json()["code"]) == (409, "product_not_on_menu")


async def test_o_cliente_do_atendimento_seguinte_nao_ve_o_anterior(
    client: AsyncClient, cenario: Cenario, cardapio: Cardapio, mesa: dict[str, Any]
) -> None:
    primeiro = await _abre(client, cenario, mesa)
    assert (await _pede(client, mesa["code"], primeiro, cardapio.moqueca)).is_success
    [na_fila] = await _equipe(client, cenario, "GET", "/kitchen-queue")
    pedido = f"/orders/{na_fila['order']['order_id']}"
    for versao, estado in enumerate(("preparing", "ready", "delivered"), start=1):
        mudanca = {"status": estado, "expected_version": versao}
        await _equipe(client, cenario, "PATCH", pedido, mudanca)
    await _equipe(client, cenario, "POST", f"/table-services/{primeiro}/close")

    vazia = (await _ve(client, mesa["code"])).json()
    assert vazia == {"table_name": "12", "visit_id": None, "orders": [], "total": "0.00"}

    segundo = await _abre(client, cenario, mesa)
    visto = (await _ve(client, mesa["code"])).json()
    assert visto == {"table_name": "12", "visit_id": segundo, "orders": [], "total": "0.00"}
    # A tela esquecida aberta pelo cliente anterior não pede na conta do seguinte.
    atrasado = await _pede(client, mesa["code"], primeiro, cardapio.moqueca)
    assert (atrasado.status_code, atrasado.json()["code"]) == (409, "table_service_closed")


async def test_o_envio_repetido_ao_mesmo_tempo_cria_um_pedido(
    client: AsyncClient, cenario: Cenario, cardapio: Cardapio, mesa: dict[str, Any]
) -> None:
    servico = await _abre(client, cenario, mesa)
    chave = str(uuid4())

    respostas = await asyncio.gather(
        *(_pede(client, mesa["code"], servico, cardapio.moqueca, chave=chave) for _ in range(8))
    )

    assert {r.status_code for r in respostas} == {HTTPStatus.CREATED}
    assert len({r.text for r in respostas}) == 1
    assert len(await _equipe(client, cenario, "GET", "/kitchen-queue")) == 1
    diferente = await _pede(client, mesa["code"], servico, cardapio.agua, chave=chave)
    assert (diferente.status_code, diferente.json()["code"]) == (409, "order_request_reused")


async def test_esgotado_fora_do_cardapio_e_preco_enviado_sao_recusados(
    client: AsyncClient, cenario: Cenario, cardapio: Cardapio, mesa: dict[str, Any]
) -> None:
    servico = await _abre(client, cenario, mesa)
    agua = cardapio.agua["product_id"]
    await _equipe(client, cenario, "PUT", f"/menu/{agua}/sold-out", {"sold_out": True})
    fora = await client.post(
        f"{API}/products", json={"name": "Fora do cardápio"}, headers=auth(cenario.owner)
    )

    for item, status, code in (
        (cardapio.agua, 409, "product_sold_out"),
        ({"product_id": fora.json()["id"], "quantity": 1}, 409, "product_not_on_menu"),
        ({**cardapio.moqueca, "unit_price": "0.01"}, 422, None),
        ({**cardapio.moqueca, "name": "Outro nome"}, 422, None),
    ):
        recusa = await _pede(client, mesa["code"], servico, cardapio.moqueca, item)
        assert (recusa.status_code, recusa.json().get("code")) == (status, code), recusa.text
        pela_equipe = await client.post(
            f"{API}/units/{cenario.unidade_a}/table-services/{servico}/orders",
            json={"items": [item]},
            headers=auth(cenario.manager),
        )
        assert (pela_equipe.status_code, pela_equipe.json().get("code")) == (status, code)
    assert await _equipe(client, cenario, "GET", "/kitchen-queue") == []


async def test_o_limite_por_origem(engine: Engine, settings_e2e: Settings) -> None:
    """O da mesa é medido no use case; aqui, que a configuração chega à borda de verdade."""
    limites = settings_e2e.model_copy(update={"table_ordering_refused_limit": 5})
    app = create_app(limites)
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://testserver") as um:
        respostas = [await _ve(um, "n" * 22) for _ in range(7)]
    vizinho = ASGITransport(app=app, client=("203.0.113.9", 1))
    async with AsyncClient(transport=vizinho, base_url="http://testserver") as outro:
        respostas.append(await _ve(outro, "n" * 22))

    # Na virada do minuto a contagem recomeça, então só o excesso é certo.
    contagem = Counter(r.status_code for r in respostas[:7])
    assert contagem[HTTPStatus.TOO_MANY_REQUESTS] in {1, 2}, contagem
    recusada = next(r for r in respostas if r.status_code == HTTPStatus.TOO_MANY_REQUESTS)
    assert 1 <= int(recusada.headers["retry-after"]) <= 60  # noqa: PLR2004
    assert respostas[-1].status_code == HTTPStatus.NOT_FOUND
