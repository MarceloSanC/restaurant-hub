"""As leis L-DF1 a L-DF5, contra o fake e o adapter do Eyemobile em loopback (sem banco)."""

from collections.abc import Iterator
from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal
from zoneinfo import ZoneInfo

import pytest

from restaurant_hub.features.pos.adapters.out.eyemobile.eyemobile_client import EyemobileClient
from restaurant_hub.features.pos.adapters.out.eyemobile.eyemobile_delivery_orders import (
    EyemobileDeliveryOrders,
)
from restaurant_hub.features.pos.application.errors import (
    SalesFeedCredentialsRefusedError,
    SalesFeedShopNotFoundError,
    SalesFeedUnavailableError,
)
from restaurant_hub.features.pos.application.ports.out.delivery_order_feed import (
    DeliveryOrderFeed,
    DeliveryOrderState,
    FeedDeliveryOrder,
)
from restaurant_hub.features.pos.domain.value_objects.pos_credentials import PosCredentials
from tests.fakes.features.pos import eyemobile_server as eye
from tests.fakes.features.pos.in_memory_delivery_order_feed import InMemoryDeliveryOrderFeed

pytestmark = pytest.mark.contract

KEYS = PosCredentials(eye.ACCESS_KEY, eye.SECRET_KEY)
ZONE = ZoneInfo("America/Sao_Paulo")
START = datetime(2026, 12, 28, 3, 0, tzinfo=UTC)
END = datetime(2026, 12, 29, 3, 0, tzinfo=UTC)
ADDRESS = "Rua das Flores, 10 - apto 3, Centro, Belo Horizonte - MG, 30110-000"
PERSONAL = ("Ana Souza", "98888", "Rua das Flores", "Portão azul")


def _expected(
    order_id: str, at: datetime, state: DeliveryOrderState = DeliveryOrderState.OPEN
) -> FeedDeliveryOrder:
    amount = Decimal("0.00") if state is DeliveryOrderState.CANCELLED else Decimal("45.90")
    return FeedDeliveryOrder(
        order_id, at, None, state, amount, "Ana Souza", "31 98888-7777", ADDRESS, "Portão azul"
    )


NOON = datetime(2026, 12, 28, 15, 0, tzinfo=UTC)
FIRST = _expected("p1", START)
SECOND = _expected("p2", NOON, DeliveryOrderState.CANCELLED)
NEXT_DAY = _expected("p3", END)


@dataclass(frozen=True)
class FeedWorld:
    """O mesmo PDV nas duas implementações, e uma versão que está fora do ar."""

    feed: DeliveryOrderFeed
    unavailable: DeliveryOrderFeed


def _state() -> eye.EyemobileState:
    placed = {
        "p3": (END, 0),
        "outra-loja": (NOON, 0),
        "p2": (NOON, 6),
        "p1": (START, 0),
    }
    return eye.EyemobileState(
        shops=[eye.shop("loja-1", "Matriz"), eye.shop("loja-2", "Praia")],
        orders=[eye.order(i, shop_id="loja-2" if i == "outra-loja" else "loja-1") for i in placed],
        order_items={
            i: [eye.order_item(at.isoformat(), "45.90", status=status)]
            for i, (at, status) in placed.items()
        },
    )


@pytest.fixture(params=("fake", "eyemobile"))
def world(request: pytest.FixtureRequest) -> Iterator[FeedWorld]:
    if request.param == "fake":
        orders = [
            ("loja-1", NEXT_DAY),
            ("loja-2", _expected("outra-loja", NOON)),
            ("loja-1", SECOND),
            ("loja-1", FIRST),
        ]
        yield FeedWorld(
            InMemoryDeliveryOrderFeed(KEYS, {"loja-1", "loja-2"}, orders),
            InMemoryDeliveryOrderFeed(KEYS, failure=SalesFeedUnavailableError("fora do ar")),
        )
        return
    down = eye.EyemobileState(scripted={"/points/loja-1": [eye.ScriptedAnswer(503)] * 9})
    with eye.eyemobile_server(_state()) as up, eye.eyemobile_server(down):
        yield FeedWorld(
            *(
                EyemobileDeliveryOrders(
                    EyemobileClient(base_url=state.base_url, sleep=lambda _: None)
                )
                for state in (up, down)
            )
        )


def test_l_df1_l_df2_os_da_loja_no_intervalo_em_ordem(world: FeedWorld) -> None:
    read = world.feed.read_delivery_orders

    assert read(KEYS, "loja-1", START, END, ZONE) == (FIRST, SECOND)
    assert read(KEYS, "loja-1", NOON, END, ZONE) == (SECOND,)
    assert read(KEYS, "loja-1", START, NOON, ZONE) == (FIRST,)


def test_l_df4_o_dado_do_cliente_fica_fora_do_repr(world: FeedWorld) -> None:
    shown = repr(world.feed.read_delivery_orders(KEYS, "loja-1", START, END, ZONE))

    assert "p1" in shown
    assert not [mark for mark in PERSONAL if mark in shown]


def test_l_df5_loja_de_fora_da_conta_nao_e_dia_sem_pedido(world: FeedWorld) -> None:
    with pytest.raises(SalesFeedShopNotFoundError):
        world.feed.read_delivery_orders(KEYS, "loja-9", START, END, ZONE)


@pytest.mark.parametrize("wrong", [True, False], ids=["chave errada", "fora do ar"])
def test_l_df3_a_falha_levanta_sem_mostrar_a_chave(world: FeedWorld, wrong: bool) -> None:
    keys = PosCredentials("outra-chave-secreta", "mais-uma-secreta") if wrong else KEYS
    feed = world.feed if wrong else world.unavailable
    expected = SalesFeedCredentialsRefusedError if wrong else SalesFeedUnavailableError

    with pytest.raises(expected) as raised:
        feed.read_delivery_orders(keys, "loja-1", START, END, ZONE)

    assert "secret" not in f"{raised.value!r} {raised.value}"
