"""As leis L-TS1 a L-TS6 do `TableServiceRepository`, contra o fake e o Postgres.

A metade concorrente de L-TS1 a L-TS3 só o banco prova: `test_ordering_concurrency.py`.
"""

import pytest

from restaurant_hub.features.ordering.application.errors import (
    DiningTableNotFoundError,
    TableAlreadyOpenError,
    TableServiceNotFoundError,
)
from restaurant_hub.features.ordering.domain.entities.dining_table import DiningTable
from restaurant_hub.features.ordering.domain.entities.table_service import TableService
from restaurant_hub.features.ordering.domain.exceptions.errors import (
    PendingOrdersError,
    TableServiceClosedError,
)
from restaurant_hub.features.ordering.domain.value_objects.identifiers import TenantId, UnitId
from restaurant_hub.features.ordering.domain.value_objects.order_status import OrderStatus
from tests.contract.features.ordering.conftest import World
from tests.contract.features.ordering.support import (
    M1,
    NOW,
    S1,
    T1,
    T2,
    U1,
    U2,
    advance,
    close_service,
    open_service,
    place,
    table,
)

pytestmark = pytest.mark.contract


@pytest.fixture(autouse=True)
def _mesas(world: World) -> None:
    world.tables.add(table("m1"))
    world.tables.add(table("m2"))
    world.tables.add(table("m3", unit=U2))


def _campos(service: TableService | None) -> tuple[object, ...]:
    assert service is not None
    return (
        *(service.id, service.tenant_id, service.unit_id, service.table_id),
        *(service.opened_by, service.opened_at, service.closed_by, service.closed_at),
    )


def test_l_ts1_a_mesa_tem_um_atendimento_aberto_por_vez(world: World) -> None:
    open_service(world, "s1")
    with pytest.raises(TableAlreadyOpenError):
        open_service(world, "s2")
    open_service(world, "s3", "m2")
    close_service(world, "s1")
    open_service(world, "s4")

    assert {s.id for s in world.services.list_open(T1, U1)} == {"s3", "s4"}
    assert world.services.find_by_id(T1, U1, open_service(world, "s5", "m3", unit=U2).id) is None


def test_l_ts2_l_ts3_o_atendimento_volta_inteiro(world: World) -> None:
    aberto = open_service(world)
    assert _campos(aberto) == ("s1", "t1", "u1", "m1", "ana", NOW, None, None)
    assert _campos(world.services.find_by_id(T1, U1, S1)) == _campos(aberto)

    fechado = close_service(world)
    assert _campos(fechado) == ("s1", "t1", "u1", "m1", "ana", NOW, "bia", NOW)
    assert _campos(world.services.find_by_id(T1, U1, S1)) == _campos(fechado)
    assert world.services.list_open(T1, U1) == ()


def test_l_ts3_conta_so_os_pendentes_deste_atendimento(world: World) -> None:
    open_service(world)
    open_service(world, "s2", "m2")
    place(world, "x1", "s2")
    pedidos = [place(world, f"o{n}") for n in range(1, 6)]
    advance(world, pedidos[0], OrderStatus.CANCELLED)
    advance(world, pedidos[1], OrderStatus.PREPARING)
    advance(world, pedidos[2], OrderStatus.PREPARING, OrderStatus.READY)
    entregue = (OrderStatus.PREPARING, OrderStatus.READY, OrderStatus.DELIVERED)
    advance(world, pedidos[3], *entregue)

    with pytest.raises(PendingOrdersError) as recusa:
        close_service(world)

    assert recusa.value.pending == 3  # noqa: PLR2004 — recebido, em preparo e pronto
    assert _campos(world.services.find_by_id(T1, U1, S1))[-2:] == (None, None)


@pytest.mark.parametrize(("tenant", "unit"), [(T1, U2), (T2, U1)])
def test_l_ts4_atendimento_alheio_e_inexistente(
    world: World, tenant: TenantId, unit: UnitId
) -> None:
    open_service(world)

    assert world.services.find_by_id(tenant, unit, S1) is None
    assert world.services.list_open(tenant, unit) == ()
    with pytest.raises(TableServiceNotFoundError):
        world.services.close(
            tenant, unit, S1, lambda s, pending: s.close(by="x", at=NOW, pending_orders=pending)
        )
    with pytest.raises(DiningTableNotFoundError):
        open_service(world, "s9", M1, tenant=tenant, unit=unit)
    assert [s.id for s in world.services.list_open(T1, U1)] == ["s1"]


def test_l_ts5_a_recusa_da_decisao_nao_grava(world: World) -> None:
    class Recusa(Exception):
        pass

    def recusa(mesa: DiningTable) -> TableService:
        raise Recusa

    with pytest.raises(Recusa):
        world.services.open(T1, U1, M1, recusa)
    assert world.services.list_open(T1, U1) == ()

    open_service(world)
    fechado = close_service(world)
    with pytest.raises(TableServiceClosedError):
        close_service(world)
    assert _campos(world.services.find_by_id(T1, U1, S1)) == _campos(fechado)


def test_l_ts6_o_aberto_na_mesa_e_so_ele(world: World) -> None:
    assert world.services.find_open_by_table(T1, U1, M1) is None
    aberto = open_service(world)
    open_service(world, "s2", "m2")

    assert _campos(world.services.find_open_by_table(T1, U1, M1)) == _campos(aberto)
    for tenant, unit in ((T1, U2), (T2, U1)):
        assert world.services.find_open_by_table(tenant, unit, M1) is None

    close_service(world)
    assert world.services.find_open_by_table(T1, U1, M1) is None
    assert _campos(open_service(world, "s4")) == _campos(
        world.services.find_open_by_table(T1, U1, M1)
    )
