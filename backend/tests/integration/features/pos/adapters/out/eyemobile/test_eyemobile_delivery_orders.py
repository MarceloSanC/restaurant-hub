"""O que é só do Eyemobile na leitura dos pedidos de entrega, em loopback (Stage 12.5)."""

import logging
from collections.abc import Callable, Iterator
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Any
from zoneinfo import ZoneInfo

import pytest

from restaurant_hub.features.pos.adapters.out.eyemobile.eyemobile_client import EyemobileClient
from restaurant_hub.features.pos.adapters.out.eyemobile.eyemobile_delivery_orders import (
    EyemobileDeliveryOrders,
)
from restaurant_hub.features.pos.application.errors import SalesFeedUnexpectedAnswerError
from restaurant_hub.features.pos.application.ports.out.delivery_order_feed import (
    DeliveryOrderState,
    FeedDeliveryOrder,
)
from restaurant_hub.features.pos.domain.value_objects.pos_credentials import PosCredentials
from tests.fakes.features.pos import eyemobile_server as eye

pytestmark = pytest.mark.integration

ZONE = ZoneInfo("America/Sao_Paulo")
START = datetime(2026, 12, 28, 3, 0, tzinfo=UTC)
END = START + timedelta(days=1)
NOON = START + timedelta(hours=12)

type Read = Callable[[], tuple[FeedDeliveryOrder, ...]]


@pytest.fixture
def state() -> Iterator[eye.EyemobileState]:
    with eye.eyemobile_server(eye.EyemobileState(shops=[eye.shop("loja-1", "Matriz")])) as up:
        yield up


@pytest.fixture
def read(state: eye.EyemobileState) -> Read:
    feed = EyemobileDeliveryOrders(EyemobileClient(base_url=state.base_url, sleep=lambda _: None))
    keys = PosCredentials(eye.ACCESS_KEY, eye.SECRET_KEY)
    return lambda: feed.read_delivery_orders(keys, "loja-1", START, END, ZONE)


def _put(
    state: eye.EyemobileState,
    order_id: str,
    at: datetime = NOON,
    items: list[dict[str, Any]] | None = None,
    /,
    **changes: object,
) -> None:
    """Põe um pedido no fim da lista, com um item de 10 reais registrado em `at`."""
    state.orders.append(eye.order(order_id, **changes))
    state.order_items[order_id] = [eye.order_item(at.isoformat(), 10)] if items is None else items


def _item_reads(state: eye.EyemobileState) -> list[str]:
    return [path.split("/")[2] for path in state.paths() if path.endswith("/items")]


def test_so_a_entrega_do_proprio_pdv_e_os_itens_dos_outros_nem_sao_lidos(
    state: eye.EyemobileState, read: Read
) -> None:
    _put(state, "ifood", provider=1)
    _put(state, "retirada", delivery_type=1)
    _put(state, "mesa", delivery_type=0)
    _put(state, "outra-loja", shop_id="loja-2")
    _put(state, "propria")

    assert [order.order_id for order in read()] == ["propria"]
    assert _item_reads(state) == ["propria"]


def test_o_pedido_repetido_entre_paginas_vem_uma_vez(state: eye.EyemobileState, read: Read) -> None:
    for number in range(100):
        _put(state, f"p{number:03}")
    state.orders.append(state.orders[-1])
    _put(state, "p100")

    assert [order.order_id for order in read()] == [f"p{number:03}" for number in range(101)]
    assert state.paths().count("/orders") == len(("p000 a p099", "p099 e p100"))


def test_p2_a_leitura_para_nos_oito_mais_antigos_em_ordem(
    state: eye.EyemobileState, read: Read
) -> None:
    _put(state, "hoje")
    for hours in range(1, 12):
        _put(state, f"antigo-{hours}", START - timedelta(hours=hours))

    assert [order.order_id for order in read()] == ["hoje"]
    assert _item_reads(state) == ["hoje", *(f"antigo-{hours}" for hours in range(1, 9))]


