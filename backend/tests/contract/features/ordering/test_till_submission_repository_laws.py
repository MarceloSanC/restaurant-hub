"""As leis L-TS1 a L-TS5 do `TillSubmissionRepository`, contra o fake e o Postgres."""

import dataclasses
import itertools
from datetime import timedelta

import pytest

from restaurant_hub.features.ordering.application.ports.out.till_submission_repository import (
    DueUnit,
)
from restaurant_hub.features.ordering.domain.entities.till_submission import (
    OVERDUE_AFTER,
    TillSettlement,
    TillSubmission,
)
from restaurant_hub.features.ordering.domain.value_objects.identifiers import (
    OrderId,
    TenantId,
    UnitId,
)
from restaurant_hub.features.ordering.domain.value_objects.order_status import OrderStatus
from restaurant_hub.features.ordering.domain.value_objects.till import (
    TillProblem,
    TillState,
    TillTask,
)
from tests.contract.features.ordering.conftest import World
from tests.contract.features.ordering.support import (
    NOW,
    O1,
    T1,
    T2,
    U1,
    U2,
    advance,
    open_service,
    place,
    table,
)

pytestmark = pytest.mark.contract

_MINUTE = timedelta(minutes=1)
_INSTANT = timedelta(microseconds=1)


@pytest.fixture(autouse=True)
def _mesas(world: World) -> None:
    """`s1` em (t1, u1), `s2` em (t1, u2) e `s3` em (t2, u1)."""
    for id_, tenant, unit in (("1", T1, U1), ("2", T1, U2), ("3", T2, U1)):
        world.tables.add(table(f"m{id_}", tenant=tenant, unit=unit))
        open_service(world, f"s{id_}", f"m{id_}", tenant=tenant, unit=unit)


def _stored(world: World, id_: str = "o1", tenant: TenantId = T1) -> TillSubmission:
    found = world.submissions.find_by_order(tenant, U1, OrderId(id_))
    assert found is not None
    return found


def _fields(submission: TillSubmission) -> dict[str, object]:
    """Todos os campos: `TillSubmission` se compara só pelo pedido."""
    return dataclasses.asdict(submission)


def test_l_ts1_o_envio_volta_como_foi_gravado(world: World) -> None:
    order = place(world, to_till=True)
    assert _fields(_stored(world)) == _fields(TillSubmission.of(order))

    started = _stored(world).start(items=3, left_out=(1, 3), at=NOW + _MINUTE)
    assert world.submissions.save(started)
    assert _fields(_stored(world)) == _fields(started)

    sent = started.accepted("pdv-1")
    assert world.submissions.save(sent)
    settled = sent.settle(TillTask.TYPE_ITEMS, cancelled=False, by="bia", at=NOW + 2 * _MINUTE)
    assert world.submissions.save(settled)
    assert _fields(_stored(world)) == _fields(settled)


def test_l_ts2_so_grava_sobre_a_versao_anterior(world: World) -> None:
    place(world, to_till=True)
    place(world, "o2", to_till=True)
    seen = _stored(world)
    first, second = (seen.start(items=1, left_out=(), at=NOW) for _ in range(2))

    assert world.submissions.save(first)
    assert not world.submissions.save(second)
    assert not world.submissions.save(first)
    assert not world.submissions.save(dataclasses.replace(first, version=9))

    assert _stored(world).version == first.version
    assert _stored(world, "o2").state is TillState.PENDING


def test_l_ts2_nao_cria_nem_grava_em_outro_endereco(world: World) -> None:
    order = place(world, to_till=True)
    started = _stored(world).start(items=1, left_out=(), at=NOW)

    assert not world.submissions.save(dataclasses.replace(started, tenant_id=T2))
    assert not world.submissions.save(dataclasses.replace(started, unit_id=U2))
    assert not world.submissions.save(dataclasses.replace(started, order_id=OrderId("nada")))
    assert _stored(world, order.id).state is TillState.PENDING


