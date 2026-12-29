"""As leis de `DeliveryRunRepository` (L-RU1 a L-RU6), contra o fake e contra o Postgres.

As que só existem com duas conexões estão em
`tests/integration/features/delivery/adapters/out/postgres/test_run_concurrency.py`.
"""

import dataclasses
from datetime import timedelta

import pytest

from restaurant_hub.features.delivery.application.errors import (
    DeliveryInOpenRunError,
    DeliveryNotFoundError,
    DeliveryVersionConflictError,
    RunNotFoundError,
    RunVersionConflictError,
)
from restaurant_hub.features.delivery.domain.entities.delivery import Delivery
from restaurant_hub.features.delivery.domain.entities.delivery_run import DeliveryRun
from restaurant_hub.features.delivery.domain.value_objects.delivery_status import (
    DeliveryStatus,
    NotDeliveredReason,
)
from restaurant_hub.features.delivery.domain.value_objects.identifiers import DeliveryId, RunId
from restaurant_hub.features.delivery.domain.value_objects.run_status import RunStatus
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

_TICK = timedelta(microseconds=1)
_ABSENT = NotDeliveredReason.CUSTOMER_ABSENT


@pytest.fixture(autouse=True)
def seeded(world: World) -> None:
    world.couriers.add(courier())
    for id_ in ("d1", "d2", "d3"):
        world.deliveries.add(delivery(id_))


def _run(world: World, id_: str = "r1") -> DeliveryRun:
    found = world.runs.find_by_id(T1, U1, RunId(id_))
    assert found is not None
    return found


def _delivery(world: World, id_: str) -> Delivery:
    found = world.deliveries.find_by_id(T1, U1, DeliveryId(id_))
    assert found is not None
    return found


def _same(left: object, right: object) -> bool:
    return dataclasses.asdict(left) == dataclasses.asdict(right)  # type: ignore[call-overload,no-any-return]


def _planned(world: World, *ids: str, id_: str = "r1") -> DeliveryRun:
    planned = run(*ids, id_=id_)
    world.runs.add(planned, [_delivery(world, i).include_in_run() for i in planned.delivery_ids])
    return planned


def _departed(world: World, *ids: str, id_: str = "r1") -> DeliveryRun:
    left = _planned(world, *ids, id_=id_).depart(courier(), LEFT)
    world.runs.update(left, [_delivery(world, i).dispatch(courier(), LEFT) for i in ids])
    return left


def _close(world: World, id_: str, reason: NotDeliveredReason | None = None) -> None:
    current = _delivery(world, id_)
    closed = current.complete(ENDED) if reason is None else current.fail(reason, ENDED)
    world.runs.close_delivery(closed, lambda r: r.record(closed, SettledBy.TEAM))


def test_cada_estado_volta_como_foi_gravado_com_as_entregas(world: World) -> None:
    """L-RU2 — a ordem das paradas não é a dos ids."""
    planned = _planned(world, "d3", "d1")
    assert _same(_run(world), planned)
    assert (_delivery(world, "d1").version, _delivery(world, "d2").version) == (2, 1)

    changed = planned.replan(courier(), [DeliveryId(i) for i in ("d2", "d3")])
    world.runs.update(changed, [_delivery(world, "d2").include_in_run()])
    assert _same(_run(world), changed)

    left = changed.depart(courier(), LEFT)
    world.runs.update(left, [_delivery(world, i).dispatch(courier(), LEFT) for i in ("d2", "d3")])
    assert _same(_run(world), left)
    assert _delivery(world, "d3").status is DeliveryStatus.EN_ROUTE

    _close(world, "d3", _ABSENT)
    halfway = _run(world)
    assert (halfway.status, [s.outcome for s in halfway.stops]) == (
        RunStatus.EN_ROUTE,
        [None, DeliveryStatus.NOT_DELIVERED],
    )
    assert halfway.stops[1].not_delivered_reason is _ABSENT

    _close(world, "d2")
    finished = _run(world)
    assert (finished.status, finished.finished_at) == (RunStatus.FINISHED, ENDED)
    assert _delivery(world, "d2").status is DeliveryStatus.DELIVERED


