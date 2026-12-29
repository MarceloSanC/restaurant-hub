"""Use case: o previsto contra o realizado da unidade num período (Stage 7.4).

Junta quatro leituras e entrega a conta ao domínio, uma pessoa por vez. A escala vem com
**um** dia a mais de cada lado e as marcações com **dois**: o turno vizinho decide a janela do
dia da ponta (`attendance.md` §4.1).

Nada é gravado: mudar a escala, o vínculo ou a tolerância muda o relatório na leitura seguinte.
"""

from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from typing import Final
from zoneinfo import ZoneInfo

from restaurant_hub.features.timeclock.application.dtos.queries import GetAttendanceQuery
from restaurant_hub.features.timeclock.application.dtos.results import (
    AttendanceResult,
    AttendanceRowResult,
    ClockSourceResult,
    UnidentifiedResult,
    to_attendance_row,
    to_tolerance_result,
)
from restaurant_hub.features.timeclock.application.errors import InvalidAttendanceRequestError
from restaurant_hub.features.timeclock.application.ports.out.access_guard import (
    PERMISSION_MANAGE_ATTENDANCE,
    AccessGuard,
)
from restaurant_hub.features.timeclock.application.ports.out.clock_person_link_repository import (
    ClockPersonLinkRepository,
)
from restaurant_hub.features.timeclock.application.ports.out.clock_source_catalog import (
    ClockSourceCatalog,
)
from restaurant_hub.features.timeclock.application.ports.out.schedule_read_port import (
    ScheduleReadPort,
)
from restaurant_hub.features.timeclock.application.ports.out.staff_read_port import (
    StaffMember,
    StaffReadPort,
)
from restaurant_hub.features.timeclock.application.ports.out.time_record_repository import (
    TimeRecordRepository,
)
from restaurant_hub.features.timeclock.application.ports.out.tolerance_config_repository import (
    ToleranceConfigRepository,
)
from restaurant_hub.features.timeclock.application.ports.out.unit_timezone_port import (
    UnitTimezonePort,
)
from restaurant_hub.features.timeclock.application.use_cases._reading import (
    tolerances_of,
    zone_of,
)
from restaurant_hub.features.timeclock.domain.entities.time_record import TimeRecord
from restaurant_hub.features.timeclock.domain.services.instants import to_instant
from restaurant_hub.features.timeclock.domain.services.reconciliation import (
    ReconciliationInput,
    reconcile,
)
from restaurant_hub.features.timeclock.domain.value_objects.attendance import (
    ShiftAttendance,
    UnscheduledWork,
)
from restaurant_hub.features.timeclock.domain.value_objects.day_cutoffs import DayCutoffs
from restaurant_hub.features.timeclock.domain.value_objects.identifiers import EmployeeId
from restaurant_hub.features.timeclock.domain.value_objects.planned_shift import PlannedShift
from restaurant_hub.features.timeclock.domain.value_objects.tolerance_config import (
    ToleranceConfig,
)

# Seis semanas: cabe o mês inteiro com as pontas das semanas.
MAX_DAYS: Final = 42
_FIRST_YEAR: Final = 2000
_LAST_YEAR: Final = 2100
_ONE_DAY: Final = timedelta(days=1)