def test_l_ts3_os_que_estao_na_hora_do_mais_antigo(world: World) -> None:
    for id_, minute in (("o3", 1), ("o2", 1), ("o1", 0), ("o4", 5), ("o5", 0)):
        place(world, id_, minute=minute, to_till=True)
    done = _stored(world, "o5")
    world.submissions.save(done.withdraw())
    sending = _stored(world, "o1").start(items=1, left_out=(), at=NOW)
    world.submissions.save(sending)

    def _due(minutes: int) -> list[str]:
        at = NOW + timedelta(minutes=minutes)
        return [s.order_id for s in world.submissions.list_due(T1, U1, at)]

    assert _due(0) == []
    assert _due(1) == ["o2", "o3"]
    assert _due(10) == ["o2", "o3", "o4", "o1"]


def test_l_ts4_a_lista_e_a_regra_da_entidade_em_todo_caso(world: World) -> None:
    """Estado, motivo, acerto, item de fora, cancelado e atraso: o SQL diz o que a entidade diz."""
    cases = [
        (state, problem, task, left_out, cancelled, wait)
        for state, problem, task, left_out, cancelled, wait in itertools.product(
            TillState,
            (None, TillProblem.NO_POS_CODE),
            (None, *TillTask),
            ((), (2,)),
            (False, True),
            (OVERDUE_AFTER, OVERDUE_AFTER - _INSTANT),
        )
        if problem is not None or state not in {TillState.FAILED, TillState.UNCERTAIN}
    ]
    expected = []
    for number, (state, problem, task, left_out, cancelled, wait) in enumerate(cases):
        id_ = f"o{number:04}"
        order = place(world, id_, minute=number % 7, to_till=True)
        submission = dataclasses.replace(
            TillSubmission.of(order),
            state=state,
            due_at=NOW - wait if state in {TillState.PENDING, TillState.SENDING} else None,
            problem=problem,
            left_out=left_out,
            settlement=None if task is None else TillSettlement(task, "bia", NOW),
            version=2,
        )
        assert world.submissions.save(submission)
        if cancelled:
            advance(world, order, OrderStatus.CANCELLED)
        if submission.needs_attention(cancelled=cancelled, now=NOW):
            expected.append((order.placed_at, id_))

    assert [s.order_id for s in world.submissions.list_open(T1, U1, NOW)] == [
        id_ for _, id_ in sorted(expected)
    ]
    assert expected


def test_l_ts5_cada_unidade_ve_so_o_seu_e_o_comando_ve_os_enderecos(world: World) -> None:
    for id_, service_id, tenant, unit in (("o1", "s1", T1, U1), ("o2", "s2", T1, U2)):
        place(world, id_, service_id, tenant=tenant, unit=unit, to_till=True)
    place(world, "o3", "s3", tenant=T2, minute=1, to_till=True)
    place(world, "o4", to_till=True)
    # O de `t2` está sendo enviado: só volta a estar na hora quando a resposta se perde.
    assert world.submissions.save(_stored(world, "o3", T2).start(items=1, left_out=(), at=NOW))

    def _ids(tenant: TenantId, unit: UnitId) -> list[str]:
        return [s.order_id for s in world.submissions.list_due(tenant, unit, NOW + 60 * _MINUTE)]

    assert (_ids(T1, U1), _ids(T1, U2), _ids(T2, U1)) == (["o1", "o4"], ["o2"], ["o3"])
    assert world.submissions.find_by_order(T2, U1, O1) is None
    assert world.submissions.find_by_order(T1, U2, O1) is None
    assert world.submissions.list_open(T2, U2, NOW) == ()
    assert world.submissions.list_due_units(NOW) == (DueUnit(T1, U1), DueUnit(T1, U2))
    assert world.submissions.list_due_units(NOW + 60 * _MINUTE) == (
        DueUnit(T1, U1),
        DueUnit(T1, U2),
        DueUnit(T2, U1),
    )