def test_a_vazia_e_a_cancelada_voltam(world: World) -> None:
    empty = _planned(world, "d1").replan(courier(), [])
    world.runs.update(empty, ())
    assert _same(_run(world), empty)

    cancelled = empty.cancel(ENDED)
    world.runs.update(cancelled, ())
    assert _same(_run(world), cancelled)


def test_a_saida_so_existe_na_unidade_dela(world: World) -> None:
    """L-RU1."""
    planned = _planned(world, "d1")

    for tenant, unit in ((T1, U2), (T2, U1)):
        elsewhere = dataclasses.replace(planned.cancel(ENDED), tenant_id=tenant, unit_id=unit)
        assert world.runs.find_by_id(tenant, unit, RunId("r1")) is None
        assert world.runs.list_created_between(tenant, unit, CREATED, CREATED + _TICK) == ()
        with pytest.raises(RunNotFoundError):
            world.runs.update(elsewhere, ())
    assert _same(_run(world), planned)


def test_a_segunda_mudanca_sobre_a_mesma_versao_nao_grava_nada(world: World) -> None:
    """L-RU2 — nem a entrega que vinha junto."""
    planned = _planned(world, "d1")
    world.runs.update(planned.cancel(ENDED), ())
    before = _delivery(world, "d2")

    with pytest.raises(RunVersionConflictError, match="esperada 1, atual 2"):
        world.runs.update(planned.replan(courier(), [DeliveryId("d2")]), [before.include_in_run()])

    assert _run(world).status is RunStatus.CANCELLED
    assert _same(_delivery(world, "d2"), before)


def test_uma_entrega_recusada_derruba_a_gravacao_inteira(world: World) -> None:
    """L-RU2."""
    stale = delivery("d2").include_in_run()
    world.deliveries.update(delivery("d2").fail(_ABSENT, ENDED))

    with pytest.raises(DeliveryVersionConflictError):
        world.runs.add(run("d1", "d2"), [delivery("d1").include_in_run(), stale])
    with pytest.raises(DeliveryNotFoundError):
        world.runs.add(
            run("d1"), [delivery("d1").include_in_run(), delivery("nada").include_in_run()]
        )

    assert world.runs.find_by_id(T1, U1, RunId("r1")) is None
    assert _same(_delivery(world, "d1"), delivery("d1"))


def test_a_entrega_nao_entra_em_duas_saidas_abertas(world: World) -> None:
    """L-RU3 — em montagem ou em rota, ao abrir e ao incluir, e nada é gravado."""
    _planned(world, "d1")
    other = _planned(world, "d2", id_="r2")
    before = _delivery(world, "d1")

    with pytest.raises(DeliveryInOpenRunError):
        world.runs.add(run("d1", id_="r3"), [before.include_in_run()])
    with pytest.raises(DeliveryInOpenRunError):
        world.runs.update(other.replan(courier(), [DeliveryId("d1")]), [before.include_in_run()])

    assert world.runs.find_by_id(T1, U1, RunId("r3")) is None
    assert _same(_run(world, "r2"), other)
    assert _same(_delivery(world, "d1"), before)


def test_a_parada_com_desfecho_segura_a_entrega_ate_a_saida_encerrar(world: World) -> None:
    """L-RU3 — e depois ela pode ir em outra; a primeira saída guarda o que houve nela."""
    _departed(world, "d1", "d2")
    _close(world, "d1", _ABSENT)
    with pytest.raises(DeliveryInOpenRunError):
        _planned(world, "d1", id_="r2")

    _close(world, "d2")
    _planned(world, "d1", id_="r2")

    assert _delivery(world, "d1").status is DeliveryStatus.PENDING
    assert _run(world).stops[0].not_delivered_reason is _ABSENT


@pytest.mark.parametrize("released", ["cancelled", "removed"])
def test_a_saida_cancelada_e_a_parada_retirada_soltam_a_entrega(
    world: World, released: str
) -> None:
    """L-RU3."""
    planned = _planned(world, "d1", "d2")
    changed = (
        planned.cancel(ENDED)
        if released == "cancelled"
        else planned.replan(courier(), [DeliveryId("d2")])
    )
    world.runs.update(changed, ())

    _planned(world, "d1", id_="r2")

    assert _run(world, "r2").delivery_ids == ("d1",)


