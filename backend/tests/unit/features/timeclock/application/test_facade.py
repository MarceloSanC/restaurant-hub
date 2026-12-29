"""`AttendanceReadFacade` — o que o ponto mostra ao hub (Stage 8.1, ADR 8.1.0001)."""

import dataclasses
from datetime import date, datetime, timedelta

import pytest

from restaurant_hub.features.timeclock.application.dtos.commands import SyncTimeRecordsCommand
from restaurant_hub.features.timeclock.application.errors import (
    InvalidAttendanceRequestError,
)
from restaurant_hub.features.timeclock.application.facade import (
    AttendanceEntry,
    AttendancePeriod,
    AttendanceReadFacade,
)
from restaurant_hub.features.timeclock.domain.entities.clock_person_link import ClockPersonLink
from restaurant_hub.features.timeclock.domain.value_objects.identifiers import ClockSourceId
from tests.fakes.features.timeclock.in_memory_access_guard import FakeAuthorizationRejected
from tests.unit.features.timeclock.application.support import (
    ANA,
    CLOCK,
    MONDAY,
    NOW,
    REF_ANA,
    T1,
    U1,
    World,
    punch,
)

pytestmark = pytest.mark.unit

_TUESDAY = MONDAY + timedelta(1)


def _read(world: World, unit: str = U1, last: date = _TUESDAY) -> AttendancePeriod:
    facade = AttendanceReadFacade(world.use_cases()["get_attendance"])
    return facade.read_period(world.actor, T1, unit, MONDAY, last)


def _sync(world: World, source: str = CLOCK) -> None:
    world.use_cases()["sync_time_records"].execute(
        SyncTimeRecordsCommand(world.actor, T1, U1, ClockSourceId(source))
    )


def test_o_turno_e_o_trabalho_fora_de_escala_saem_conciliados(world: World) -> None:
    world.fill(
        punch(1, "2026-12-21T16:20"),
        punch(2, "2026-12-22T00:03"),
        punch(3, "2026-12-22T10:00"),
        punch(4, "2026-12-22T11:00"),
    )
    _sync(world)
    world.links.add(ClockPersonLink(T1, U1, REF_ANA, ANA))

    found = _read(world)

    assert found == AttendancePeriod(
        (
            AttendanceEntry("ana", MONDAY, "late", 480, 463),
            AttendanceEntry("ana", _TUESDAY, "unscheduled", None, 60),
        ),
        has_clock=True,
        covered_until=NOW,
        last_synced_at=NOW,
    )


def test_relogio_nunca_lido_e_unidade_sem_relogio_sao_desconhecidos(world: World) -> None:
    never_synced = _read(world)
    world.catalog = type(world.catalog)()
    without_clock = _read(world)

    pending = (AttendanceEntry("ana", MONDAY, "pending", 480, None),)
    assert never_synced == AttendancePeriod(pending, True, None, None)
    assert without_clock == AttendancePeriod(pending, False, None, None)


def test_com_dois_relogios_vale_a_leitura_mais_recente(world: World) -> None:
    """E um terceiro, nunca lido, não a apaga."""
    second = ClockSourceId("clock-2")
    for source in (second, ClockSourceId("clock-3")):
        world.catalog.add_source(T1, U1, source, source)
    world.fill(source=second)
    _sync(world)
    world.clock = type(world.clock)(NOW + timedelta(hours=1))
    _sync(world, second)

    assert _read(world).last_synced_at == NOW + timedelta(hours=1)


def test_a_recusa_e_o_erro_do_use_case_sobem_crus(world: World) -> None:
    with pytest.raises(FakeAuthorizationRejected):
        _read(world, "u2")
    with pytest.raises(InvalidAttendanceRequestError):
        _read(world, last=MONDAY - timedelta(1))


def test_so_saem_primitivos() -> None:
    assert {field.type for field in dataclasses.fields(AttendanceEntry)} == {
        str,
        date,
        int | None,
    }
    assert {field.type for field in dataclasses.fields(AttendancePeriod)} == {
        tuple[AttendanceEntry, ...],
        bool,
        datetime | None,
    }
