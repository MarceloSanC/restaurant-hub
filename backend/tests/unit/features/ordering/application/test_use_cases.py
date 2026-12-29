"""Os use cases de ordering sobre os fakes: o que cada um grava, devolve e recusa."""

import dataclasses
from datetime import timedelta
from decimal import Decimal

import pytest

from restaurant_hub.features.ordering.application.dtos.commands import (
    ChangeOrderStatusCommand,
    CloseTableServiceCommand,
    CreateTableCommand,
    OpenTableServiceCommand,
    OrderLine,
    PlaceOrderCommand,
    RotateTableCodeCommand,
    UpdateTableCommand,
)
from restaurant_hub.features.ordering.application.dtos.queries import (
    GetTableServiceQuery,
    ListKitchenQueueQuery,
    ListTablesQuery,
)
from restaurant_hub.features.ordering.application.dtos.results import (
    OrderResult,
    TableServiceDetailResult,
)
from restaurant_hub.features.ordering.application.errors import (
    DiningTableNotFoundError,
    DuplicateTableNameError,
    OrderNotFoundError,
    OrderRequestReusedError,
    OrderVersionConflictError,
    ProductNotOnMenuError,
    ProductSoldOutError,
    TableAlreadyOpenError,
    TableServiceNotFoundError,
)
from restaurant_hub.features.ordering.domain.entities.order import Order
from restaurant_hub.features.ordering.domain.exceptions.errors import (
    InactiveTableError,
    InvalidOrderError,
    InvalidStatusTransitionError,
    PendingOrdersError,
    TableOccupiedError,
    TableServiceClosedError,
)
from restaurant_hub.features.ordering.domain.value_objects.identifiers import (
    DiningTableId,
    OrderId,
    TableServiceId,
    TenantId,
    UnitId,
)
from restaurant_hub.features.ordering.domain.value_objects.order_status import OrderStatus
from tests.fakes.features.ordering.in_memory_order_repository import InMemoryOrderRepository
from tests.unit.features.ordering.application.support import (
    BUSY,
    FREE,
    NOW,
    O1,
    OFF,
    S1,
    T1,
    U1,
    World,
    line,
)

pytestmark = pytest.mark.unit


@pytest.fixture
def world() -> World:
    return World()


def _move(world: World, status: OrderStatus, version: int) -> OrderResult:
    command = ChangeOrderStatusCommand(world.actor, T1, U1, O1, status, version)
    result: OrderResult = world.run("change_order_status", command)
    return result


def _detail(world: World) -> TableServiceDetailResult:
    result: TableServiceDetailResult = world.run(
        "get_table_service", GetTableServiceQuery(world.actor, T1, U1, S1)
    )
    return result


# --- mesas -----------------------------------------------------------------------------------


def test_cadastrar_mesa_da_um_codigo_que_nao_e_o_id(world: World) -> None:
    created = world.run("create_table", CreateTableCommand(world.actor, T1, U1, "Varanda 1"))

    assert (created.name, created.active) == ("Varanda 1", True)
    assert created.code not in created.table_id
    assert created.table_id not in created.code
    stored = world.store.tables[created.table_id]
    assert (stored.tenant_id, stored.unit_id, stored.code.value) == (T1, U1, created.code)
    with pytest.raises(DuplicateTableNameError):
        world.run("create_table", CreateTableCommand(world.actor, T1, U1, "3"))


def test_editar_mesa_muda_so_o_informado(world: World) -> None:
    renamed = world.run("update_table", UpdateTableCommand(world.actor, T1, U1, FREE, name="10"))
    assert (renamed.name, renamed.active) == ("10", True)
    turned_off = world.run(
        "update_table", UpdateTableCommand(world.actor, T1, U1, FREE, active=False)
    )
    assert (turned_off.name, turned_off.active) == ("10", False)

    with pytest.raises(TableOccupiedError):
        world.run("update_table", UpdateTableCommand(world.actor, T1, U1, BUSY, active=False))
    with pytest.raises(DiningTableNotFoundError):
        world.run("update_table", UpdateTableCommand(world.actor, T1, U1, DiningTableId("x")))


