"""A saída: montar, sair, registrar desfechos e encerrar (ADR 12.3.0001)."""

import dataclasses
from collections.abc import Callable
from datetime import datetime
from typing import Any

import pytest

from restaurant_hub.features.delivery.domain.entities.delivery import Delivery
from restaurant_hub.features.delivery.domain.entities.delivery_run import (
    MAX_RUN_STOPS,
    DeliveryRun,
    RunStop,
)
from restaurant_hub.features.delivery.domain.exceptions.errors import (
    DeliveryNotInRunError,
    EmptyRunError,
    InactiveCourierError,
    InvalidDeliveryRecordError,
    InvalidIdentifierError,
    InvalidRunStatusError,
    InvalidRunStopsError,
    StopAlreadySettledError,
)
from restaurant_hub.features.delivery.domain.value_objects.delivery_status import (
    DeliveryStatus,
    NotDeliveredReason,
)
from restaurant_hub.features.delivery.domain.value_objects.identifiers import DeliveryId
from restaurant_hub.features.delivery.domain.value_objects.run_status import RunStatus
from restaurant_hub.features.delivery.domain.value_objects.settled_by import SettledBy
from tests.unit.features.delivery.domain.support import (
    CREATED,
    ENDED,
    LEFT,
    courier,
    delivery,
    run,
)

pytestmark = pytest.mark.unit

_ABSENT = NotDeliveredReason.CUSTOMER_ABSENT
_D1, _D2, _D3 = DeliveryId("d1"), DeliveryId("d2"), DeliveryId("d3")


def _delivered(id_: str) -> Delivery:
    return delivery(id_).dispatch(courier(), LEFT).complete(ENDED)


def _en_route(*ids: str) -> DeliveryRun:
    return run(*(ids or ("d1", "d2"))).depart(courier(), LEFT)


_STATES: dict[RunStatus, Callable[[], DeliveryRun]] = {
    RunStatus.PLANNED: run,
    RunStatus.EN_ROUTE: _en_route,
    RunStatus.FINISHED: lambda: _en_route("d1").record(_delivered("d1"), SettledBy.TEAM),
    RunStatus.CANCELLED: lambda: run().cancel(ENDED),
}


def test_nasce_em_montagem_na_unidade_do_entregador_com_a_ordem_pedida() -> None:
    planned = run("d2", "d1")

    assert (planned.tenant_id, planned.unit_id, planned.courier_id) == ("t1", "u1", "c1")
    assert (planned.status, planned.delivery_ids, planned.version) == (
        RunStatus.PLANNED,
        ("d2", "d1"),
        1,
    )
    assert (planned.created_at, planned.departed_at, planned.finished_at) == (CREATED, None, None)


def test_reordena_inclui_e_retira_de_uma_vez() -> None:
    changed = run("d1", "d2").replan(courier("c2"), [_D3, _D1])

    assert (changed.delivery_ids, changed.courier_id, changed.version) == (("d3", "d1"), "c2", 2)


@pytest.mark.parametrize("operation", ["replan", "depart", "cancel"])
@pytest.mark.parametrize("status", list(RunStatus))
def test_so_a_saida_em_montagem_muda_sai_ou_e_cancelada(status: RunStatus, operation: str) -> None:
    before = _STATES[status]()
    calls: dict[str, Callable[[], DeliveryRun]] = {
        "replan": lambda: before.replan(courier(), [_D1]),
        "depart": lambda: before.depart(courier(), LEFT),
        "cancel": lambda: before.cancel(ENDED),
    }
    assert before.status is status

    if status is RunStatus.PLANNED:
        assert calls[operation]().version == before.version + 1
        return
    with pytest.raises(InvalidRunStatusError, match=rf"'{status}'.*'planned'"):
        calls[operation]()


def test_entregador_desativado_e_recusado_ao_montar_ao_trocar_e_ao_sair() -> None:
    inactive = courier(active=False)

    with pytest.raises(InactiveCourierError):
        DeliveryRun.plan(run().id, inactive, [_D1], CREATED)
    with pytest.raises(InactiveCourierError):
        run().replan(inactive, [_D1])
    with pytest.raises(InactiveCourierError):
        run().depart(inactive, LEFT)


def test_a_vazia_se_monta_mas_nao_sai() -> None:
    empty = run().replan(courier(), [])

    assert empty.stops == ()
    with pytest.raises(EmptyRunError):
        empty.depart(courier(), LEFT)


def test_entrega_repetida_e_paradas_demais_sao_recusadas() -> None:
    limit = [DeliveryId(f"d{n}") for n in range(MAX_RUN_STOPS)]

    assert len(run().replan(courier(), limit).stops) == MAX_RUN_STOPS
    with pytest.raises(InvalidRunStopsError, match="limite de 50"):
        run().replan(courier(), [*limit, DeliveryId("mais")])
    with pytest.raises(InvalidRunStopsError, match="duas vezes"):
        run().replan(courier(), [_D1, _D2, _D1])


def test_a_saida_encerra_com_o_ultimo_desfecho_e_nao_antes() -> None:
    """O segundo critério da issue #386, fora da ordem das paradas."""
    left = _en_route("d1", "d2")
    failed = delivery("d2").dispatch(courier(), LEFT).fail(_ABSENT, ENDED)

    first = left.record(failed, SettledBy.TEAM)
    last = first.record(_delivered("d1"), SettledBy.TEAM)

    assert (left.status, left.departed_at, left.version) == (RunStatus.EN_ROUTE, LEFT, 2)
    assert (first.status, first.finished_at, first.version) == (RunStatus.EN_ROUTE, None, 3)
    assert first.stops == (
        RunStop(_D1),
        RunStop(_D2, DeliveryStatus.NOT_DELIVERED, _ABSENT, ENDED, SettledBy.TEAM),
    )
    assert (last.status, last.finished_at, last.version) == (RunStatus.FINISHED, ENDED, 4)
    assert last.stops == (
        RunStop(_D1, DeliveryStatus.DELIVERED, None, ENDED, SettledBy.TEAM),
        first.stops[1],
    )


