"""O pedido da mesa e o caixa, pela API e pelo comando, contra o Postgres: o aceite da issue #414.

O PDV é o Eyemobile falso em loopback; nada sai da máquina.
"""

from collections.abc import Iterator
from http import HTTPStatus
from typing import Any

import pytest
from cryptography.fernet import Fernet
from httpx import AsyncClient
from pydantic import SecretStr

from restaurant_hub import cli
from restaurant_hub.composition_root import wire_command_dependencies
from restaurant_hub.shared.infrastructure.config.settings import Settings
from tests.e2e.features.ordering.conftest import Cardapio
from tests.e2e.features.staff.conftest import API, Cenario, auth
from tests.fakes.features.pos import eyemobile_server as eye
from tests.fakes.features.pos.eyemobile_order_server import OrderState, open_state, order_server

pytestmark = pytest.mark.e2e


@pytest.fixture
def pdv() -> Iterator[OrderState]:
    state = open_state()
    state.shops = [eye.shop("loja-1", "Matriz")]
    with order_server(state):
        yield state


@pytest.fixture
def settings_e2e(database_url: str, pdv: OrderState) -> Settings:
    """Os `Settings` do e2e com o PDV de loopback e o envio ligado."""
    return Settings(  # type: ignore[call-arg]
        _env_file=None,
        database_url=database_url,
        jwt_secret_key="segredo-de-teste-e2e-com-32-bytes-ou-mais",
        eyemobile_base_url=pdv.base_url,
        pos_credential_keys=SecretStr(f"teste:{Fernet.generate_key().decode()}"),
        pos_order_sending_enabled=True,
    )


class _Unidade:
    """A unidade A vista pelo gerente, e o comando agendado."""

    def __init__(self, client: AsyncClient, cenario: Cenario, settings: Settings) -> None:
        self._client = client
        self._cenario = cenario
        self._settings = settings

    async def pede(self, metodo: str, caminho: str, corpo: object = None) -> Any:  # noqa: ANN401
        resposta = await self._client.request(
            metodo,
            f"{API}/units/{self._cenario.unidade_a}{caminho}",
            json=corpo,
            headers=auth(self._cenario.manager),
        )
        assert resposta.is_success, f"{metodo} {caminho}: {resposta.status_code} {resposta.text}"
        return resposta.json() if resposta.content else None

    async def liga_o_pdv(self) -> None:
        dono = auth(self._cenario.owner)
        chaves = {"access_key": eye.ACCESS_KEY, "secret_key": eye.SECRET_KEY}
        for caminho, corpo in (
            ("/pos/connection/credentials", chaves),
            (f"/units/{self._cenario.unidade_a}/pos-shop", {"shop_id": "loja-1"}),
        ):
            resposta = await self._client.put(f"{API}{caminho}", json=corpo, headers=dono)
            assert resposta.is_success, resposta.text

    async def lanca(self, *itens: dict[str, Any], mesa: str = "12") -> dict[str, Any]:
        """Um pedido numa mesa nova, com o atendimento dele."""
        nova = await self.pede("POST", "/tables", {"name": mesa})
        aberto = await self.pede("POST", f"/tables/{nova['table_id']}/services")
        conta = f"/table-services/{aberto['service_id']}"
        pedido: dict[str, Any] = await self.pede("POST", f"{conta}/orders", {"items": list(itens)})
        return pedido

    async def muda(self, pedido: dict[str, Any], *estados: str) -> None:
        for versao, estado in enumerate(estados, start=1):
            corpo = {"status": estado, "expected_version": versao}
            await self.pede("PATCH", f"/orders/{pedido['order_id']}", corpo)

    async def caixa(self) -> list[dict[str, Any]]:
        lista: list[dict[str, Any]] = await self.pede("GET", "/till-orders")
        return lista

    async def vai_sozinho(self) -> bool:
        resposta: dict[str, Any] = await self.pede("GET", "/till-sending")
        assert list(resposta) == ["sends_orders"]
        return bool(resposta["sends_orders"])

    def envia(self) -> int:
        """O comando `send-table-orders`, com a configuração do teste."""
        return cli.run(wire_command_dependencies(self._settings).table_order_sending)


@pytest.fixture
def unidade(client: AsyncClient, cenario: Cenario, settings_e2e: Settings) -> _Unidade:
    return _Unidade(client, cenario, settings_e2e)


@pytest.fixture
async def moqueca(client: AsyncClient, cenario: Cenario, cardapio: Cardapio) -> dict[str, Any]:
    """A moqueca com código no PDV; a água fica sem."""
    resposta = await client.put(
        f"{API}/products/{cardapio.moqueca['product_id']}",
        json={
            "name": "Moqueca",
            "group": None,
            "pos_code": "PDV-1",
            "active": True,
            "expected_version": 1,
        },
        headers=auth(cenario.owner),
    )
    assert resposta.is_success, resposta.text
    return cardapio.moqueca