def test_trocar_o_codigo_invalida_o_anterior_tambem_com_a_mesa_aberta(world: World) -> None:
    before = world.store.tables[BUSY].code

    first = world.run("rotate_table_code", RotateTableCodeCommand(world.actor, T1, U1, BUSY))
    second = world.run("rotate_table_code", RotateTableCodeCommand(world.actor, T1, U1, BUSY))

    assert len({before.value, first.code, second.code}) == 3  # noqa: PLR2004
    assert world.store.tables[BUSY].code.value == second.code


def test_a_lista_traz_todas_as_mesas_e_quem_esta_ocupada(world: World) -> None:
    listed = world.run("list_tables", ListTablesQuery(world.actor, T1, U1))

    assert [(o.table.name, o.table.active) for o in listed] == [
        ("1", True),
        ("2", True),
        ("3", False),
    ]
    assert [o.open_service and o.open_service.service_id for o in listed] == [None, S1, None]


# --- atendimento -----------------------------------------------------------------------------


def test_abrir_atendimento(world: World) -> None:
    opened = world.run("open_table_service", OpenTableServiceCommand(world.actor, T1, U1, FREE))

    assert (opened.table_id, opened.opened_by, opened.opened_at) == (FREE, "ana", NOW)
    assert (opened.closed_by, opened.closed_at) == (None, None)
    for table_id, refusal in (
        (FREE, TableAlreadyOpenError),
        (BUSY, TableAlreadyOpenError),
        (OFF, InactiveTableError),
        (DiningTableId("x"), DiningTableNotFoundError),
    ):
        with pytest.raises(refusal):
            world.run("open_table_service", OpenTableServiceCommand(world.actor, T1, U1, table_id))


def test_encerrar_so_depois_de_entregar_e_a_mesa_volta_a_abrir(world: World) -> None:
    close = CloseTableServiceCommand(world.actor, T1, U1, S1)
    for version, status in enumerate(
        (OrderStatus.PREPARING, OrderStatus.READY, OrderStatus.DELIVERED), start=1
    ):
        with pytest.raises(PendingOrdersError):
            world.run("close_table_service", close)
        _move(world, status, version)
    world.clock.advance(timedelta(hours=1))

    closed = world.run("close_table_service", close)

    assert (closed.closed_by, closed.closed_at) == ("ana", NOW + timedelta(hours=1))
    assert (closed.opened_by, closed.opened_at) == ("bia", NOW)
    with pytest.raises(TableServiceClosedError):
        world.run("close_table_service", close)
    with pytest.raises(TableServiceClosedError):
        world.run("place_order", PlaceOrderCommand(world.actor, T1, U1, S1, (line(),)))
    again = world.run("open_table_service", OpenTableServiceCommand(world.actor, T1, U1, BUSY))
    assert again.service_id != S1


def test_a_conta_soma_os_pedidos_sem_os_cancelados(world: World) -> None:
    world.menu.sell(T1, U1, "p1", "Bala", "0.10")
    lines = (line(quantity=3), line("p2"))
    world.run("place_order", PlaceOrderCommand(world.actor, T1, U1, S1, lines))
    assert _detail(world).total == Decimal("17.80")

    _move(world, OrderStatus.CANCELLED, 1)

    detail = _detail(world)
    assert (detail.table_name, detail.service.service_id) == ("2", S1)
    assert str(detail.total) == "7.80"
    assert {o.status: str(o.total) for o in detail.orders} == {
        "cancelled": "10.00",
        "received": "7.80",
    }


def test_atendimento_que_nao_e_da_unidade_nao_existe(world: World) -> None:
    unknown = TableServiceId("x")
    for name, command in (
        ("get_table_service", GetTableServiceQuery(world.actor, T1, U1, unknown)),
        ("close_table_service", CloseTableServiceCommand(world.actor, T1, U1, unknown)),
        ("place_order", PlaceOrderCommand(world.actor, T1, U1, unknown, (line(),))),
    ):
        with pytest.raises(TableServiceNotFoundError):
            world.run(name, command)


def test_atendimento_sem_a_mesa_e_dado_corrompido(world: World) -> None:
    del world.store.tables[BUSY]
    with pytest.raises(DiningTableNotFoundError):
        _detail(world)


# --- pedido ----------------------------------------------------------------------------------


