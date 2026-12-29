"""As leis L-FD1 a L-FD6, contra o fake e o adapter do Eyemobile em loopback (sem banco)."""

from collections.abc import Iterator
from dataclasses import dataclass
from zoneinfo import ZoneInfo

import pytest

from restaurant_hub.features.pos.adapters.out.eyemobile.eyemobile_client import EyemobileClient
from restaurant_hub.features.pos.adapters.out.eyemobile.eyemobile_sales_feed import (
    EyemobileSalesFeed,
)
from restaurant_hub.features.pos.application.errors import (
    SalesFeedCredentialsRefusedError,
    SalesFeedError,
    SalesFeedShopNotFoundError,
    SalesFeedUnavailableError,
)
from restaurant_hub.features.pos.application.ports.out.sales_feed import (
    FeedDay,
    FeedProduct,
    FeedShop,
    SalesFeed,
)
from restaurant_hub.features.pos.domain.value_objects.pos_credentials import PosCredentials
from tests.contract.features.pos.support import D1, D2, D3, sold
from tests.fakes.features.pos import eyemobile_server as eye
from tests.fakes.features.pos.in_memory_sales_feed import FeedSale, InMemorySalesFeed

pytestmark = pytest.mark.contract

KEYS = PosCredentials(eye.ACCESS_KEY, eye.SECRET_KEY)
ZONE = ZoneInfo("America/Sao_Paulo")


@dataclass(frozen=True)
class FeedWorld:
    """O mesmo PDV nas duas implementações, e uma versão que está fora do ar."""

    feed: SalesFeed
    unavailable: SalesFeed


def _fake() -> FeedWorld:
    shops = [FeedShop("loja-1", "Matriz", True), FeedShop("loja-2", "Praia", False)]
    sales = [
        FeedSale("loja-1", D1, (sold("10", "1", "20", "Pão"), sold("7", "2", "9.90", "Café"))),
        FeedSale("loja-1", D1, (sold("10", "0.5", "10", "Pão"),)),
        FeedSale("loja-1", D1, (sold("10", "9", "99", "Pão"),), cancelled=True),
        FeedSale("loja-2", D1, (sold("10", "4", "40", "Pão"),)),
        FeedSale("loja-1", D3, (sold("7", "1", "4.95", "Café"),)),
    ]
    products = [FeedProduct("10", "Pão", True), FeedProduct("7", "Café", False)]
    return FeedWorld(
        InMemorySalesFeed(KEYS, shops, products, sales),
        InMemorySalesFeed(KEYS, failure=SalesFeedUnavailableError("fora do ar")),
    )


def _state() -> eye.EyemobileState:
    bread, coffee = eye.item("10", "Pão", 1, 20), eye.item("7", "Café", "2", 9.9)
    return eye.EyemobileState(
        shops=[eye.shop("loja-1", "Matriz"), eye.shop("loja-2", "Praia", status=0)],
        products=[eye.product("10", "Pão"), eye.product("7", "Café", status=0)],
        sales=[
            eye.sale("v1", "2026-12-01T20:00:00-03:00", bread, coffee),
            # 1h da manhã do dia 2, no turno que abriu no dia 1.
            eye.sale(
                "v2",
                "2026-12-02T01:00:00-03:00",
                eye.item("10", "Pão", 0.5, 10),
                shift="2026-12-01T00:00:00.000Z",
            ),
            eye.sale(
                "v3", "2026-12-01T21:00:00-03:00", eye.item("10", "Pão", 9, 99), cancelled=True
            ),
            eye.sale(
                "v4", "2026-12-01T21:00:00-03:00", eye.item("10", "Pão", 4, 40), shop_id="loja-2"
            ),
            eye.sale("v5", "2026-12-03T12:00:00-03:00", eye.item("7", "Café", 1, 4.95)),
        ],
    )


@pytest.fixture(params=("fake", "eyemobile"))
def world(request: pytest.FixtureRequest) -> Iterator[FeedWorld]:
    if request.param == "fake":
        yield _fake()
        return
    down = eye.EyemobileState(
        scripted={
            path: [eye.ScriptedAnswer(503)] * 9
            for path in ("/points", "/products", "/points/loja-1")
        }
    )
    with eye.eyemobile_server(_state()) as up, eye.eyemobile_server(down):
        yield FeedWorld(
            *(
                EyemobileSalesFeed(EyemobileClient(base_url=state.base_url, sleep=lambda _: None))
                for state in (up, down)
            )
        )


def test_l_fd1_l_fd2_l_fd3_o_intervalo_inteiro_por_dia_do_turno(world: FeedWorld) -> None:
    sales = world.feed.read_sales(KEYS, "loja-1", D1, D3, ZONE)

    assert sales.days == (
        FeedDay(D1, (sold("10", "1.5", "30", "Pão"), sold("7", "2", "9.90", "Café"))),
        FeedDay(D2, ()),
        FeedDay(D3, (sold("7", "1", "4.95", "Café"),)),
    )
    assert (sales.refund_count, sales.unmatched_sale_count) == (0, 0)


def test_l_fd1_um_dia_so_nao_traz_os_vizinhos(world: FeedWorld) -> None:
    assert world.feed.read_sales(KEYS, "loja-1", D2, D2, ZONE).days == (FeedDay(D2, ()),)


def test_l_fd6_loja_de_fora_da_conta_nao_e_dia_sem_venda(world: FeedWorld) -> None:
    with pytest.raises(SalesFeedShopNotFoundError):
        world.feed.read_sales(KEYS, "loja-9", D1, D1, ZONE)


def test_o_cadastro_de_lojas_e_de_produtos(world: FeedWorld) -> None:
    assert world.feed.list_shops(KEYS) == (
        FeedShop("loja-1", "Matriz", True),
        FeedShop("loja-2", "Praia", False),
    )
    assert world.feed.list_products(KEYS) == (
        FeedProduct("10", "Pão", True),
        FeedProduct("7", "Café", False),
    )


@pytest.mark.parametrize("wrong", [True, False], ids=["chave errada", "fora do ar"])
def test_l_fd4_l_fd5_a_falha_levanta_sem_mostrar_a_chave(world: FeedWorld, wrong: bool) -> None:
    keys = PosCredentials("outra-chave-secreta", "mais-uma-secreta") if wrong else KEYS
    feed = world.feed if wrong else world.unavailable
    expected = SalesFeedCredentialsRefusedError if wrong else SalesFeedUnavailableError

    for call in (
        lambda: feed.list_shops(keys),
        lambda: feed.list_products(keys),
        lambda: feed.read_sales(keys, "loja-1", D1, D1, ZONE),
    ):
        with pytest.raises(SalesFeedError) as excinfo:
            call()
        assert type(excinfo.value) is expected
        assert "secret" not in str(excinfo.value)
