"""Conciliação — previsto contra realizado de um funcionário (`attendance.md` §5).

Função pura: mesma entrada, mesmo relatório. Não lê relógio (o "até quando se sabe" chega em
`covered_until`), não grava nada e não conhece a fonte das marcações.
"""

from bisect import bisect_left
from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime, tzinfo

from restaurant_hub.features.timeclock.domain.exceptions.errors import (
    InvalidReconciliationInputError,
)
from restaurant_hub.features.timeclock.domain.services.day_windows import DayWindow, windows
from restaurant_hub.features.timeclock.domain.services.instants import (
    ShiftSpan,
    minutes_between,
    to_wall_clock,
)
from restaurant_hub.features.timeclock.domain.services.pairing import (
    BlockReading,
    Period,
    drop_repeated,
    form_blocks,
    pair,
    read_blocks,
    share_between_shifts,
)
from restaurant_hub.features.timeclock.domain.value_objects.attendance import (
    AttendanceReport,
    AttendanceStatus,
    ClockEdge,
    ShiftAttendance,
    UnscheduledWork,
)
from restaurant_hub.features.timeclock.domain.value_objects.day_cutoffs import DayCutoffs
from restaurant_hub.features.timeclock.domain.value_objects.identifiers import EmployeeId
from restaurant_hub.features.timeclock.domain.value_objects.planned_shift import PlannedShift
from restaurant_hub.features.timeclock.domain.value_objects.tolerance_config import (
    ToleranceConfig,
)


@dataclass(frozen=True)
class ReconciliationInput:
    """O que a conciliação recebe, de **um** funcionário numa unidade.

    Attributes:
        employee_id: o registro.
        first_day: primeiro dia operacional do relatório.
        last_day: último, inclusivo.
        shifts: os turnos previstos dele, com **um dia a mais de cada lado**: o turno vizinho
            decide a janela do dia da ponta.
        punches: as marcações **efetivas**, instantes com fuso, com dois dias a mais de cada
            lado. As que não caem em nenhum dia pedido são ignoradas. Um ajuste futuro muda só
            quem monta esta lista (`attendance.md` §6).
        cutoffs: o corte de cada dia.
        zone: o fuso da unidade.
        tolerances: as tolerâncias do restaurante.
        covered_until: até quando as marcações já chegaram; `None` = nunca sincronizado.
    """

    employee_id: EmployeeId
    first_day: date
    last_day: date
    shifts: tuple[PlannedShift, ...]
    punches: tuple[datetime, ...]
    cutoffs: DayCutoffs
    zone: tzinfo
    tolerances: ToleranceConfig
    covered_until: datetime | None

    def __post_init__(self) -> None:
        if self.first_day > self.last_day:
            raise InvalidReconciliationInputError("o primeiro dia vem depois do último")
        if any(shift.employee_id != self.employee_id for shift in self.shifts):
            raise InvalidReconciliationInputError("turno previsto de outro funcionário")
        if len({shift.assignment_id for shift in self.shifts}) != len(self.shifts):
            raise InvalidReconciliationInputError("turno previsto repetido")
        if any(punch.utcoffset() is None for punch in self.punches):
            raise InvalidReconciliationInputError("marcação sem fuso")
        if self.covered_until is not None and self.covered_until.utcoffset() is None:
            raise InvalidReconciliationInputError("cobertura sem fuso")


def reconcile(request: ReconciliationInput) -> AttendanceReport:
    """O previsto contra realizado dos dias pedidos."""
    spans: dict[date, list[ShiftSpan]] = defaultdict(list)
    for shift in request.shifts:
        spans[shift.operational_day].append(ShiftSpan.of(shift, request.zone))
    days = windows(request.first_day, request.last_day, dict(spans), request.cutoffs, request.zone)
    blocks = [form_blocks(day.spans) for day in days]
    # Tirar as repetidas antes de separar os dias: a repetição de uma saída logo depois da
    # fronteira seria a primeira marcação, ímpar, do dia seguinte.
    punches = drop_repeated(
        (punch.astimezone(UTC) for punch in request.punches),
        [handover for group in blocks for block in group for handover in block.handovers()],
    )

    shifts: list[ShiftAttendance] = []
    unscheduled: list[UnscheduledWork] = []
    for day, group in zip(days, blocks, strict=True):
        # Estão em ordem: cada dia corta o seu trecho, em vez de percorrer as do período todo.
        inside = punches[bisect_left(punches, day.start) : bisect_left(punches, day.end)]
        if not group:
            if inside:
                unscheduled.append(_unscheduled(request, day.first_day, inside))
            continue
        extras: dict[date, list[Period]] = defaultdict(list)
        for reading in read_blocks(group, inside):
            shifts.extend(_block_rows(request, day, reading, extras))
        unscheduled.extend(
            _unscheduled(request, extra_day, [edge for p in periods for edge in (p.start, p.end)])
            for extra_day, periods in extras.items()
        )
    return AttendanceReport(
        shifts=tuple(row for row in shifts if _asked(request, row.shift.operational_day)),
        unscheduled=tuple(
            sorted(
                (row for row in unscheduled if _asked(request, row.operational_day)),
                key=lambda row: row.operational_day,
            )
        ),
    )