def test_o_pedido_copia_o_que_o_cardapio_diz_e_nao_muda_com_ele(world: World) -> None:
    world.menu.sell(T1, U1, "p1", "Moqueca baiana", "95")
    lines = (line(quantity=2), line("p2"))
    placed = world.run("place_order", PlaceOrderCommand(world.actor, T1, U1, S1, lines))

    assert [(i.product_id, i.name, str(i.unit_price), str(i.total)) for i in placed.items] == [
        ("p1", "Moqueca baiana", "95.00", "190.00"),
        ("p2", "Suco", "7.50", "7.50"),
    ]
    assert (placed.author_kind, placed.author_id) == ("attendant", "ana")
    assert (placed.status, placed.version, placed.placed_at) == ("received", 1, NOW)
    assert (placed.service_id, placed.table_id, str(placed.total)) == (S1, BUSY, "197.50")

    world.menu.sell(T1, U1, "p1", "Outro prato", "1")
    kept = next(o for o in _detail(world).orders if o.order_id == placed.order_id)
    assert kept == placed


def test_fora_do_cardapio_ou_esgotado_recusa_o_pedido_inteiro(world: World) -> None:
    world.menu.sell(T1, UnitId("u2"), "p3", "Só na outra unidade", "1")
    world.menu.sell(TenantId("t2"), U1, "p4", "Só no outro restaurante", "1")
    for product in ("p3", "p4", "x", "p\x00"):
        command = PlaceOrderCommand(world.actor, T1, U1, S1, (line(), line(product)))
        with pytest.raises(ProductNotOnMenuError):
            world.run("place_order", command)

    world.menu.sell_out(T1, U1, "p2")
    with pytest.raises(ProductSoldOutError, match="Suco"):
        world.run("place_order", PlaceOrderCommand(world.actor, T1, U1, S1, (line(), line("p2"))))
    assert set(world.store.orders) == {O1}


def test_pedido_sem_item_e_recusado(world: World) -> None:
    with pytest.raises(InvalidOrderError):
        world.run("place_order", PlaceOrderCommand(world.actor, T1, U1, S1, ()))
    assert set(world.store.orders) == {O1}


def test_repetir_o_envio_devolve_o_mesmo_pedido_ate_com_o_cardapio_mudado(world: World) -> None:
    command = PlaceOrderCommand(world.actor, T1, U1, S1, (line(note="sem sal"), line("p2")), "k1")
    placed = world.run("place_order", command)
    world.menu.sell(T1, U1, "p1", "Moqueca", "99.90")
    world.menu.sell_out(T1, U1, "p2")

    assert world.run("place_order", command) == placed
    assert len(world.store.orders) == 2  # noqa: PLR2004 — o da mesa e este

    # Encerrada a conta, quem repete ainda recebe o que lançou, no estado de agora.
    _move(world, OrderStatus.CANCELLED, 1)
    cancel = ChangeOrderStatusCommand(
        world.actor, T1, U1, OrderId(placed.order_id), OrderStatus.CANCELLED, 1
    )
    world.run("change_order_status", cancel)
    world.run("close_table_service", CloseTableServiceCommand(world.actor, T1, U1, S1))
    again = world.run("place_order", command)
    assert (again.order_id, again.status) == (placed.order_id, "cancelled")


def test_sem_chave_cada_envio_e_um_pedido(world: World) -> None:
    loose = PlaceOrderCommand(world.actor, T1, U1, S1, (line(),))
    assert world.run("place_order", loose).order_id != world.run("place_order", loose).order_id


@pytest.mark.parametrize(
    "lines", [(line(quantity=2),), (line(note="sem sal"),), (line("p2"),), (line(), line("p2"))]
)
def test_a_mesma_chave_com_outro_pedido_e_recusada(
    world: World, lines: tuple[OrderLine, ...]
) -> None:
    command = PlaceOrderCommand(world.actor, T1, U1, S1, (line(),), "k1")
    world.run("place_order", command)

    with pytest.raises(OrderRequestReusedError):
        world.run("place_order", dataclasses.replace(command, lines=lines))
    assert len(world.store.orders) == 2  # noqa: PLR2004


@pytest.mark.parametrize("same", [True, False])
def test_o_envio_que_entra_entre_a_busca_e_a_gravacao(world: World, same: bool) -> None:
    """A busca não acha nada, e a chave já está gravada quando o repositório trava a mesa."""

    class Late(InMemoryOrderRepository):
        def find_by_request_key(self, *_address: object) -> None:
            return None

    command = PlaceOrderCommand(world.actor, T1, U1, S1, (line(),), "k1")
    first = world.run("place_order", command)
    late = Late(world.store)
    late.place = world.orders.place  # type: ignore[method-assign]
    world.orders = late

    if same:
        assert world.run("place_order", command) == first
    else:
        with pytest.raises(OrderRequestReusedError):
            world.run("place_order", dataclasses.replace(command, lines=(line("p2"),)))
    assert len(world.store.orders) == 2  # noqa: PLR2004