class GetAttendanceUseCase:
    """O relatório da unidade, calculado na hora."""

    def __init__(  # noqa: PLR0913 — cada leitura que o relatório cruza é um port
        self,
        schedule: ScheduleReadPort,
        staff: StaffReadPort,
        records: TimeRecordRepository,
        links: ClockPersonLinkRepository,
        catalog: ClockSourceCatalog,
        config: ToleranceConfigRepository,
        timezones: UnitTimezonePort,
        guard: AccessGuard,
    ) -> None:
        self._schedule = schedule
        self._staff = staff
        self._records = records
        self._links = links
        self._catalog = catalog
        self._config = config
        self._timezones = timezones
        self._guard = guard

    def execute(self, query: GetAttendanceQuery) -> AttendanceResult:
        """As linhas do período, a cobertura e o que ficou sem identificação.

        Raises:
            InvalidAttendanceRequestError: período invertido, maior que `MAX_DAYS` dias ou
                fora dos anos aceitos.
            UnitTimezoneUnavailableError: sem o fuso da unidade.
        """
        # Autorização do alvo antes de tudo (ADR 0.0.0020).
        self._guard.authorize(
            query.actor,
            PERMISSION_MANAGE_ATTENDANCE,
            tenant_id=query.tenant_id,
            unit_id=query.unit_id,
        )
        first, last = query.first_day, query.last_day
        _check_period(first, last)
        tenant_id, unit_id = query.tenant_id, query.unit_id
        zone = zone_of(self._timezones, tenant_id, unit_id)

        # A cobertura antes das marcações: na ordem inversa, a sincronização que comitasse entre as
        # duas leituras traria a cobertura nova sem as marcações dela, e viraria falta indevida.
        sources = self._sources(query)
        covered_until = _coverage(sources)
        planned = self._schedule.list_planned(tenant_id, unit_id, first - _ONE_DAY, last + _ONE_DAY)
        punches = self._records.list_punches(
            tenant_id,
            unit_id,
            to_instant(datetime.combine(first - 2 * _ONE_DAY, time()), zone),
            to_instant(datetime.combine(last + 3 * _ONE_DAY, time()), zone),
        )
        links = {
            link.person_ref: link.employee_id for link in self._links.list_links(tenant_id, unit_id)
        }
        members = {
            member.employee_id: member
            for member in self._staff.list_members(
                tenant_id,
                unit_id,
                frozenset(links.values()) | {shift.employee_id for shift in planned.shifts},
            )
        }
        tolerances = tolerances_of(self._config, tenant_id)

        # Vínculo com registro que saiu do cadastro não identifica ninguém.
        identified = {ref: employee for ref, employee in links.items() if employee in members}
        punches_of: dict[EmployeeId, list[datetime]] = defaultdict(list)
        unidentified: list[TimeRecord] = []
        for record in punches:
            if record.person_ref in identified:
                punches_of[identified[record.person_ref]].append(record.punched_at)
            else:
                unidentified.append(record)

        shifts_of: dict[EmployeeId, list[PlannedShift]] = defaultdict(list)
        for shift in planned.shifts:
            shifts_of[shift.employee_id].append(shift)

        period = _Period(first, last, planned.cutoffs, zone, tolerances, covered_until)
        linked = frozenset(identified.values())
        rows = [
            row
            # Desligado não aparece: fica para a página de histórico (ADR 4.1.0006).
            for member in members.values()
            if member.active and query.employee_id in (None, member.employee_id)
            for row in period.rows_of(
                member,
                tuple(shifts_of[member.employee_id]),
                tuple(punches_of[member.employee_id]),
                linked=member.employee_id in linked,
            )
        ]
        return AttendanceResult(
            rows=tuple(sorted(rows, key=_order)),
            unidentified=period.unidentified(unidentified),
            sources=sources,
            covered_until=covered_until,
            tolerances=to_tolerance_result(tolerances),
        )

    def _sources(self, query: GetAttendanceQuery) -> tuple[ClockSourceResult, ...]:
        stored = {
            source.source_id: source
            for source in self._records.list_sources(query.tenant_id, query.unit_id)
        }
        return tuple(
            ClockSourceResult(
                source_id=configured.source_id,
                name=configured.name,
                last_synced_at=known.last_synced_at if known else None,
                covered_until=known.covered_until if known else None,
            )
            for configured in self._catalog.list_unit_sources(query.tenant_id, query.unit_id)
            for known in (stored.get(configured.source_id),)
        )


@dataclass(frozen=True)
class _Period:
    """O que é igual para todas as pessoas do relatório."""

    first_day: date
    last_day: date
    cutoffs: DayCutoffs
    zone: ZoneInfo
    tolerances: ToleranceConfig
    covered_until: datetime | None

    def rows_of(
        self,
        member: StaffMember,
        shifts: tuple[PlannedShift, ...],
        punches: tuple[datetime, ...],
        *,
        linked: bool,
    ) -> list[AttendanceRowResult]:
        """As linhas de uma pessoa.

        Sem vínculo, a cobertura dela é desconhecida: as marcações podem estar guardadas sem
        identificação, e dizer "faltou" seria afirmar o que não se sabe.
        """
        report = reconcile(
            ReconciliationInput(
                employee_id=member.employee_id,
                first_day=self.first_day,
                last_day=self.last_day,
                shifts=shifts,
                punches=punches,
                cutoffs=self.cutoffs,
                zone=self.zone,
                tolerances=self.tolerances,
                covered_until=self.covered_until if linked else None,
            )
        )
        found: list[ShiftAttendance | UnscheduledWork] = [*report.shifts, *report.unscheduled]
        return [to_attendance_row(member, row, linked=linked) for row in found]

    def unidentified(self, records: Iterable[TimeRecord]) -> UnidentifiedResult:
        """Só as do período pedido, contado de corte a corte; a margem fica de fora."""
        start, end = self._opening(self.first_day), self._opening(self.last_day + _ONE_DAY)
        inside = [record for record in records if start <= record.punched_at < end]
        return UnidentifiedResult(
            people=len({record.person_ref for record in inside}), punches=len(inside)
        )

    def _opening(self, day: date) -> datetime:
        return to_instant(datetime.combine(day, self.cutoffs.opening(day)), self.zone)


def _check_period(first: date, last: date) -> None:
    if first > last:
        raise InvalidAttendanceRequestError("o primeiro dia vem depois do último")
    if (last - first).days >= MAX_DAYS:
        raise InvalidAttendanceRequestError(f"o período vai até {MAX_DAYS} dias")
    # Na ponta do calendário, a margem de dias sairia dele.
    if first.year < _FIRST_YEAR or last.year > _LAST_YEAR:
        raise InvalidAttendanceRequestError(f"o ano vai de {_FIRST_YEAR} a {_LAST_YEAR}")


def _coverage(sources: tuple[ClockSourceResult, ...]) -> datetime | None:
    """A do relógio mais atrasado; desconhecida se faltar a de qualquer um deles."""
    known = [source.covered_until for source in sources if source.covered_until is not None]
    return min(known) if known and len(known) == len(sources) else None


def _order(row: AttendanceRowResult) -> tuple[date, datetime, str, str, str]:
    """Dia, início (o batido, se não há previsto), nome; os ids desempatam."""
    start = row.planned.start if row.planned else row.actual_in.at if row.actual_in else None
    return (
        row.operational_day,
        start or datetime.min,
        row.display_name.casefold(),
        row.employee_id,
        row.planned.assignment_id if row.planned else "",
    )