def _asked(request: ReconciliationInput, day: date) -> bool:
    return request.first_day <= day <= request.last_day


def _covered(request: ReconciliationInput, instant: datetime) -> bool:
    """Se as marcações até `instant` já chegaram."""
    return request.covered_until is not None and request.covered_until >= instant


def _block_rows(
    request: ReconciliationInput,
    day: DayWindow,
    reading: BlockReading,
    extras: dict[date, list[Period]],
) -> list[ShiftAttendance]:
    """As linhas de um bloco. O período que não encosta nele vai para `extras`."""
    if reading.periods is None:
        return _odd_rows(request, day, reading)
    block = reading.block
    worked: list[Period] = []
    for period in reading.periods:
        if period.end <= block.start:
            extras[block.spans[0].shift.operational_day].append(period)
        elif period.start >= block.end:
            extras[block.spans[-1].shift.operational_day].append(period)
        else:
            worked.append(period)

    shares = share_between_shifts(worked, block)
    present = [position for position, share in enumerate(shares) if share]
    rows: list[ShiftAttendance] = []
    for position, (span, share) in enumerate(zip(block.spans, shares, strict=True)):
        if not _covered(request, span.end):
            entry = _edge(request, share[0].start, share[0].start_inferred) if share else None
            rows.append(ShiftAttendance(span.shift, AttendanceStatus.PENDING, actual_in=entry))
        elif not share:
            rows.append(ShiftAttendance(span.shift, AttendanceStatus.ABSENT, worked_minutes=0))
        else:
            rows.append(
                _present_row(
                    request,
                    span,
                    share,
                    arrives=position == present[0],
                    leaves=position == present[-1],
                )
            )
    return rows


def _present_row(
    request: ReconciliationInput,
    span: ShiftSpan,
    share: Sequence[Period],
    *,
    arrives: bool,
    leaves: bool,
) -> ShiftAttendance:
    """Turno com presença. Só o primeiro do bloco atrasa, e só do último se sai antes."""
    first, last = share[0], share[-1]
    late = max(0, minutes_between(span.start, first.start)) if arrives else 0
    early = max(0, minutes_between(last.end, span.end)) if leaves else 0
    worked = sum(period.minutes for period in share)
    if len(share) == 1:
        # Sem pausa batida, vale o intervalo declarado (CLT art. 74, § 2º, pré-assinalação).
        worked = max(0, worked - span.shift.break_minutes)
    if late > request.tolerances.late_minutes:
        status = AttendanceStatus.LATE
    elif early > request.tolerances.early_leave_minutes:
        status = AttendanceStatus.EARLY_LEAVE
    else:
        status = AttendanceStatus.ON_TIME
    return ShiftAttendance(
        shift=span.shift,
        status=status,
        actual_in=_edge(request, first.start, first.start_inferred),
        actual_out=_edge(request, last.end, last.end_inferred),
        worked_minutes=worked,
        late_minutes=late,
        early_leave_minutes=early,
    )


def _odd_rows(
    request: ReconciliationInput, day: DayWindow, reading: BlockReading
) -> list[ShiftAttendance]:
    """Marcação ímpar: horas desconhecidas, sem adivinhar a que falta (`attendance.md` §4.3).

    A entrada aparece no primeiro turno do bloco e a saída no último. Enquanto a janela do dia
    não termina, a que falta ainda pode chegar, e a última marcação não é dita saída.
    """
    spans, punches = reading.block.spans, reading.punches
    alone = len(punches) == 1
    entry = None if alone and not reading.block.is_entry(punches[0]) else punches[0]
    leaving = None if alone and entry is not None else punches[-1]
    settled = _covered(request, day.end)
    rows: list[ShiftAttendance] = []
    for position, span in enumerate(spans):
        rows.append(
            ShiftAttendance(
                shift=span.shift,
                status=AttendanceStatus.INCOMPLETE if settled else AttendanceStatus.PENDING,
                actual_in=_edge(request, entry) if entry and position == 0 else None,
                actual_out=(
                    _edge(request, leaving)
                    if leaving and settled and position == len(spans) - 1
                    else None
                ),
            )
        )
    return rows


def _unscheduled(
    request: ReconciliationInput, day: date, punches: Sequence[datetime]
) -> UnscheduledWork:
    """Uma linha para o dia, com a soma dos pares; ímpar deixa as horas desconhecidas."""
    periods = pair(punches)
    return UnscheduledWork(
        employee_id=request.employee_id,
        operational_day=day,
        first_in=to_wall_clock(punches[0], request.zone),
        last_out=to_wall_clock(punches[-1], request.zone) if len(punches) > 1 else None,
        worked_minutes=None if periods is None else sum(period.minutes for period in periods),
    )


def _edge(request: ReconciliationInput, instant: datetime, inferred: bool = False) -> ClockEdge:
    return ClockEdge(at=to_wall_clock(instant, request.zone), inferred=inferred)
