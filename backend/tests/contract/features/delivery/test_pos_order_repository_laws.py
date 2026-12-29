"""As leis L-PO1 a L-PO4, contra o fake e o Postgres (Stage 12.5)."""

from collections.abc import Callable
from datetime import timedelta

import pytest

from restaurant_hub.features.delivery.application.ports.out.pos_order_repository import (
    ArrivedOrder,
    ImportOutcome,
)
from restaurant_hub.features.delivery.domain.entities.delivery import Delivery
from restaurant_hub.features.delivery.domain.value_objects.delivery_status import (
    DeliveryStatus,
    NotDeliveredReason,
)
from restaurant_hub.features.delivery.domain.value_objects.identifiers import (
    DeliveryId,
    RunId,
    TenantId,
    UnitId,
)
from restaurant_hub.features.delivery.domain.value_objects.settled_by import SettledBy
from tests.contract.features.delivery.conftest import World
from tests.unit.features.delivery.domain.support import (
    CREATED,
    ENDED,
    LEFT,
    T1,
    T2,
    U1,
    U2,
    courier,
    delivery,
    run,
)

pytestmark = pytest.mark.contract


def _cancel(found: Delivery) -> Delivery | None:
    if found.status is not DeliveryStatus.PENDING:
        return None
    return found.fail(NotDeliveredReason.CANCELLED, ENDED)


def _arrive(world: World, *pairs: tuple[str, str]) -> ImportOutcome:
    arrived = [ArrivedOrder(order_id, delivery(id_)) for order_id, id_ in pairs]
    return world.pos_orders.apply_import(T1, U1, arrived, (), _cancel)


def _cancelled(
    world: World,
    *order_ids: str,
    tenant: TenantId = T1,
    unit: UnitId = U1,
    cancel: Callable[[Delivery], Delivery | None] = _cancel,
) -> ImportOutcome:
    return world.pos_orders.apply_import(tenant, unit, (), order_ids, cancel)


def _stored(world: World, id_: str) -> Delivery:
    found = world.deliveries.find_by_id(T1, U1, DeliveryId(id_))
    assert found is not None
    return found


def _ids(deliveries: tuple[Delivery, ...]) -> list[str]:
    return [item.id for item in deliveries]


def test_l_po1_o_pedido_que_ja_veio_nao_volta_nem_muda(world: World) -> None:
    assert _ids(_arrive(world, ("p1", "d1"), ("p2", "d2")).imported) == ["d1", "d2"]

    again = _arrive(world, ("p2", "d3"), ("p3", "d4"), ("p1", "d5"))

    assert _ids(again.imported) == ["d4"]
    assert world.pos_orders.list_known(T1, U1, ["p1", "p3", "p9"]) == {"p1", "p3"}
    assert world.pos_orders.list_known(T1, U1, []) == frozenset()
    for missing in ("d3", "d5"):
        assert world.deliveries.find_by_id(T1, U1, DeliveryId(missing)) is None
    assert _stored(world, "d1").version == 1


def test_l_po1_o_pedido_de_dado_apagado_nao_volta(world: World) -> None:
    _arrive(world, ("p1", "d1"))
    world.deliveries.erase_customer_data(CREATED + timedelta(seconds=1))

    assert _arrive(world, ("p1", "d2")).imported == ()
    assert _stored(world, "d1").customer is None


def test_l_po3_cancela_a_pendente_e_a_tira_da_saida_em_montagem(world: World) -> None:
    world.couriers.add(courier())
    _arrive(world, ("p1", "d1"), ("p2", "d2"))
    world.runs.add(run("d1", "d2"), [_stored(world, i).include_in_run() for i in ("d1", "d2")])

    outcome = _cancelled(world, "p1", "p-nunca-visto")

    assert (_ids(outcome.cancelled), outcome.untouched) == (["d1"], ())
    gone = _stored(world, "d1")
    assert (gone.status, gone.not_delivered_reason, gone.version) == (
        DeliveryStatus.NOT_DELIVERED,
        NotDeliveredReason.CANCELLED,
        3,
    )
    planned = world.runs.find_by_id(T1, U1, RunId("r1"))
    assert planned is not None
    assert planned.delivery_ids == ("d2",)