def test_encerrar_sem_saida_aberta_grava_so_a_entrega(world: World) -> None:
    """L-RU4 — a saída cancelada que a levava não é tocada."""
    cancelled = _planned(world, "d1").cancel(ENDED)
    world.runs.update(cancelled, ())

    _close(world, "d1", NotDeliveredReason.CANCELLED)

    assert _delivery(world, "d1").status is DeliveryStatus.NOT_DELIVERED
    assert _same(_run(world), cancelled)


def test_encerrar_sobre_versao_velha_nao_toca_a_saida(world: World) -> None:
    """L-RU4."""
    left = _departed(world, "d1")
    stale = delivery("d1").fail(_ABSENT, ENDED)

    with pytest.raises(DeliveryVersionConflictError):
        world.runs.close_delivery(stale, lambda r: r.record(stale, SettledBy.TEAM))
    with pytest.raises(DeliveryNotFoundError):
        unknown = delivery("nada").fail(_ABSENT, ENDED)
        world.runs.close_delivery(unknown, lambda r: r)

    assert _same(_run(world), left)


def test_a_recusa_de_quem_decide_nao_deixa_a_entrega_encerrada(world: World) -> None:
    """L-RU4 — as duas gravações são uma."""
    _departed(world, "d1")
    before = _delivery(world, "d1")

    def refuse(_: DeliveryRun) -> DeliveryRun:
        raise ValueError("não")

    with pytest.raises(ValueError, match="não"):
        world.runs.close_delivery(before.complete(ENDED), refuse)

    assert _same(_delivery(world, "d1"), before)


def test_a_lista_e_o_intervalo_semiaberto_por_criacao_e_id(world: World) -> None:
    """L-RU5 — cada saída com as próprias paradas."""
    end = CREATED + timedelta(hours=1)
    for id_, created_at in (
        ("before", CREATED - _TICK),
        ("b", CREATED),
        ("B", CREATED),
        ("last", end - _TICK),
        ("end", end),
    ):
        world.deliveries.add(delivery(f"{id_}-1"))
        world.deliveries.add(delivery(f"{id_}-2"))
        world.runs.add(run(f"{id_}-2", f"{id_}-1", id_=id_, created_at=created_at), ())

    listed = world.runs.list_created_between(T1, U1, CREATED, end)

    assert [(r.id, r.delivery_ids) for r in listed] == [
        ("B", ("B-2", "B-1")),
        ("b", ("b-2", "b-1")),
        ("last", ("last-2", "last-1")),
    ]


def test_a_que_ficou_aberta_antes_do_instante_as_mais_recentes_e_o_total(world: World) -> None:
    """L-RU6 — o corte é em saídas, com as paradas inteiras; a vazia em montagem também volta."""
    for id_, ticks in (
        ("route", 4),
        ("empty", 3),
        ("b", 2),
        ("B", 2),
        ("cancelled", 1),
        ("now", 0),
    ):
        for number in (1, 2):
            world.deliveries.add(delivery(f"{id_}-{number}"))
        planned = run(f"{id_}-2", f"{id_}-1", id_=id_, created_at=CREATED - ticks * _TICK)
        world.runs.add(planned, ())
    world.runs.update(_run(world, "route").depart(courier(), LEFT), ())
    world.runs.update(_run(world, "empty").replan(courier(), []), ())
    world.runs.update(_run(world, "cancelled").cancel(ENDED), ())

    def listed(limit: int) -> tuple[list[tuple[str, int]], int]:
        found, total = world.runs.list_open_created_before(T1, U1, CREATED, limit)
        return [(r.id, len(r.stops)) for r in found], total

    assert listed(9) == ([("route", 2), ("empty", 0), ("B", 2), ("b", 2)], 4)
    assert listed(2) == ([("B", 2), ("b", 2)], 4)
    for tenant, unit in ((T1, U2), (T2, U1)):
        assert world.runs.list_open_created_before(tenant, unit, CREATED, 9) == ((), 0)
