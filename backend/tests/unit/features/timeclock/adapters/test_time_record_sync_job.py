"""O trabalho de `sync-timeclock`: uma parte por relógio, até a última página."""

import pytest

from restaurant_hub.features.timeclock.adapters.inbound.cli.time_record_sync_job import (
    ClockAddress,
    TimeRecordSyncJob,
)
from restaurant_hub.features.timeclock.application.errors import (
    TimeRecordSourceUnavailableError,
)
from restaurant_hub.features.timeclock.application.ports.out.time_record_source import (
    ClockSourceRef,
    LineIssue,
    LineIssueReason,
    TimeRecordBatch,
)
from tests.fakes.features.timeclock.in_memory_time_record_source import InMemoryTimeRecordSource
from tests.unit.features.timeclock.application.support import (
    CLOCK,
    MONDAY,
    REF_ANA,
    REF_BRUNO,
    SAO_PAULO,
    T1,
    U1,
    World,
    at,
    punch,
)

pytestmark = pytest.mark.unit

_NAME = "restaurante t1, unidade u1, relógio clock-1"


@pytest.fixture
def world() -> World:
    """Cinco registros, um deles ilegível, num relógio que entrega dois por página."""
    world = World(source=InMemoryTimeRecordSource(page_size=2))
    world.fill(
        punch(1, "2026-12-21T15:58"),
        LineIssue(LineIssueReason.MALFORMED, 2, 2),
        punch(3, "2026-12-21T16:01", REF_BRUNO),
        punch(4, "2026-12-22T00:01"),
        punch(5, "2026-12-22T00:02", REF_BRUNO),
    )
    return world


def _job(world: World) -> TimeRecordSyncJob:
    return TimeRecordSyncJob(
        [ClockAddress(T1, U1, CLOCK)],
        world.use_cases()["sync_time_records"],
        lambda tenant_id: world.guard.issue("sistema", tenant_id),
    )


def _stored(world: World) -> list[int]:
    start, end = at(f"{MONDAY}T00:00"), at("2026-12-23T00:00")
    return [record.sequence for record in world.records.list_punches(T1, U1, start, end)]


def test_le_todas_as_paginas_e_diz_so_quantidades(world: World) -> None:
    [(name, work)] = _job(world).parts()

    assert name == _NAME
    outcome = work()

    assert outcome == "4 marcação(ões) nova(s), 0 divergente(s), 1 linha(s) com problema"
    assert _stored(world) == [1, 3, 4, 5]
    assert REF_ANA not in outcome


def test_rodar_de_novo_nao_duplica(world: World) -> None:
    [(_, work)] = _job(world).parts()
    work()

    assert work().startswith("0 marcação(ões)")
    assert _stored(world) == [1, 3, 4, 5]


def test_a_falha_no_meio_guarda_o_que_veio_e_a_proxima_vez_continua(world: World) -> None:
    source = ClockSourceRef(T1, CLOCK, SAO_PAULO)
    fetch = world.source.fetch_after

    def fail_after_the_first(source: ClockSourceRef, after: int | None) -> TimeRecordBatch:
        page = fetch(source, after)
        world.source.fail_with(source, TimeRecordSourceUnavailableError("fora do ar"))
        return page

    world.source.fetch_after = fail_after_the_first  # type: ignore[method-assign]
    [(_, work)] = _job(world).parts()

    with pytest.raises(TimeRecordSourceUnavailableError):
        work()
    assert _stored(world) == [1]

    world.source.fetch_after = fetch  # type: ignore[method-assign]
    world.source.fail_with(source, None)
    assert work().startswith("3 marcação(ões)")
    assert _stored(world) == [1, 3, 4, 5]