def test_a_fila_traz_os_pendentes_do_mais_antigo_com_a_mesa(world: World) -> None:
    world.clock.advance(timedelta(minutes=1))
    newer = world.run("place_order", PlaceOrderCommand(world.actor, T1, U1, S1, (line(),)))
    queue = ListKitchenQueueQuery(world.actor, T1, U1)

    queued = world.run("list_kitchen_queue", queue)
    assert [(q.table_name, q.order.order_id) for q in queued] == [("2", O1), ("2", newer.order_id)]
    assert (queued[0].order.author_kind, queued[0].order.author_id) == ("table", None)

    _move(world, OrderStatus.CANCELLED, 1)
    assert [q.order.order_id for q in world.run("list_kitchen_queue", queue)] == [newer.order_id]


def test_a_fila_e_a_conta_dizem_o_nome_do_atendente_numa_leitura_so(world: World) -> None:
    """O pedido da mesa (`O1`) não tem conta, e a sem nome fica nula."""
    for conta in ("ana", "ze"):
        world.actor = world.guard.issue(conta, T1)
        world.clock.advance(timedelta(minutes=1))
        pedido = world.run("place_order", PlaceOrderCommand(world.actor, T1, U1, S1, (line(),)))
        assert pedido.author_name is None
    world.authors.set_name(T1, "ana", "Ana")
    esperado = [(None, None), ("ana", "Ana"), ("ze", None)]

    fila = world.run("list_kitchen_queue", ListKitchenQueueQuery(world.actor, T1, U1))
    conta_da_mesa = world.run("get_table_service", GetTableServiceQuery(world.actor, T1, U1, S1))

    assert [(q.order.author_id, q.order.author_name) for q in fila] == esperado
    assert [(o.author_id, o.author_name) for o in conta_da_mesa.orders] == esperado
    assert world.authors.asked == [frozenset({"ana", "ze"})] * 2


def test_mudar_o_estado_grava_quem_quando_e_a_versao(world: World) -> None:
    world.clock.advance(timedelta(minutes=5))

    moved = _move(world, OrderStatus.PREPARING, 1)

    assert (moved.status, moved.version) == ("preparing", 2)
    assert (moved.status_changed_by, moved.status_changed_at) == (
        "ana",
        NOW + timedelta(minutes=5),
    )
    assert world.store.orders[O1].version == 2  # noqa: PLR2004


def test_quem_viu_a_versao_velha_e_recusado(world: World) -> None:
    _move(world, OrderStatus.PREPARING, 1)

    with pytest.raises(OrderVersionConflictError) as excinfo:
        _move(world, OrderStatus.CANCELLED, 1)

    assert (excinfo.value.expected_version, excinfo.value.current_version) == (1, 2)
    assert world.store.orders[O1].status is OrderStatus.PREPARING


def test_a_mudanca_que_entra_entre_a_leitura_e_a_gravacao_e_recusada(world: World) -> None:
    seen = world.store.orders[O1]

    class _Late(InMemoryOrderRepository):
        """Outra pessoa muda o pedido logo antes desta gravação."""

        def update_status(self, order: Order) -> None:
            world.store.orders[O1] = seen.move_to(OrderStatus.PREPARING, by="bia", at=NOW)
            super().update_status(order)

    world.orders = _Late(world.store)

    with pytest.raises(OrderVersionConflictError):
        _move(world, OrderStatus.CANCELLED, 1)
    assert world.store.orders[O1].status is OrderStatus.PREPARING


def test_passagem_invalida_e_pedido_inexistente(world: World) -> None:
    with pytest.raises(InvalidStatusTransitionError):
        _move(world, OrderStatus.DELIVERED, 1)
    assert world.store.orders[O1].version == 1
    with pytest.raises(OrderNotFoundError):
        world.run(
            "change_order_status",
            ChangeOrderStatusCommand(world.actor, T1, U1, OrderId("x"), OrderStatus.CANCELLED, 1),
        )
