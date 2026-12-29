"""Resultados dos use cases de timeclock.

`person_ref` fica fora do `repr`: é código de pessoa, e `repr` acaba em log.
"""

from dataclasses import dataclass, field
from datetime import date, datetime

from restaurant_hub.features.timeclock.application.ports.out.staff_read_port import StaffMember
from restaurant_hub.features.timeclock.domain.value_objects.attendance import (
    ClockEdge,
    ShiftAttendance,
    UnscheduledWork,
)
from restaurant_hub.features.timeclock.domain.value_objects.planned_shift import PlannedShift
from restaurant_hub.features.timeclock.domain.value_objects.tolerance_config import (
    ToleranceConfig,
)


@dataclass(frozen=True)
class LineIssueResult:
    """Uma linha do relógio que não pôde ser aceita, sem nada do conteúdo dela."""

    reason: str
    line_number: int | None
    sequence: int | None


@dataclass(frozen=True)
class SyncResult:
    """O que uma sincronização fez.

    Attributes:
        imported: marcações novas guardadas.
        conflicts: marcações que divergem da já guardada; vale a guardada.
        issues: as linhas com problema; as boas do mesmo lote foram guardadas.
        has_more: ainda há o que ler: chame de novo.
        covered_until: até quando as marcações já chegaram; `None` = não se sabe.
    """

    source_id: str
    imported: int
    conflicts: int
    issues: tuple[LineIssueResult, ...]
    has_more: bool
    covered_until: datetime | None
    last_synced_at: datetime


@dataclass(frozen=True)
class ToleranceResult:
    """As tolerâncias, em minutos."""

    late_minutes: int
    early_leave_minutes: int


@dataclass(frozen=True)
class ClockPersonResult:
    """Uma pessoa do relógio.

    Attributes:
        name: lido do relógio agora; `None` quando ele não a conhece mais.
        employee_id: o registro ligado a ela, se houver.
        has_punched: já marcou o ponto nesta unidade.
    """

    person_ref: str = field(repr=False)
    name: str | None = field(repr=False)
    registration: str | None = field(repr=False)
    employee_id: str | None
    has_punched: bool


@dataclass(frozen=True)
class ClockPeopleResult:
    """As pessoas da unidade e quantas, no relógio, estão sem documento e não têm como ligar."""

    people: tuple[ClockPersonResult, ...]
    without_document: int


@dataclass(frozen=True)
class AttendanceEdgeResult:
    """Uma entrada ou saída, relógio da unidade; `inferred` quando não houve marcação ali."""

    at: datetime
    inferred: bool


@dataclass(frozen=True)
class PlannedResult:
    """O previsto de uma linha, relógio da unidade."""

    assignment_id: str
    job_function_id: str
    start: datetime
    end: datetime
    planned_minutes: int


@dataclass(frozen=True)
class AttendanceRowResult:
    """Uma linha do relatório: um turno previsto, ou o trabalho fora de escala de um dia.

    Attributes:
        linked: falso quando ninguém ligou o registro a uma pessoa do relógio. A linha fica
            `pending`: sem vínculo não há como dizer que alguém faltou.
        planned: `None` em `unscheduled`.
        worked_minutes: zero na falta, `None` quando desconhecido.
    """

    employee_id: str
    display_name: str
    linked: bool
    operational_day: date
    status: str
    planned: PlannedResult | None
    actual_in: AttendanceEdgeResult | None
    actual_out: AttendanceEdgeResult | None
    worked_minutes: int | None
    late_minutes: int | None
    early_leave_minutes: int | None


@dataclass(frozen=True)
class UnidentifiedResult:
    """As marcações do período que não são de ninguém do cadastro."""

    people: int
    punches: int


@dataclass(frozen=True)
class ClockSourceResult:
    """Um relógio da unidade; os dois instantes são `None` se nunca foi sincronizado."""

    source_id: str
    name: str
    last_synced_at: datetime | None
    covered_until: datetime | None


@dataclass(frozen=True)
class AttendanceResult:
    """O relatório da unidade.

    Attributes:
        rows: por dia, início e nome.
        covered_until: a cobertura do relógio mais atrasado; `None` = não se sabe, e nenhuma
            linha é falta.
        tolerances: as aplicadas neste relatório.
    """

    rows: tuple[AttendanceRowResult, ...]
    unidentified: UnidentifiedResult
    sources: tuple[ClockSourceResult, ...]
    covered_until: datetime | None
    tolerances: ToleranceResult


def to_tolerance_result(tolerances: ToleranceConfig) -> ToleranceResult:
    return ToleranceResult(tolerances.late_minutes, tolerances.early_leave_minutes)


def to_attendance_row(
    member: StaffMember, row: ShiftAttendance | UnscheduledWork, *, linked: bool
) -> AttendanceRowResult:
    """As duas formas de linha do domínio numa só: a de fora de escala não tem previsto."""
    if isinstance(row, ShiftAttendance):
        shift, day = row.shift, row.shift.operational_day
        actual_in, actual_out = row.actual_in, row.actual_out
        late, early = row.late_minutes, row.early_leave_minutes
    else:
        shift, day = None, row.operational_day
        actual_in = ClockEdge(row.first_in)
        actual_out = None if row.last_out is None else ClockEdge(row.last_out)
        late = early = None
    return AttendanceRowResult(
        employee_id=member.employee_id,
        display_name=member.display_name,
        linked=linked,
        operational_day=day,
        status=row.status.value,
        planned=None if shift is None else _planned(shift),
        actual_in=_edge(actual_in),
        actual_out=_edge(actual_out),
        worked_minutes=row.worked_minutes,
        late_minutes=late,
        early_leave_minutes=early,
    )


def _planned(shift: PlannedShift) -> PlannedResult:
    return PlannedResult(
        assignment_id=shift.assignment_id,
        job_function_id=shift.job_function_id,
        start=shift.start,
        end=shift.end,
        planned_minutes=shift.planned_minutes,
    )


def _edge(edge: ClockEdge | None) -> AttendanceEdgeResult | None:
    return None if edge is None else AttendanceEdgeResult(edge.at, edge.inferred)
