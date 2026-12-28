"""Value object PlannedShift — uma alocação da escala, como o ponto a recebe.

Tipo próprio do BC: timeclock não importa scheduling. Os horários são o relógio da unidade
(ingênuos), como na escala; quem os leva a instante é a conciliação, com o fuso da unidade.
"""

from dataclasses import dataclass
from datetime import date, datetime

from restaurant_hub.features.timeclock.domain.exceptions.errors import (
    InvalidIdentifierError,
    InvalidPlannedShiftError,
)
from restaurant_hub.features.timeclock.domain.value_objects.identifiers import (
    AssignmentId,
    EmployeeId,
    JobFunctionId,
)


@dataclass(frozen=True)
class PlannedShift:
    """Turno previsto de um funcionário.

    Attributes:
        assignment_id: a alocação da escala.
        employee_id: o registro alocado.
        job_function_id: a função da vaga.
        operational_day: o dia operacional que a escala deu ao turno.
        start: início, relógio da unidade, minuto inteiro.
        end: fim, idem; depois do início.
        break_minutes: intervalo declarado, `>= 0`.
        planned_minutes: horas previstas, prontas da escala; timeclock não recalcula.
    """

    assignment_id: AssignmentId
    employee_id: EmployeeId
    job_function_id: JobFunctionId
    operational_day: date
    start: datetime
    end: datetime
    break_minutes: int
    planned_minutes: int

    def __post_init__(self) -> None:
        named = {
            "alocação": self.assignment_id,
            "funcionário": self.employee_id,
            "função": self.job_function_id,
        }
        for name, value in named.items():
            if not value.strip():
                raise InvalidIdentifierError(name)
        for instant in (self.start, self.end):
            # Com fuso antes de comparar: ingênuo contra ciente levantaria TypeError.
            if instant.tzinfo is not None:
                raise InvalidPlannedShiftError("horários são o relógio da unidade, sem fuso")
            if instant.second != 0 or instant.microsecond != 0:
                raise InvalidPlannedShiftError("horários devem ser de minuto inteiro")
        if self.start >= self.end:
            raise InvalidPlannedShiftError("início deve anteceder o fim")
        if self.break_minutes < 0 or self.planned_minutes < 0:
            raise InvalidPlannedShiftError("minutos não podem ser negativos")
