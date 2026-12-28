"""Value objects do resultado da conciliação — situação, turno conciliado e fora de escala.

Resultado é **leitura**: nada disto é gravado (`attendance.md` §5.3). Os horários saem no relógio
da unidade, ingênuos, prontos para a tela.
"""

from dataclasses import dataclass
from datetime import date, datetime
from enum import StrEnum

from restaurant_hub.features.timeclock.domain.value_objects.identifiers import EmployeeId
from restaurant_hub.features.timeclock.domain.value_objects.planned_shift import PlannedShift


class AttendanceStatus(StrEnum):
    """As sete situações; as seis primeiras na ordem em que são avaliadas."""

    PENDING = "pending"
    ABSENT = "absent"
    INCOMPLETE = "incomplete"
    LATE = "late"
    EARLY_LEAVE = "early_leave"
    ON_TIME = "on_time"
    UNSCHEDULED = "unscheduled"


@dataclass(frozen=True)
class ClockEdge:
    """Uma borda do trabalho realizado.

    Attributes:
        at: horário, relógio da unidade.
        inferred: verdadeiro quando não há marcação ali: é a divisão entre turnos.
    """

    at: datetime
    inferred: bool = False


@dataclass(frozen=True)
class ShiftAttendance:
    """Previsto contra realizado de um turno.

    Attributes:
        shift: o turno previsto.
        status: a situação; nunca `UNSCHEDULED`.
        actual_in: a entrada, se conhecida.
        actual_out: a saída, se conhecida.
        worked_minutes: horas realizadas; zero na falta, `None` quando **desconhecidas**.
        late_minutes: atraso desde o primeiro minuto, sem tolerância; `None` sem jornada fechada.
        early_leave_minutes: saída antecipada, idem.
    """

    shift: PlannedShift
    status: AttendanceStatus
    actual_in: ClockEdge | None = None
    actual_out: ClockEdge | None = None
    worked_minutes: int | None = None
    late_minutes: int | None = None
    early_leave_minutes: int | None = None


@dataclass(frozen=True)
class UnscheduledWork:
    """Trabalho fora de escala: uma linha por pessoa e dia operacional.

    Attributes:
        employee_id: o registro.
        operational_day: o dia.
        first_in: a primeira marcação.
        last_out: a última; `None` se só houve uma.
        worked_minutes: a soma dos períodos; `None` com marcação ímpar.
    """

    employee_id: EmployeeId
    operational_day: date
    first_in: datetime
    last_out: datetime | None
    worked_minutes: int | None

    @property
    def status(self) -> AttendanceStatus:
        """Sempre `UNSCHEDULED`: dá às duas formas de linha o mesmo campo."""
        return AttendanceStatus.UNSCHEDULED


@dataclass(frozen=True)
class AttendanceReport:
    """O relatório de um funcionário no intervalo de dias pedido.

    Attributes:
        shifts: uma linha por turno previsto, em ordem de início.
        unscheduled: no máximo uma linha por dia, em ordem.
    """

    shifts: tuple[ShiftAttendance, ...]
    unscheduled: tuple[UnscheduledWork, ...]
