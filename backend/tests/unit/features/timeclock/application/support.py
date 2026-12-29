"""O ambiente dos use cases de timeclock sobre os fakes.

A unidade `u1` fica em São Paulo (UTC-3), tem o relógio `clock-1` e a Ana escalada das 16:00 às
00:00 na segunda-feira 2026-12-21. O gerente está autorizado.
"""

from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta
from typing import Any

from restaurant_hub.features.timeclock.application.ports.out.access_guard import (
    PERMISSION_MANAGE_ATTENDANCE,
    PERMISSION_MANAGE_STAFF,
    PERMISSION_MANAGE_TENANT,
)
from restaurant_hub.features.timeclock.application.ports.out.time_record_source import (
    ClockPerson,
    ClockSourceRef,
    RawTimeRecord,
)
from restaurant_hub.features.timeclock.application.use_cases.get_attendance import (
    GetAttendanceUseCase,
)
from restaurant_hub.features.timeclock.application.use_cases.get_tolerances import (
    GetTolerancesUseCase,
)
from restaurant_hub.features.timeclock.application.use_cases.link_clock_person import (
    LinkClockPersonUseCase,
)
from restaurant_hub.features.timeclock.application.use_cases.list_clock_people import (
    ListClockPeopleUseCase,
)
from restaurant_hub.features.timeclock.application.use_cases.sync_time_records import (
    SyncTimeRecordsUseCase,
)
from restaurant_hub.features.timeclock.application.use_cases.unlink_clock_person import (
    UnlinkClockPersonUseCase,
)
from restaurant_hub.features.timeclock.application.use_cases.update_tolerances import (
    UpdateTolerancesUseCase,
)
from restaurant_hub.features.timeclock.domain.value_objects.identifiers import (
    AssignmentId,
    ClockSourceId,
    EmployeeId,
    JobFunctionId,
    PersonRef,
    TenantId,
    UnitId,
)
from restaurant_hub.features.timeclock.domain.value_objects.planned_shift import PlannedShift
from tests.fakes.features.timeclock.in_memory_access_guard import InMemoryAccessGuard
from tests.fakes.features.timeclock.in_memory_clock_person_link_repository import (
    InMemoryClockPersonLinkRepository,
)
from tests.fakes.features.timeclock.in_memory_neighbours import (
    InMemoryClockSourceCatalog,
    InMemoryScheduleRead,
    InMemoryStaffRead,
    InMemoryUnitTimezones,
)
from tests.fakes.features.timeclock.in_memory_time_record_repository import (
    InMemoryTimeRecordRepository,
)
from tests.fakes.features.timeclock.in_memory_time_record_source import (
    Entry,
    InMemoryTimeRecordSource,
)
from tests.fakes.features.timeclock.in_memory_tolerance_config_repository import (
    InMemoryToleranceConfigRepository,
)
from tests.fakes.shared.fake_clock import FakeClock

T1, U1, U2 = TenantId("t1"), UnitId("u1"), UnitId("u2")
CLOCK = ClockSourceId("clock-1")
ANA, BRUNO = EmployeeId("ana"), EmployeeId("bruno")
REF_ANA, REF_BRUNO = PersonRef("ref-ana"), PersonRef("ref-bruno")
MONDAY = date(2026, 12, 21)
NOW = datetime(2026, 12, 28, 12, tzinfo=UTC)
SAO_PAULO = "America/Sao_Paulo"


def at(text: str) -> datetime:
    """`2026-12-21T15:58` no relógio de São Paulo, como instante."""
    return datetime.fromisoformat(f"{text}:00-03:00")


def punch(sequence: int, text: str, ref: str = REF_ANA) -> RawTimeRecord:
    return RawTimeRecord(sequence, at(text), ref)


def shift(
    key: str = "a1", employee: EmployeeId = ANA, day: date = MONDAY, start: int = 16, end: int = 24
) -> PlannedShift:
    """Turno sem intervalo, com as horas previstas da duração."""
    midnight = datetime.combine(day, datetime.min.time())
    return PlannedShift(
        assignment_id=AssignmentId(key),
        employee_id=employee,
        job_function_id=JobFunctionId("cook"),
        operational_day=day,
        start=midnight + timedelta(hours=start),
        end=midnight + timedelta(hours=end),
        break_minutes=0,
        planned_minutes=(end - start) * 60,
    )


@dataclass
class World:
    """Os fakes, já com a unidade, o relógio e o turno da Ana."""

    guard: InMemoryAccessGuard = field(default_factory=InMemoryAccessGuard)
    source: InMemoryTimeRecordSource = field(default_factory=InMemoryTimeRecordSource)
    catalog: InMemoryClockSourceCatalog = field(default_factory=InMemoryClockSourceCatalog)
    records: InMemoryTimeRecordRepository = field(default_factory=InMemoryTimeRecordRepository)
    links: InMemoryClockPersonLinkRepository = field(
        default_factory=InMemoryClockPersonLinkRepository
    )
    config: InMemoryToleranceConfigRepository = field(
        default_factory=InMemoryToleranceConfigRepository
    )
    schedule: InMemoryScheduleRead = field(default_factory=InMemoryScheduleRead)
    staff: InMemoryStaffRead = field(default_factory=InMemoryStaffRead)
    timezones: InMemoryUnitTimezones = field(default_factory=InMemoryUnitTimezones)
    clock: FakeClock = field(default_factory=lambda: FakeClock(NOW))
    actor: Any = None

    def __post_init__(self) -> None:
        self.actor = self.guard.issue("gerente", T1)
        self.guard.grant(PERMISSION_MANAGE_ATTENDANCE, tenant_id=T1, unit_id=U1)
        self.guard.grant(PERMISSION_MANAGE_STAFF, tenant_id=T1, unit_id=U1)
        self.guard.grant_tenant(PERMISSION_MANAGE_TENANT, tenant_id=T1)
        self.timezones.zones[(T1, U1)] = SAO_PAULO
        self.catalog.add_source(T1, U1, CLOCK, "Entrada")
        self.staff.add_member(T1, U1, ANA, "Ana")
        self.staff.add_member(T1, U1, BRUNO, "Bruno")
        self.schedule.add_shift(T1, U1, shift())
        self.fill()

    def fill(
        self,
        *entries: Entry,
        source: str = CLOCK,
        people: tuple[ClockPerson, ...] = (),
        covered_until: datetime | None = NOW,
    ) -> None:
        """Troca o que o relógio tem."""
        self.source.add_source(
            ClockSourceRef(T1, source, SAO_PAULO), entries, people, covered_until
        )

    def use_cases(self) -> dict[str, Any]:
        """Todos os use cases do BC, pelo nome do módulo."""
        guard = self.guard
        return {
            "get_attendance": GetAttendanceUseCase(
                self.schedule,
                self.staff,
                self.records,
                self.links,
                self.catalog,
                self.config,
                self.timezones,
                guard,
            ),
            "get_tolerances": GetTolerancesUseCase(self.config, guard),
            "link_clock_person": LinkClockPersonUseCase(
                self.source,
                self.catalog,
                self.records,
                self.links,
                self.staff,
                self.timezones,
                guard,
            ),
            "list_clock_people": ListClockPeopleUseCase(
                self.source, self.catalog, self.records, self.links, self.timezones, guard
            ),
            "sync_time_records": SyncTimeRecordsUseCase(
                self.source, self.catalog, self.records, self.timezones, self.clock, guard
            ),
            "unlink_clock_person": UnlinkClockPersonUseCase(self.links, guard),
            "update_tolerances": UpdateTolerancesUseCase(self.config, guard),
        }
