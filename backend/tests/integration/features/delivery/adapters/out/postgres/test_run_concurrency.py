"""As leis L-RU2 a L-RU4 com duas conexões, que o fake não prova (ADR 12.3.0001)."""

from collections.abc import Callable
from concurrent.futures import Future, ThreadPoolExecutor
from dataclasses import dataclass
from threading import Barrier
from time import monotonic, sleep

import pytest
from sqlalchemy import Engine, text

from restaurant_hub.features.delivery.adapters.out.postgres.courier_repository import (
    PostgresCourierRepository,
)
from restaurant_hub.features.delivery.adapters.out.postgres.delivery_repository import (
    PostgresDeliveryRepository,
)
from restaurant_hub.features.delivery.adapters.out.postgres.delivery_run_repository import (
    PostgresDeliveryRunRepository,
)
from restaurant_hub.features.delivery.adapters.out.postgres.tables import (
    delivery_run_stops,
    delivery_runs,
)
from restaurant_hub.features.delivery.application.errors import (
    DeliveryInOpenRunError,
    DeliveryVersionConflictError,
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
from tests.unit.features.delivery.domain.support import (
    ENDED,
    LEFT,
    T1,
    U1,
    courier,
    delivery,
    run,
)

pytestmark = pytest.mark.integration

_TIMEOUT = 10.0


@dataclass(frozen=True)
class _Store:
    engine: Engine
    deliveries: PostgresDeliveryRepository
    runs: PostgresDeliveryRunRepository

    def delivery(self, id_: str) -> Delivery:
        found = self.deliveries.find_by_id(T1, U1, DeliveryId(id_))
        assert found is not None
        return found

    def run(self, id_: str = "r1") -> DeliveryRun:
        found = self.runs.find_by_id(T1, U1, RunId(id_))
        assert found is not None
        return found

    def plan(self, *ids: str) -> DeliveryRun:
        planned = run(*ids)
        self.runs.add(planned, [self.delivery(i).include_in_run() for i in ids])
        return planned

    def depart(self, *ids: str) -> None:
        left = self.plan(*ids).depart(courier(), LEFT)
        self.runs.update(left, [self.delivery(i).dispatch(courier(), LEFT) for i in ids])

    def close(self, closed: Delivery) -> str:
        try:
            self.runs.close_delivery(closed, lambda r: r.record(closed, SettledBy.TEAM))
        except DeliveryVersionConflictError:
            return "conflict"
        return "written"


@pytest.fixture
def store(banco_limpo: Engine) -> _Store:
    PostgresCourierRepository(banco_limpo).add(courier())
    deliveries = PostgresDeliveryRepository(banco_limpo)
    for id_ in ("d1", "d2"):
        deliveries.add(delivery(id_))
    return _Store(banco_limpo, deliveries, PostgresDeliveryRunRepository(banco_limpo))


def _together(*calls: Callable[[], str]) -> list[str]:
    barrier = Barrier(len(calls), timeout=_TIMEOUT)

    def call(target: Callable[[], str]) -> str:
        barrier.wait()
        return target()

    with ThreadPoolExecutor(len(calls)) as pool:
        return list(pool.map(call, calls))


def _add(store: _Store, planned: DeliveryRun, included: list[Delivery]) -> str:
    try:
        store.runs.add(planned, included)
    except (DeliveryVersionConflictError, DeliveryInOpenRunError):
        return "refused"
    return "written"


def test_de_duas_saidas_simultaneas_com_a_mesma_entrega_uma_grava(store: _Store) -> None:
    """O primeiro critério da issue #386."""
    included = [store.delivery("d1").include_in_run()]

    outcomes = _together(
        lambda: _add(store, run("d1", id_="r1"), included),
        lambda: _add(store, run("d1", id_="r2"), included),
    )

    assert sorted(outcomes) == ["refused", "written"]
    with store.engine.connect() as connection:
        rows = connection.execute(delivery_runs.select()).all()
    assert [row.id for row in rows] == [f"r{outcomes.index('written') + 1}"]


def test_o_indice_recusa_mesmo_quem_nao_grava_a_entrega(store: _Store) -> None:
    """L-RU3 — o banco segura a regra sem a versão da entrega."""
    outcomes = _together(
        lambda: _add(store, run("d1", id_="r1"), []),
        lambda: _add(store, run("d1", id_="r2"), []),
    )

    assert sorted(outcomes) == ["refused", "written"]


def test_dois_desfechos_simultaneos_na_mesma_saida_valem_os_dois(store: _Store) -> None:
    """L-RU4 — sem a trava, o segundo gravaria sobre a saída que leu antes do primeiro."""
    store.depart("d1", "d2")
    first = store.delivery("d1").complete(ENDED)
    second = store.delivery("d2").fail(NotDeliveredReason.OTHER, ENDED)

    outcomes = _together(lambda: store.close(first), lambda: store.close(second))

    assert outcomes == ["written", "written"]
    ended = store.run()
    assert ended.status is RunStatus.FINISHED
    assert [stop.outcome for stop in ended.stops] == [
        DeliveryStatus.DELIVERED,
        DeliveryStatus.NOT_DELIVERED,
    ]


def test_quem_espera_a_trava_rele_a_saida(store: _Store) -> None:
    """L-RU4 — a entrega já tinha saído da saída quando a trava foi solta."""
    planned = store.plan("d1", "d2")
    without = planned.replan(courier(), [DeliveryId("d2")])
    cancelled = store.delivery("d1").fail(NotDeliveredReason.CANCELLED, ENDED)

    with ThreadPoolExecutor(1) as pool:
        with store.engine.begin() as first:
            first.execute(delivery_runs.update().values(version=without.version))
            first.execute(delivery_run_stops.delete().where(delivery_run_stops.c.position == 1))
            waiting: Future[str] = pool.submit(store.close, cancelled)
            _wait_for_locks(store.engine, 1)
        assert waiting.result(_TIMEOUT) == "written"

    assert store.delivery("d1").status is DeliveryStatus.NOT_DELIVERED
    after = store.run()
    assert (after.delivery_ids, after.version) == (("d2",), without.version)


def test_sair_e_cancelar_uma_entrega_ao_mesmo_tempo_nao_discordam(store: _Store) -> None:
    """Uma das duas vence inteira; a entrega e a parada contam a mesma história."""
    planned = store.plan("d1", "d2")
    left = planned.depart(courier(), LEFT)
    dispatched = [store.delivery(i).dispatch(courier(), LEFT) for i in ("d2", "d1")]
    cancelled = store.delivery("d1").fail(NotDeliveredReason.CANCELLED, ENDED)

    def depart() -> str:
        try:
            store.runs.update(left, dispatched)
        except DeliveryVersionConflictError:
            return "conflict"
        return "written"

    outcomes = _together(depart, lambda: store.close(cancelled))

    assert sorted(outcomes) == ["conflict", "written"]
    after, d1 = store.run(), store.delivery("d1")
    if outcomes[0] == "written":
        assert (after.status, d1.status) == (RunStatus.EN_ROUTE, DeliveryStatus.EN_ROUTE)
        assert after.delivery_ids == ("d1", "d2")
    else:
        assert (after.status, d1.status) == (RunStatus.PLANNED, DeliveryStatus.NOT_DELIVERED)
        assert after.delivery_ids == ("d2",)
        assert store.delivery("d2").status is DeliveryStatus.PENDING


def test_duas_saidas_que_trocam_entregas_recusam_em_vez_de_se_travar(store: _Store) -> None:
    """Cada uma pede a que a outra ainda tem; sem travar também a retirada, seria deadlock."""
    for id_, held in (("r1", "d1"), ("r2", "d2")):
        store.runs.add(run(held, id_=id_), [store.delivery(held).include_in_run()])

    def swap(id_: str, wanted: str) -> str:
        changed = store.run(id_).replan(courier(), [DeliveryId(wanted)])
        try:
            store.runs.update(changed, [store.delivery(wanted).include_in_run()])
        except DeliveryInOpenRunError:
            return "refused"
        return "written"

    with ThreadPoolExecutor(2) as pool:
        with store.engine.begin() as first:
            first.execute(delivery_runs.select().with_for_update())
            asked = [pool.submit(swap, "r1", "d2"), pool.submit(swap, "r2", "d1")]
            _wait_for_locks(store.engine, 2)
        outcomes = [future.result(_TIMEOUT) for future in asked]

    assert outcomes == ["refused", "refused"]
    assert [store.run(i).delivery_ids for i in ("r1", "r2")] == [("d1",), ("d2",)]


def _wait_for_locks(engine: Engine, expected: int) -> None:
    limit = monotonic() + _TIMEOUT
    while monotonic() < limit:
        with engine.connect() as connection:
            blocked = connection.execute(
                text(
                    "SELECT count(*) FROM pg_stat_activity WHERE datname = current_database() "
                    "AND wait_event_type = 'Lock'"
                )
            ).scalar_one()
        if blocked >= expected:
            return
        sleep(0.02)
    raise AssertionError(f"menos de {expected} gravações chegaram a esperar uma trava")
