"""Fachada de leitura de scheduling — o único módulo de scheduling que outro BC pode importar.

A forma da `StaffReadFacade` (ADR 3.5.0001, ADR 4.4.0004): entra e sai primitivo, **não
autoriza** (quem consome já autorizou com a permissão dele), não traduz exceção e nunca cruza
unidade nem restaurante.

O primeiro consumidor é timeclock (ADR 7.4.0002), e só sai o que a comparação do previsto com o
realizado usa (`shift-scheduling.md` §3.10.3): os turnos alocados, com as horas já calculadas
aqui, e o horário de corte de cada dia. Demanda, vaga aberta, marca de exceção, trilha e
versão ficam de fora. A escala lida é a **vigente**: salvar é publicar (ADR 4.1.0001).

O segundo é o hub (Stage 8.1, ADR 8.1.0001), por um método próprio, `list_staffed_days`: ele mede
cobertura, então recebe as vagas de cada dia com quem as ocupa. O ponto segue sem ver demanda.
"""

from dataclasses import dataclass
from datetime import date, datetime, time

from restaurant_hub.features.scheduling.application.ports.out.schedule_config_repository import (
    ScheduleConfigRepository,
)
from restaurant_hub.features.scheduling.application.ports.out.schedule_repository import (
    ScheduleRepository,
)
from restaurant_hub.features.scheduling.application.use_cases._inputs import settings_of
from restaurant_hub.features.scheduling.domain.entities.schedule import Schedule
from restaurant_hub.features.scheduling.domain.value_objects.identifiers import TenantId, UnitId


@dataclass(frozen=True)
class PlannedAssignment:
    """Uma alocação da escala vigente, em primitivos.

    Attributes:
        assignment_id: a alocação.
        employee_id: o registro alocado, ativo ou não: quem consome reconcilia com staff.
        job_function_id: a função da vaga.
        operational_day: o dia operacional da faixa, pelo corte da própria escala.
        start: início, relógio da unidade, sem fuso.
        end: fim, idem.
        break_minutes: o intervalo efetivo da alocação.
        planned_minutes: as horas da alocação, em minutos, já sem o intervalo.
    """

    assignment_id: str
    employee_id: str
    job_function_id: str
    operational_day: date
    start: datetime
    end: datetime
    break_minutes: int
    planned_minutes: int


@dataclass(frozen=True)
class PlannedDays:
    """O previsto de um intervalo de dias numa unidade.

    Attributes:
        assignments: as alocações cujo dia operacional está no intervalo, por início.
        cutoff_by_day: o corte fotografado, para cada dia do intervalo que tem escala.
        current_cutoff: o corte da configuração atual, para o dia sem escala.
    """

    assignments: tuple[PlannedAssignment, ...]
    cutoff_by_day: dict[date, time]
    current_cutoff: time


@dataclass(frozen=True)
class StaffedAssignment:
    """Quem ocupa uma vaga, e por quanto tempo.

    Attributes:
        employee_id: o registro alocado, ativo ou não: quem consome reconcilia com staff.
        planned_minutes: as horas da alocação, em minutos, já sem o intervalo.
        counts_toward_workload: falso no período extra, que não conta para a carga contratada.
    """

    employee_id: str
    planned_minutes: int
    counts_toward_workload: bool


@dataclass(frozen=True)
class StaffedDemand:
    """As vagas de uma função numa faixa: quantas se pediram e quem está nelas."""

    operational_day: date
    quantity: int
    assignments: tuple[StaffedAssignment, ...]


@dataclass(frozen=True)
class StaffedDays:
    """As vagas de um intervalo de dias numa unidade.

    Attributes:
        scheduled_days: os dias do intervalo cobertos por uma escala, em ordem. Dia fora daqui é
            dia **sem escala**, e não dia sem vaga.
        demands: as vagas dos dias do intervalo, sem ordem prometida.
    """

    scheduled_days: tuple[date, ...]
    demands: tuple[StaffedDemand, ...]


class ScheduleReadFacade:
    """As leituras de scheduling que outro BC pode fazer, sem autorizar."""

    def __init__(self, schedules: ScheduleRepository, config: ScheduleConfigRepository) -> None:
        self._schedules = schedules
        self._config = config

    def list_planned_days(
        self, tenant_id: str, unit_id: str, first_day: date, last_day: date
    ) -> PlannedDays:
        """O previsto de `first_day` a `last_day`, inclusive, na escala vigente."""
        schedules = self._schedules.list_in_range(
            TenantId(tenant_id), UnitId(unit_id), first_day, last_day
        )
        found = [
            assignment
            for schedule in schedules
            for assignment in _assignments(schedule)
            if first_day <= assignment.operational_day <= last_day
        ]
        return PlannedDays(
            assignments=tuple(sorted(found, key=lambda a: (a.start, a.end, a.assignment_id))),
            cutoff_by_day={
                day: schedule.calendar.day_cutoff.at
                for schedule in schedules
                for day in schedule.period.operational_days
                if first_day <= day <= last_day
            },
            current_cutoff=settings_of(self._config, TenantId(tenant_id)).calendar.day_cutoff.at,
        )

    def list_staffed_days(
        self, tenant_id: str, unit_id: str, first_day: date, last_day: date
    ) -> StaffedDays:
        """As vagas de `first_day` a `last_day`, inclusive, na escala vigente."""
        schedules = self._schedules.list_in_range(
            TenantId(tenant_id), UnitId(unit_id), first_day, last_day
        )
        return StaffedDays(
            scheduled_days=tuple(
                sorted(
                    day
                    for schedule in schedules
                    for day in schedule.period.operational_days
                    if first_day <= day <= last_day
                )
            ),
            demands=tuple(
                demand
                for schedule in schedules
                for demand in _staffed_demands(schedule)
                if first_day <= demand.operational_day <= last_day
            ),
        )


def _staffed_demands(schedule: Schedule) -> list[StaffedDemand]:
    return [
        StaffedDemand(
            operational_day=schedule.operational_day_of(band),
            quantity=demand.quantity.value,
            assignments=tuple(
                StaffedAssignment(
                    employee_id=str(assignment.employee_id),
                    planned_minutes=band.time_range.worked_minutes(
                        band.effective_break_of(assignment)
                    ),
                    counts_toward_workload=assignment.counts_toward_workload,
                )
                for assignment in demand.assignments
            ),
        )
        for band in schedule.bands
        for demand in band.demands
    ]


def _assignments(schedule: Schedule) -> list[PlannedAssignment]:
    return [
        PlannedAssignment(
            assignment_id=str(assignment.id),
            employee_id=str(assignment.employee_id),
            job_function_id=str(demand.job_function_id),
            operational_day=schedule.operational_day_of(band),
            start=band.time_range.start,
            end=band.time_range.end,
            break_minutes=band.effective_break_of(assignment),
            planned_minutes=band.time_range.worked_minutes(band.effective_break_of(assignment)),
        )
        for band in schedule.bands
        for demand in band.demands
        for assignment in demand.assignments
    ]
