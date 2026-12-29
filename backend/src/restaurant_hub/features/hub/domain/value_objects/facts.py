"""O que o hub lê de cada vizinho, já no vocabulário dele: a unidade, as vagas, a equipe e o ponto.

São leituras de um instante, sem regra própria. A conta é de `services/unit_panel.py`.
"""

from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from enum import StrEnum

from restaurant_hub.features.hub.domain.value_objects.identifiers import EmployeeId, UnitId


@dataclass(frozen=True)
class UnitRef:
    """Uma unidade que entrou no painel; `timezone` é a chave IANA em que ela conta os dias."""

    unit_id: UnitId
    name: str
    timezone: str


@dataclass(frozen=True)
class SlotAssignment:
    """Quem ocupa uma vaga; `counts_toward_workload` é falso no período extra."""

    employee_id: EmployeeId
    planned_minutes: int
    counts_toward_workload: bool


@dataclass(frozen=True)
class DemandedSlots:
    """As vagas de uma função numa faixa: quantas se pediram e quem está nelas."""

    operational_day: date
    quantity: int
    assignments: tuple[SlotAssignment, ...]


@dataclass(frozen=True)
class UnitStaffing:
    """As vagas do período; dia fora de `scheduled_days` é dia **sem escala**, não sem vaga."""

    scheduled_days: frozenset[date]
    demands: tuple[DemandedSlots, ...]


@dataclass(frozen=True)
class TeamMember:
    """Um registro ativo; `weekly_hours` é `None` em quem trabalha sob demanda (o "extra")."""

    employee_id: EmployeeId
    display_name: str
    weekly_hours: Decimal | None


class ShiftStatus(StrEnum):
    """As situações do ponto (`attendance.md` §5.1), pelo mesmo valor; um teste a trava."""

    PENDING = "pending"
    ABSENT = "absent"
    INCOMPLETE = "incomplete"
    LATE = "late"
    EARLY_LEAVE = "early_leave"
    ON_TIME = "on_time"
    UNSCHEDULED = "unscheduled"


@dataclass(frozen=True)
class AttendanceFact:
    """Um turno conciliado, ou o trabalho fora de escala de um dia.

    Attributes:
        status: a situação.
        planned_minutes: `None` no trabalho fora de escala.
        worked_minutes: `None` quando desconhecido; zero só na falta.
    """

    employee_id: EmployeeId
    operational_day: date
    status: ShiftStatus
    planned_minutes: int | None
    worked_minutes: int | None


@dataclass(frozen=True)
class UnitAttendance:
    """O ponto do período; `covered_until` é `None` quando não se sabe até quando há marcação."""

    facts: tuple[AttendanceFact, ...]
    has_clock: bool
    covered_until: datetime | None
    last_synced_at: datetime | None
