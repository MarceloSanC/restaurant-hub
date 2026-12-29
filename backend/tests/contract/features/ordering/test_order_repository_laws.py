"""As leis L-OR1 a L-OR8 do `OrderRepository`, contra o fake e o Postgres.

A metade concorrente de L-OR1, L-OR3 e L-OR6 só o banco prova: `test_ordering_concurrency.py`.
"""

import dataclasses

import pytest

from restaurant_hub.features.ordering.application.errors import (
    OrderNotFoundError,
    OrderVersionConflictError,
    TableServiceNotFoundError,
)
from restaurant_hub.features.ordering.domain.exceptions.errors import TableServiceClosedError
from restaurant_hub.features.ordering.domain.value_objects.identifiers import (
    OrderId,
    TableServiceId,
    TenantId,
    UnitId,
)
from restaurant_hub.features.ordering.domain.value_objects.order_author import OrderAuthor
from restaurant_hub.features.ordering.domain.value_objects.order_status import OrderStatus
from restaurant_hub.features.ordering.domain.value_objects.till import TillState
from tests.contract.features.ordering.conftest import World
from tests.contract.features.ordering.support import (
    MOQUECA,
    NOW,
    O1,
    S1,
    T1,
    T2,
    U1,
    U2,
    WATER,
    advance,
    close_service,
    open_service,
    place,
    snapshot,
    table,
)

pytestmark = pytest.mark.contract


@pytest.fixture(autouse=True)
def _atendimentos(world: World) -> None:
    for n in ("1", "2"):
        world.tables.add(table(f"m{n}"))
        open_service(world, f"s{n}", f"m{n}")


def test_l_or1_atendimento_encerrado_ou_inexistente_nao_recebe_pedido(world: World) -> None:
    close_service(world)

    with pytest.raises(TableServiceClosedError):
        place(world)
    with pytest.raises(TableServiceNotFoundError):
        place(world, service_id="nada")

    assert world.orders.find_by_id(T1, U1, O1) is None
    assert world.orders.list_pending(T1, U1) == ()


@pytest.mark.parametrize("author", [OrderAuthor.attendant("ana"), OrderAuthor.table()])
def test_l_or2_o_pedido_volta_inteiro_com_os_itens_na_ordem(
    world: World, author: OrderAuthor
) -> None:
    itens = (WATER, MOQUECA, WATER)
    feito = place(world, author=author, items=itens)

    lido = world.orders.find_by_id(T1, U1, O1)

    assert snapshot(lido) == snapshot(feito)
    assert lido is not None
    assert (lido.table_id, lido.items, lido.status) == ("m1", itens, OrderStatus.RECEIVED)


def test_l_or3_grava_o_estado_quem_mudou_e_a_versao(world: World) -> None:
    feito = place(world, items=(MOQUECA,))
    outro = place(world, "o2")
    pronto = advance(world, feito, OrderStatus.PREPARING, OrderStatus.READY)

    assert snapshot(world.orders.find_by_id(T1, U1, O1)) == snapshot(pronto)
    assert snapshot(world.orders.find_by_id(T1, U1, outro.id)) == snapshot(outro)


def test_l_or3_so_o_estado_e_gravado(world: World) -> None:
    feito = place(world, items=(MOQUECA,))
    adulterado = dataclasses.replace(
        feito.move_to(OrderStatus.PREPARING, by="caio", at=NOW), items=(WATER,)
    )

    world.orders.update_status(adulterado)

    lido = world.orders.find_by_id(T1, U1, O1)
    assert lido is not None
    assert (lido.items, lido.status) == ((MOQUECA,), OrderStatus.PREPARING)


def test_l_or3_quem_partiu_de_versao_velha_e_recusado(world: World) -> None:
    feito = place(world)
    advance(world, feito, OrderStatus.PREPARING)

    with pytest.raises(OrderVersionConflictError) as recusa:
        advance(world, feito, OrderStatus.CANCELLED)

    assert (recusa.value.expected_version, recusa.value.current_version) == (1, 2)
    lido = world.orders.find_by_id(T1, U1, O1)
    assert lido is not None
    assert lido.status is OrderStatus.PREPARING


@pytest.mark.parametrize(("tenant", "unit"), [(T1, U2), (T2, U1)])
def test_l_or4_pedido_alheio_e_inexistente(world: World, tenant: TenantId, unit: UnitId) -> None:
    feito = place(world)
    alheio = dataclasses.replace(
        feito.move_to(OrderStatus.CANCELLED, by="x", at=NOW), tenant_id=tenant, unit_id=unit
    )

    assert world.orders.find_by_id(tenant, unit, O1) is None
    assert world.orders.list_by_service(tenant, unit, S1) == ()
    assert world.orders.list_pending(tenant, unit) == ()
    with pytest.raises(OrderNotFoundError):
        world.orders.update_status(alheio)
    with pytest.raises(TableServiceNotFoundError):
        place(world, "o9", tenant=tenant, unit=unit)
    assert snapshot(world.orders.find_by_id(T1, U1, O1)) == snapshot(feito)