def test_p2_a_hora_igual_nao_prova_a_ordem(state: eye.EyemobileState, read: Read) -> None:
    for number in range(12):
        _put(state, f"antigo-{number}", START - timedelta(hours=1))
    _put(state, "hoje")

    assert [order.order_id for order in read()] == ["hoje"]


def test_p2_a_lista_do_mais_antigo_para_o_mais_novo_nao_vira_dia_vazio(
    state: eye.EyemobileState, read: Read
) -> None:
    for hours in range(59, 0, -1):
        _put(state, f"antigo-{hours}", START - timedelta(hours=hours))
    _put(state, "hoje")
    assert [order.order_id for order in read()] == ["hoje"]

    state.orders.insert(0, eye.order("antigo-60"))
    state.order_items["antigo-60"] = [eye.order_item((START - timedelta(hours=60)).isoformat(), 10)]
    with pytest.raises(SalesFeedUnexpectedAnswerError, match="sem ordem de data"):
        read()


def test_p2_os_pedidos_de_mesa_tambem_dizem_ate_onde_a_lista_foi(
    state: eye.EyemobileState, read: Read
) -> None:
    _put(state, "hoje")
    for minutes in range(1, 400):
        _put(state, f"mesa-{minutes}", START - timedelta(minutes=minutes), delivery_type=0)

    assert [order.order_id for order in read()] == ["hoje"]
    # Um em cada vinte tem a hora lida, até o oitavo: a terceira página nem é pedida.
    assert _item_reads(state) == ["hoje", *(f"mesa-{n}" for n in range(20, 161, 20))]
    assert state.paths().count("/orders") == len(("0 a 99", "100 a 199"))


def test_p2_a_lista_agrupada_por_loja_nao_para_na_loja_dos_outros(
    state: eye.EyemobileState, read: Read
) -> None:
    for number in range(1, 400):
        _put(state, f"outra-{number}", START - timedelta(hours=number), shop_id="loja-2")
    _put(state, "hoje")

    assert [order.order_id for order in read()] == ["hoje"]


def test_p2_oito_em_ordem_depois_de_um_fora_do_lugar_nao_provam_nada(
    state: eye.EyemobileState, read: Read
) -> None:
    _put(state, "antigo", START - timedelta(days=9))
    for hours in range(1, 12):
        _put(state, f"antigo-{hours}", START - timedelta(hours=hours))
    _put(state, "hoje")

    assert [order.order_id for order in read()] == ["hoje"]


def test_p2_a_troca_de_poucos_minutos_nao_desmente_a_ordem(
    state: eye.EyemobileState, read: Read
) -> None:
    _put(state, "hoje")
    for minutes in (30, 10, 90, 60, 120, 150, 180, 170):
        _put(state, f"antigo-{minutes}", START - timedelta(minutes=minutes))
    _put(state, "nem-chega-aqui", NOON)

    assert [order.order_id for order in read()] == ["hoje"]


@pytest.mark.parametrize(
    ("changes", "expected"),
    [
        ({}, "Rua das Flores, 10 - apto 3, Centro, Belo Horizonte - MG, 30110-000"),
        (
            {"number": None, "address2": " ", "state": None, "zipcode": ""},
            "Rua das Flores, Centro, Belo Horizonte",
        ),
        (
            {"address": "  Rua\n das\x00 Flores ", "district": 7},
            "Rua das Flores, 10 - apto 3, Belo Horizonte - MG, 30110-000",
        ),
        ({"address": None}, None),
        ({"address": "   "}, None),
    ],
)
def test_o_endereco_numa_linha(
    state: eye.EyemobileState,
    read: Read,
    changes: dict[str, str | int | None],
    expected: str | None,
) -> None:
    _put(state, "p1", **changes)
    (order,) = read()

    assert order.address == expected


def test_quem_recebe_vem_antes_de_quem_pediu(state: eye.EyemobileState, read: Read) -> None:
    _put(state, "p1", receiver_name="Bia", phone=None, delivery_comment=" ")
    _put(state, "p2", receiver_name="", name=None)
    first, second = read()

    assert (first.customer_name, first.customer_phone, first.note) == ("Bia", None, None)
    assert second.customer_name is None


