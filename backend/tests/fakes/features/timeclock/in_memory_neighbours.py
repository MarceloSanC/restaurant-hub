"""Fakes das leituras de vizinhos e da configuração: escala, staff, fuso e catálogo de relógios.

Cumprem as leis dos quatro ports. Os adapters reais são finos, e cada um tem o seu teste sobre
a fachada do vizinho.
"""

from datetime import date, time

from restaurant_hub.features.timeclock.application.ports.out.clock_source_catalog import (
    ClockSourceCatalog,
    ConfiguredClockSource,
)
from restaurant_hub.features.timeclock.application.ports.out.schedule_read_port import (
    PlannedPeriod,
    ScheduleReadPort,
)
from restaurant_hub.features.timeclock.application.ports.out.staff_read_port import (
    StaffMember,
    StaffReadPort,
)
from restaurant_hub.features.timeclock.application.ports.out.unit_timezone_port import (
    UnitTimezonePort,
)
from restaurant_hub.features.timeclock.domain.value_objects.day_cutoffs import DayCutoffs
from restaurant_hub.features.timeclock.domain.value_objects.identifiers import (
    ClockSourceId,
    EmployeeId,
    TenantId,
    UnitId,
)
from restaurant_hub.features.timeclock.domain.value_objects.planned_shift import PlannedShift


class InMemoryScheduleRead:
    """Turnos por unidade e cortes por dia. `asked` guarda os intervalos pedidos."""

    def __init__(self) -> None:
        self._shifts: list[tuple[str, str, PlannedShift]] = []
        self.cutoffs: dict[date, time] = {}
        self.current_cutoff = time(5)
        self.asked: list[tuple[date, date]] = []

    def add_shift(self, tenant_id: str, unit_id: str, shift: PlannedShift) -> None:
        self._shifts.append((tenant_id, unit_id, shift))

    def list_planned(
        self, tenant_id: TenantId, unit_id: UnitId, first_day: date, last_day: date
    ) -> PlannedPeriod:
        self.asked.append((first_day, last_day))
        return PlannedPeriod(
            shifts=tuple(
                shift
                for tenant, unit, shift in self._shifts
                if (tenant, unit) == (tenant_id, unit_id)
                and first_day <= shift.operational_day <= last_day
            ),
            cutoffs=DayCutoffs(
                self.current_cutoff,
                {day: at for day, at in self.cutoffs.items() if first_day <= day <= last_day},
            ),
        )


class InMemoryStaffRead:
    """Registros por unidade."""

    def __init__(self) -> None:
        self._members: dict[tuple[str, str, str], StaffMember] = {}

    def add_member(
        self, tenant_id: str, unit_id: str, employee_id: str, name: str, *, active: bool = True
    ) -> None:
        self._members[(tenant_id, unit_id, employee_id)] = StaffMember(
            EmployeeId(employee_id), name, active
        )

    def list_members(
        self, tenant_id: TenantId, unit_id: UnitId, employee_ids: frozenset[EmployeeId]
    ) -> tuple[StaffMember, ...]:
        return tuple(
            member
            for (tenant, unit, employee), member in self._members.items()
            if (tenant, unit) == (tenant_id, unit_id) and employee in employee_ids
        )


class InMemoryUnitTimezones:
    """O fuso de cada unidade conhecida."""

    def __init__(self) -> None:
        self.zones: dict[tuple[str, str], str] = {}

    def find_timezone(self, tenant_id: TenantId, unit_id: UnitId) -> str | None:
        return self.zones.get((tenant_id, unit_id))


class InMemoryClockSourceCatalog:
    """Os relógios de cada unidade, na ordem em que foram declarados."""

    def __init__(self) -> None:
        self._sources: list[tuple[str, str, ConfiguredClockSource]] = []

    def add_source(self, tenant_id: str, unit_id: str, source_id: str, name: str) -> None:
        self._sources.append(
            (tenant_id, unit_id, ConfiguredClockSource(ClockSourceId(source_id), name))
        )

    def remove_source(self, source_id: str) -> None:
        self._sources = [item for item in self._sources if item[2].source_id != source_id]

    def list_unit_sources(
        self, tenant_id: TenantId, unit_id: UnitId
    ) -> tuple[ConfiguredClockSource, ...]:
        return tuple(
            source
            for tenant, unit, source in self._sources
            if (tenant, unit) == (tenant_id, unit_id)
        )


_schedule: ScheduleReadPort = InMemoryScheduleRead()
_staff: StaffReadPort = InMemoryStaffRead()
_timezones: UnitTimezonePort = InMemoryUnitTimezones()
_catalog: ClockSourceCatalog = InMemoryClockSourceCatalog()
