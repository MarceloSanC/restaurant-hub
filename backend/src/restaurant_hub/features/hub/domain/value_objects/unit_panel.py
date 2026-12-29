"""O painel de uma unidade num período. **Desconhecido é `None`, nunca zero** (`panels.md` §2)."""

from dataclasses import dataclass
from datetime import date

from restaurant_hub.features.hub.domain.value_objects.facts import ShiftStatus
from restaurant_hub.features.hub.domain.value_objects.identifiers import EmployeeId


@dataclass(frozen=True)
class CoverageDay:
    """Vagas pedidas e preenchidas de um dia; os dois `None` no dia sem escala."""

    operational_day: date
    demanded_slots: int | None
    filled_slots: int | None


@dataclass(frozen=True)
class UsageDay:
    """Os minutos escalados de um dia, repartidos em três; os três `None` no dia sem escala.

    Attributes:
        fixed_minutes: de quem tem jornada fixa, dentro da carga.
        extra_period_minutes: de quem tem jornada fixa, em período que não conta para a carga.
        on_demand_minutes: de quem trabalha sob demanda.
    """

    operational_day: date
    fixed_minutes: int | None
    extra_period_minutes: int | None
    on_demand_minutes: int | None


@dataclass(frozen=True)
class EmployeeHours:
    """As horas de uma pessoa no período, em minutos.

    Attributes:
        on_demand: trabalha sob demanda, sem carga contratada.
        contracted_minutes: a carga semanal proporcional aos dias **com escala**; `None` para quem
            é sob demanda e quando nenhum dia tem escala.
        scheduled_minutes: o escalado; `None` quando nenhum dia tem escala.
        extra_period_minutes: a parte do escalado que não conta para a carga; idem.
        worked_minutes: o cumprido nos turnos previstos de horas conhecidas; `None` se nenhum.
        compared_minutes: o previsto **desses mesmos** turnos: é a base de `worked_minutes`.
        unknown_shifts: os turnos previstos de horas desconhecidas, fora das duas somas.
        unscheduled_minutes: o trabalhado fora de escala; `None` se nada se conhece.
    """

    employee_id: EmployeeId
    display_name: str
    on_demand: bool
    contracted_minutes: int | None
    scheduled_minutes: int | None
    extra_period_minutes: int | None
    worked_minutes: int | None
    compared_minutes: int
    unknown_shifts: int
    unscheduled_minutes: int | None


@dataclass(frozen=True)
class AttendanceCount:
    """Quantas linhas do ponto estão numa situação, num dia."""

    operational_day: date
    status: ShiftStatus
    count: int


@dataclass(frozen=True)
class UnitPanel:
    """Os quatro painéis de uma unidade."""

    days_without_schedule: int
    coverage: tuple[CoverageDay, ...]
    usage: tuple[UsageDay, ...]
    hours: tuple[EmployeeHours, ...]
    attendance: tuple[AttendanceCount, ...]
