"""Cada unidade conta no próprio fuso, com o ponto de verdade por baixo do hub (issue #399)."""

from typing import cast

import pytest

from restaurant_hub.features.hub.adapters.out.timeclock.local_attendance_read_adapter import (
    LocalAttendanceReadAdapter,
)
from restaurant_hub.features.hub.application.dtos.queries import GetHubOverviewQuery
from restaurant_hub.features.hub.application.ports.out.access_guard import (
    AccessGuard,
    AuthorizedScope,
)
from restaurant_hub.features.hub.application.use_cases.get_hub_overview import (
    GetHubOverviewUseCase,
)
from restaurant_hub.features.hub.domain.value_objects.facts import ShiftStatus, TeamMember, UnitRef
from restaurant_hub.features.hub.domain.value_objects.identifiers import TenantId
from restaurant_hub.features.timeclock.application.dtos.commands import SyncTimeRecordsCommand
from restaurant_hub.features.timeclock.application.facade import AttendanceReadFacade
from restaurant_hub.features.timeclock.domain.entities.clock_person_link import ClockPersonLink
from restaurant_hub.features.timeclock.domain.value_objects.identifiers import ClockSourceId
from tests.fakes.features.hub.in_memory_neighbours import InMemoryScheduleRead, InMemoryStaffRead
from tests.unit.features.hub.application import support as hub
from tests.unit.features.timeclock.application import support as clock

pytestmark = pytest.mark.unit


class _BothUnits:
    """Um guard que concede as duas unidades: o que se prova aqui não é acesso."""

    def authorize(self, *_: object, **__: object) -> AuthorizedScope:
        return AuthorizedScope(TenantId(clock.T1))

    def visible_units(self, _: object) -> tuple[UnitRef, ...]:
        return (hub.CENTRO, hub.MANAUS)


def test_a_mesma_batida_e_atraso_em_sao_paulo_e_saida_antecipada_em_manaus() -> None:
    """Turno das 16:00 às 00:00 nas duas; a batida é a mesma, e Manaus está uma hora atrás."""
    world = clock.World()
    punches = (clock.punch(1, "2026-12-21T16:20"), clock.punch(2, "2026-12-22T00:03"))
    world.timezones.zones[(clock.T1, clock.U2)] = hub.MANAUS.timezone
    world.catalog.add_source(clock.T1, clock.U2, "clock-2", "Entrada")
    world.staff.add_member(clock.T1, clock.U2, clock.ANA, "Ana")
    world.schedule.add_shift(clock.T1, clock.U2, clock.shift("a2"))
    world.guard.grant("manage_attendance", tenant_id=clock.T1, unit_id=clock.U2)
    for unit, source in ((clock.U1, clock.CLOCK), (clock.U2, ClockSourceId("clock-2"))):
        world.fill(*punches, source=source)
        world.use_cases()["sync_time_records"].execute(
            SyncTimeRecordsCommand(world.actor, clock.T1, unit, source)
        )
        world.links.add(ClockPersonLink(clock.T1, unit, clock.REF_ANA, clock.ANA))
    staff = InMemoryStaffRead()
    for ref in (hub.CENTRO, hub.MANAUS):
        staff.teams[(hub.T1, ref.unit_id)] = (TeamMember(hub.ANA, "Ana", None),)
    use_case = GetHubOverviewUseCase(
        InMemoryScheduleRead(),
        staff,
        LocalAttendanceReadAdapter(AttendanceReadFacade(world.use_cases()["get_attendance"])),
        units=_BothUnits(),
        guard=cast(AccessGuard, _BothUnits()),
    )

    result = use_case.execute(GetHubOverviewQuery(world.actor, None, clock.MONDAY, clock.MONDAY))

    assert {
        entry.unit.timezone: [count.status for count in entry.panel.attendance]
        for entry in result.units
    } == {
        "America/Sao_Paulo": [ShiftStatus.LATE],
        "America/Manaus": [ShiftStatus.EARLY_LEAVE],
    }