def test_p3_a_hora_e_a_do_primeiro_item_e_o_valor_deixa_o_cancelado_de_fora(
    state: eye.EyemobileState, read: Read
) -> None:
    _put(
        state,
        "p1",
        NOON,
        [
            eye.order_item((NOON + timedelta(minutes=9)).isoformat(), "10.005"),
            eye.order_item(NOON.isoformat(), 99, status=8),
            eye.order_item(None, "5.50", status=3),
        ],
    )
    (order,) = read()

    assert (order.ordered_at, order.amount) == (NOON, Decimal("15.51"))
    assert order.state is DeliveryOrderState.OPEN


@pytest.mark.parametrize(
    ("statuses", "expected"),
    [
        ((0, 1, 2, 3, 9), DeliveryOrderState.OPEN),
        ((5, 6, 7, 8), DeliveryOrderState.CANCELLED),
        ((8, 4), DeliveryOrderState.AWAITING_PAYMENT),
        ((8, 9), DeliveryOrderState.OPEN),
    ],
)
def test_p3_a_situacao_do_pedido_e_a_dos_itens(
    state: eye.EyemobileState,
    read: Read,
    statuses: tuple[int, ...],
    expected: DeliveryOrderState,
) -> None:
    items = [eye.order_item(NOON.isoformat(), 1, status=status) for status in statuses]
    _put(state, "p1", NOON, items)

    assert [order.state for order in read()] == [expected]


def test_p4_a_hora_sem_fuso_e_a_da_loja(state: eye.EyemobileState, read: Read) -> None:
    items = [eye.order_item("2026-12-28T00:00:00", 10)]
    _put(state, "p1", NOON, items, schedule_starts_at="2026-12-28T19:30:00")
    (order,) = read()

    assert order.ordered_at == START
    assert order.scheduled_for == datetime(2026, 12, 28, 22, 30, tzinfo=UTC)


def test_o_pedido_sem_item_nenhum_nao_e_entrega(state: eye.EyemobileState, read: Read) -> None:
    _put(state, "vazio", NOON, [])

    assert read() == ()


@pytest.mark.parametrize(
    ("changes", "items"),
    [
        ({"delivery_type": None}, None),
        ({"provider": None}, None),
        ({"provider": True}, None),
        ({"id": None}, None),
        ({}, [eye.order_item(None, 10)]),
        ({}, [eye.order_item("ontem", 10)]),
        ({}, [eye.order_item(NOON.isoformat(), 10, status=None)]),
        ({}, [eye.order_item(NOON.isoformat(), "dez")]),
    ],
)
def test_o_pedido_torto_derruba_a_leitura_sem_mostrar_o_cliente(
    state: eye.EyemobileState,
    read: Read,
    caplog: pytest.LogCaptureFixture,
    changes: dict[str, Any],
    items: list[dict[str, Any]] | None,
) -> None:
    caplog.set_level(logging.DEBUG)
    _put(state, "bom")
    _put(state, "torto", NOON, items, **changes)

    with pytest.raises(SalesFeedUnexpectedAnswerError) as raised:
        read()

    _assert_nothing_personal(f"{raised.value!r} {raised.value} {caplog.text}")


def test_documento_e_cadastro_nao_saem_e_o_log_so_conta(
    state: eye.EyemobileState, read: Read, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG)
    _put(state, "p1")
    (order,) = read()

    given = f"{order.customer_name} {order.customer_phone} {order.address} {order.note}"
    assert not [mark for mark in eye.CUSTOMER_MARKS if mark in given]
    assert "sem cebola" not in given
    assert "1 pedidos lidos, 1 de entrega própria" in caplog.text
    _assert_nothing_personal(caplog.text)


def _assert_nothing_personal(text: str) -> None:
    marks = (*eye.CUSTOMER_MARKS, "Ana Souza", "98888", "Rua das Flores", "Portão azul")
    assert not [mark for mark in marks if mark in text]