def test_l_po3_a_que_ja_saiu_volta_como_esta(world: World) -> None:
    world.couriers.add(courier())
    _arrive(world, ("p1", "d1"))
    planned = run("d1")
    included = _stored(world, "d1").include_in_run()
    world.runs.add(planned, [included])
    world.runs.update(planned.depart(courier(), LEFT), [included.dispatch(courier(), LEFT)])

    outcome = _cancelled(world, "p1")

    assert outcome.cancelled == ()
    assert [(d.id, d.status) for d in outcome.untouched] == [("d1", DeliveryStatus.EN_ROUTE)]
    assert outcome.untouched[0].version == _stored(world, "d1").version


def test_l_po3_o_cancelamento_nao_se_repete_sobre_quem_a_pos_de_novo(world: World) -> None:
    world.couriers.add(courier())
    _arrive(world, ("p1", "d1"))
    _cancelled(world, "p1")
    world.runs.add(run("d1"), [_stored(world, "d1").include_in_run()])

    outcome = _cancelled(world, "p1")

    assert (outcome.cancelled, _ids(outcome.untouched)) == ((), ["d1"])
    assert _stored(world, "d1").status is DeliveryStatus.PENDING


def test_l_po3_a_que_ja_tinha_saido_nao_e_encerrada_na_nova_tentativa(world: World) -> None:
    """O cancelamento foi visto com ela na rua; quem a pôs de novo para sair já sabia."""
    world.couriers.add(courier())
    _arrive(world, ("p1", "d1"))
    planned = run("d1")
    included = _stored(world, "d1").include_in_run()
    world.runs.add(planned, [included])
    world.runs.update(planned.depart(courier(), LEFT), [included.dispatch(courier(), LEFT)])
    _cancelled(world, "p1")
    failed = _stored(world, "d1").fail(NotDeliveredReason.CUSTOMER_ABSENT, ENDED)
    world.runs.close_delivery(failed, lambda open_run: open_run.record(failed, SettledBy.TEAM))
    world.runs.add(run("d1", id_="r2"), [_stored(world, "d1").include_in_run()])

    outcome = _cancelled(world, "p1")

    assert (outcome.cancelled, _ids(outcome.untouched)) == ((), ["d1"])
    assert _stored(world, "d1").status is DeliveryStatus.PENDING


def test_l_po4_outra_unidade_e_outro_restaurante_nao_veem_o_pedido(world: World) -> None:
    _arrive(world, ("p1", "d1"))

    for tenant, unit in ((T1, U2), (T2, U1)):
        assert world.pos_orders.list_known(tenant, unit, ["p1"]) == frozenset()
        outcome = _cancelled(world, "p1", tenant=tenant, unit=unit)
        assert outcome == ImportOutcome((), (), ())
        theirs = ArrivedOrder("p1", delivery(f"{tenant}-{unit}", tenant=tenant, unit=unit))
        assert world.pos_orders.apply_import(tenant, unit, [theirs], (), _cancel).imported
    assert _stored(world, "d1").status is DeliveryStatus.PENDING


def test_l_po2_se_o_cancelamento_falha_as_novas_tambem_nao_entram(world: World) -> None:
    _arrive(world, ("p1", "d1"))

    def broken(_: Delivery) -> Delivery | None:
        raise RuntimeError("defeito")

    with pytest.raises(RuntimeError, match="defeito"):
        world.pos_orders.apply_import(T1, U1, [ArrivedOrder("p2", delivery("d2"))], ["p1"], broken)

    assert world.pos_orders.list_known(T1, U1, ["p2"]) == frozenset()
    assert world.deliveries.find_by_id(T1, U1, DeliveryId("d2")) is None
