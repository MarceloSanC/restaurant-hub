"""O ambiente do use case do hub sobre os fakes."""

from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal

from restaurant_hub.features.hub.application.dtos.queries import GetHubOverviewQuery
from restaurant_hub.features.hub.application.dtos.results import HubOverviewResult
from restaurant_hub.features.hub.application.use_cases.get_hub_overview import (
    GetHubOverviewUseCase,
)
from restaurant_hub.features.hub.domain.value_objects.facts import (
    AttendanceFact,
    DemandedSlots,
    ShiftStatus,
    SlotAssignment,
    TeamMember,
    UnitAttendance,
    UnitRef,
    UnitStaffing,
)
from restaurant_hub.features.hub.domain.value_objects.identifiers import (
    EmployeeId,
    TenantId,
    UnitId,
)
from tests.fakes.features.hub.in_memory_access_guard import (
    FakeActor,
    InMemoryAccessGuard,
)
from tests.fakes.features.hub.in_memory_neighbours import (
    InMemoryAttendanceRead,
    InMemoryScheduleRead,
    InMemoryStaffRead,
)

T1 = TenantId("t1")
DAY = date(2026, 12, 21)
NOW = datetime(2026, 12, 28, 12, tzinfo=UTC)
CENTRO = UnitRef(UnitId("u1"), "Centro", "America/Sao_Paulo")
MANAUS = UnitRef(UnitId("u2"), "Amazonas", "America/Manaus")
ANA = EmployeeId("ana")


@dataclass
class World:
    """Duas unidades: o Centro com escala, equipe e ponto; a de Manaus sem nada disso."""

    guard: InMemoryAccessGuard = field(default_factory=InMemoryAccessGuard)
    schedule: InMemoryScheduleRead = field(default_factory=InMemoryScheduleRead)
    staff: InMemoryStaffRead = field(default_factory=InMemoryStaffRead)
    attendance: InMemoryAttendanceRead = field(default_factory=InMemoryAttendanceRead)

    def __post_init__(self) -> None:
        self.owner = self.guard.issue("dona", T1, whole_tenant=True)
        self.manager = self.guard.issue("gerente", T1)
        for unit in (CENTRO, MANAUS):
            self.guard.show(self.owner, unit, "view_hub")
        self.guard.show(self.manager, CENTRO, "view_hub")
        address = (T1, CENTRO.unit_id)
        self.staff.teams[address] = (TeamMember(ANA, "Ana", Decimal(44)),)
        self.schedule.staffing[address] = UnitStaffing(
            frozenset({DAY}), (DemandedSlots(DAY, 2, (SlotAssignment(ANA, 420, True),)),)
        )
        self.attendance.periods[address] = UnitAttendance(
            (AttendanceFact(ANA, DAY, ShiftStatus.ON_TIME, 420, 425),),
            has_clock=True,
            covered_until=NOW,
            last_synced_at=NOW + timedelta(minutes=1),
        )

    def use_case(self) -> GetHubOverviewUseCase:
        return GetHubOverviewUseCase(
            self.schedule, self.staff, self.attendance, units=self.guard, guard=self.guard
        )

    def run(
        self,
        actor: FakeActor | None = None,
        unit_id: UnitId | None = None,
        first: date = DAY,
        last: date = DAY,
    ) -> HubOverviewResult:
        return self.use_case().execute(
            GetHubOverviewQuery(actor or self.owner, unit_id, first, last)
        )

    def reads(self) -> list[str]:
        return [*self.schedule.calls, *self.staff.calls, *self.attendance.calls]