@pytest.mark.parametrize("by", list(SettledBy))
def test_a_parada_guarda_por_onde_foi_marcada(by: SettledBy) -> None:
    (stop,) = _en_route("d1").record(_delivered("d1"), by).stops

    assert stop.settled_by is by


def test_a_parada_sabe_se_ja_tem_o_desfecho_pedido() -> None:
    other = NotDeliveredReason.OTHER
    waiting = RunStop(_D1)
    delivered = RunStop(_D1, DeliveryStatus.DELIVERED, None, ENDED, SettledBy.TEAM)
    failed = RunStop(_D1, DeliveryStatus.NOT_DELIVERED, _ABSENT, ENDED, SettledBy.TEAM)

    asked = (None, _ABSENT, other)
    assert [waiting.was_settled_as(reason) for reason in asked] == [False, False, False]
    assert [delivered.was_settled_as(reason) for reason in asked] == [True, False, False]
    assert [failed.was_settled_as(reason) for reason in asked] == [False, True, False]


def test_a_entrega_cancelada_antes_de_sair_some_da_saida_em_montagem() -> None:
    changed = run("d1", "d2").record(
        delivery("d1").fail(NotDeliveredReason.CANCELLED, ENDED), SettledBy.TEAM
    )

    assert (changed.status, changed.delivery_ids, changed.version) == (
        RunStatus.PLANNED,
        ("d2",),
        2,
    )


def test_so_a_parada_a_espera_recebe_desfecho() -> None:
    settled = _en_route("d1", "d2").record(_delivered("d1"), SettledBy.TEAM)

    with pytest.raises(StopAlreadySettledError):
        settled.record(_delivered("d1"), SettledBy.TEAM)
    for candidate in (run("d1"), _en_route("d1")):
        with pytest.raises(DeliveryNotInRunError):
            candidate.record(_delivered("d9"), SettledBy.TEAM)
    for closed in (run("d1"), run("d1").cancel(ENDED)):
        with pytest.raises(InvalidRunStatusError):
            closed.require_awaiting(_D1)
    with pytest.raises(StopAlreadySettledError):
        _STATES[RunStatus.FINISHED]().require_awaiting(_D1)


@pytest.mark.parametrize(
    ("status", "changes"),
    [
        (RunStatus.PLANNED, {"version": 0}),
        (RunStatus.PLANNED, {"departed_at": LEFT}),
        (RunStatus.PLANNED, {"finished_at": ENDED}),
        (
            RunStatus.PLANNED,
            {"stops": (RunStop(_D1, DeliveryStatus.DELIVERED, None, ENDED, SettledBy.TEAM),)},
        ),
        (RunStatus.EN_ROUTE, {"departed_at": None}),
        (RunStatus.EN_ROUTE, {"stops": ()}),
        (
            RunStatus.EN_ROUTE,
            {"stops": (RunStop(_D1, DeliveryStatus.DELIVERED, None, ENDED, SettledBy.TEAM),)},
        ),
        (RunStatus.FINISHED, {"finished_at": None}),
        (RunStatus.FINISHED, {"stops": (RunStop(_D1),)}),
        (RunStatus.FINISHED, {"stops": ()}),
        (RunStatus.CANCELLED, {"finished_at": None}),
        (RunStatus.CANCELLED, {"departed_at": LEFT}),
    ],
)
def test_o_registro_que_nenhuma_operacao_produz_e_recusado(
    status: RunStatus, changes: dict[str, Any]
) -> None:
    with pytest.raises(InvalidDeliveryRecordError):
        dataclasses.replace(_STATES[status](), **changes)


@pytest.mark.parametrize(
    ("outcome", "reason", "at", "by"),
    [
        (DeliveryStatus.EN_ROUTE, None, ENDED, SettledBy.TEAM),
        (DeliveryStatus.DELIVERED, None, None, SettledBy.TEAM),
        (None, None, ENDED, None),
        (DeliveryStatus.DELIVERED, _ABSENT, ENDED, SettledBy.TEAM),
        (DeliveryStatus.NOT_DELIVERED, None, ENDED, SettledBy.TEAM),
        (DeliveryStatus.DELIVERED, None, ENDED, None),
        (None, None, None, SettledBy.COURIER_LINK),
    ],
)
def test_desfecho_incompleto_e_recusado(
    outcome: DeliveryStatus | None,
    reason: NotDeliveredReason | None,
    at: datetime | None,
    by: SettledBy | None,
) -> None:
    with pytest.raises(InvalidDeliveryRecordError):
        RunStop(_D1, outcome, reason, at, by)


@pytest.mark.parametrize("field", ["id", "tenant_id", "unit_id", "courier_id"])
def test_identificador_invalido_e_recusado(field: str) -> None:
    with pytest.raises(InvalidIdentifierError):
        dataclasses.replace(run(), **{field: " "})  # type: ignore[arg-type]
    with pytest.raises(InvalidIdentifierError):
        RunStop(DeliveryId(""))


def test_a_igualdade_e_por_identidade() -> None:
    assert run() == run().cancel(ENDED)
    assert run() != run(id_="r2")
    assert run() != "r1"
    assert len({run(), run().cancel(ENDED)}) == 1