def test_l_or5_do_mais_antigo_para_o_mais_novo_e_no_empate_pelo_id(world: World) -> None:
    place(world, "o1", minute=2)
    place(world, "b", minute=1)
    place(world, "B", minute=1)
    outro = place(world, "o4", "s2", minute=0)
    cancelado = advance(world, place(world, "o5", minute=3), OrderStatus.CANCELLED)

    assert [o.id for o in world.orders.list_pending(T1, U1)] == ["o4", "B", "b", "o1"]
    do_atendimento = world.orders.list_by_service(T1, U1, S1)
    assert [o.id for o in do_atendimento] == ["B", "b", "o1", "o5"]
    assert snapshot(do_atendimento[-1]) == snapshot(cancelado)
    advance(world, outro, OrderStatus.PREPARING, OrderStatus.READY)
    assert world.orders.list_pending(T1, U1)[0].id == "o4"
    entregue = world.orders.find_by_id(T1, U1, outro.id)
    assert entregue is not None
    advance(world, entregue, OrderStatus.DELIVERED)
    assert [o.id for o in world.orders.list_pending(T1, U1)] == ["B", "b", "o1"]


def test_l_or6_a_chave_repetida_devolve_o_pedido_gravado_e_nao_grava_outro(world: World) -> None:
    feito = place(world, "o1", request_key="k1", items=(MOQUECA, WATER))
    advance(world, feito, OrderStatus.PREPARING)
    gravado = world.orders.find_by_id(T1, U1, O1)

    repetido = place(world, "o2", request_key="k1", items=(WATER,), minute=5)

    assert snapshot(repetido) == snapshot(gravado)
    assert [o.id for o in world.orders.list_by_service(T1, U1, S1)] == ["o1"]
    assert snapshot(world.orders.find_by_request_key(T1, U1, S1, "k1")) == snapshot(gravado)


def test_l_or6_a_chave_e_do_atendimento_e_sem_chave_nada_se_repete(world: World) -> None:
    place(world, "o1", request_key="k1")
    place(world, "o2", request_key="k2")
    place(world, "o3", "s2", request_key="k1")
    place(world, "o4")
    place(world, "o5")

    assert {o.id for o in world.orders.list_pending(T1, U1)} == {"o1", "o2", "o3", "o4", "o5"}
    achado = world.orders.find_by_request_key(T1, U1, TableServiceId("s2"), "k1")
    assert achado is not None
    assert achado.id == "o3"
    assert world.orders.find_by_request_key(T1, U1, S1, "k9") is None
    for tenant, unit in ((T1, U2), (T2, U1)):
        assert world.orders.find_by_request_key(tenant, unit, S1, "k1") is None


def test_l_or7_o_envio_ao_caixa_nasce_com_o_pedido_e_so_quando_pedido(world: World) -> None:
    sent = place(world, request_key="k1", to_till=True)
    place(world, "o2")

    submission = world.submissions.find_by_order(T1, U1, sent.id)
    assert submission is not None
    assert (submission.state, submission.due_at, submission.version) == (
        TillState.PENDING,
        sent.placed_at,
        1,
    )
    assert world.submissions.find_by_order(T1, U1, OrderId("o2")) is None


def test_l_or7_o_repetido_nao_ganha_outro_envio(world: World) -> None:
    place(world, request_key="k1", to_till=True)
    stored = world.submissions.find_by_order(T1, U1, O1)
    assert stored is not None
    assert world.submissions.save(stored.withdraw())

    repeated = place(world, "o2", request_key="k1", to_till=True)

    assert repeated.id == O1
    after = world.submissions.find_by_order(T1, U1, O1)
    assert after is not None
    assert after.state is TillState.WITHDRAWN
    assert world.submissions.find_by_order(T1, U1, OrderId("o2")) is None


def test_l_or7_o_pedido_recusado_nao_deixa_envio(world: World) -> None:
    close_service(world)
    with pytest.raises(TableServiceClosedError):
        place(world, to_till=True)

    assert world.submissions.find_by_order(T1, U1, O1) is None


def test_l_or8_os_pedidos_pedidos_da_unidade_na_ordem(world: World) -> None:
    world.tables.add(table("m9", unit=U2))
    open_service(world, "s9", "m9", unit=U2)
    place(world, "o1", minute=2)
    place(world, "o2", minute=1, items=(MOQUECA, WATER))
    place(world, "o3")
    place(world, "o9", "s9", unit=U2)
    wanted = frozenset(OrderId(n) for n in ("o1", "o2", "o9", "nada"))

    found = world.orders.list_by_ids(T1, U1, wanted)

    assert [o.id for o in found] == ["o2", "o1"]
    assert found[0].items == (MOQUECA, WATER)
    assert world.orders.list_by_ids(T2, U1, wanted) == ()
    assert world.orders.list_by_ids(T1, U1, frozenset()) == ()