async def test_sem_pdv_ligado_a_mesa_funciona_sem_pendencia(
    unidade: _Unidade, pdv: OrderState, moqueca: dict[str, Any]
) -> None:
    pedido = await unidade.lanca(moqueca)

    assert unidade.envia() == 0
    assert (await unidade.caixa(), await unidade.vai_sozinho()) == ([], False)
    await unidade.liga_o_pdv()
    assert (await unidade.caixa(), await unidade.vai_sozinho()) == ([], True)
    await unidade.muda(pedido, "preparing", "ready", "delivered")
    await unidade.pede("POST", f"/table-services/{pedido['service_id']}/close")
    assert pdv.posts == 0


async def test_o_pedido_entra_e_o_cancelado_diz_o_que_fazer_no_caixa(
    unidade: _Unidade, pdv: OrderState, moqueca: dict[str, Any]
) -> None:
    await unidade.liga_o_pdv()
    pedido = await unidade.lanca(moqueca)
    assert (pdv.posts, await unidade.caixa()) == (0, [])

    assert unidade.envia() == 0
    assert [(o["reference_key"], o["comment"]) for o in pdv.orders] == [
        (pedido["order_id"], "Mesa 12")
    ]
    assert await unidade.caixa() == []

    await unidade.muda(pedido, "cancelled")
    [falta] = await unidade.caixa()
    assert (falta["task"], falta["till_order_id"]) == ("remove_order", "pedido-1")
    await unidade.pede(
        "POST",
        f"/till-orders/{pedido['order_id']}/settle",
        {"task": "remove_order", "expected_version": falta["version"]},
    )
    assert await unidade.caixa() == []


async def test_sem_codigo_do_caixa_o_item_vira_pendencia_e_o_resto_segue(
    unidade: _Unidade, pdv: OrderState, moqueca: dict[str, Any], cardapio: Cardapio
) -> None:
    await unidade.liga_o_pdv()
    await unidade.lanca(moqueca, cardapio.agua)

    assert unidade.envia() == 0

    [enviado] = pdv.orders
    assert [i["product_id"] for i in enviado["order_items"]] == ["PDV-1"]
    [falta] = await unidade.caixa()
    assert (falta["task"], falta["problem"]) == ("type_items", "no_pos_code")
    assert [(i["name"], i["left_out"]) for i in falta["items"]] == [
        ("Moqueca", False),
        ("Água", True),
    ]


async def test_o_pdv_fora_do_ar_nao_impede_a_mesa_e_a_duvida_fica_com_a_equipe(
    unidade: _Unidade, pdv: OrderState, moqueca: dict[str, Any]
) -> None:
    await unidade.liga_o_pdv()
    fora = await unidade.lanca(moqueca)
    pdv.scripted["/events"] = [eye.ScriptedAnswer(401)]
    assert unidade.envia() == 0
    [espera] = await unidade.caixa()
    assert (espera["state"], espera["task"], espera["problem"]) == ("pending", None, "keys_refused")
    assert espera["next_attempt_at"] is not None

    await unidade.muda(fora, "preparing", "ready", "delivered")
    await unidade.pede("POST", f"/table-services/{fora['service_id']}/close")
    # Alguém vai digitá-lo: ele sai da fila antes, e não vai mais.
    envio = f"/till-orders/{fora['order_id']}"
    versao = espera["version"]
    await unidade.pede("POST", f"{envio}/hold", {"expected_version": versao})
    await unidade.pede(
        "POST", f"{envio}/settle", {"task": "type_order", "expected_version": versao + 1}
    )

    duvida = await unidade.lanca(moqueca, mesa="13")
    pdv.order_answers = [None]
    assert unidade.envia() == 0
    assert unidade.envia() == 0
    [conferir] = await unidade.caixa()
    assert (conferir["order_id"], conferir["task"]) == (duvida["order_id"], "check_order")
    assert pdv.posts == 1

    await unidade.pede(
        "POST",
        f"/till-orders/{duvida['order_id']}/resend",
        {"expected_version": conferir["version"]},
    )
    assert unidade.envia() == 0
    assert (pdv.posts, await unidade.caixa()) == (2, [])


async def test_a_lista_do_caixa_e_so_de_quem_alcanca_a_unidade(
    client: AsyncClient, cenario: Cenario
) -> None:
    caminho = f"{API}/units/{cenario.unidade_a}/till-orders"
    assert (await client.get(caminho)).status_code == HTTPStatus.UNAUTHORIZED
    outra = await client.get(f"{API}/units/de-outro/till-orders", headers=auth(cenario.manager))
    assert outra.status_code == HTTPStatus.FORBIDDEN
    envio = await client.get(f"{API}/units/de-outro/till-sending", headers=auth(cenario.manager))
    assert envio.status_code == HTTPStatus.FORBIDDEN
