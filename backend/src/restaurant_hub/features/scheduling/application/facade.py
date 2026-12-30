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

O pedido do hub passa pelos dois métodos, o do hub e o do ponto. Dentro de `single_reading` a escala
sai do banco uma vez só, e nenhum dos dois módulos sabe do outro (issue #453).

O terceiro é staff (issue #194, ADR 0.0.0043), por uma fachada à parte, a `ScheduleUsageFacade`:
ele só pergunta se o registro ou a função está em uso, e não vê escala nenhuma. Ela não lê staff, e
por isso a montagem a cria antes dos dois módulos.
"""

from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from datetime import date, datetime, time

from restaurant_hub.features.scheduling.application.ports.out.schedule_config_repository import (
    ScheduleConfigRepository,
)
from restaurant_hub.features.scheduling.application.ports.out.schedule_repository import (
    ScheduledDays,
    ScheduleRepository,
    only_days,
)
from restaurant_hub.features.scheduling.application.use_cases._inputs import settings_of
from restaurant_hub.features.scheduling.domain.value_objects.identifiers import (
    EmployeeId,
    JobFunctionId,
    TenantId,
    UnitId,
)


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


class _SingleReading:
    """A última leitura feita dentro de um `single_reading`, e o que dá para tirar dela."""

    def __init__(self, schedules: ScheduleRepository) -> None:
        self.schedules = schedules
        self._address: tuple[TenantId, UnitId] | None = None
        self._first_day = self._last_day = date.min
        self._days: tuple[ScheduledDays, ...] = ()

    def list_days(
        self, tenant_id: TenantId, unit_id: UnitId, first_day: date, last_day: date
    ) -> tuple[ScheduledDays, ...]:
        address = (tenant_id, unit_id)
        if address != self._address or first_day < self._first_day or last_day > self._last_day:
            self._days = self.schedules.list_days(tenant_id, unit_id, first_day, last_day)
            self._address, self._first_day, self._last_day = address, first_day, last_day
            return self._days
        return tuple(
            only_days(schedule, first_day, last_day)
            for schedule in self._days
            if schedule.period.first_day <= last_day and schedule.period.last_day >= first_day
        )


# A leitura aberta neste contexto de execução, `None` fora de `single_reading`. `ContextVar` e não
# atributo: a fachada é uma só para todos os pedidos, e cada um roda no próprio contexto.
_open_reading: ContextVar[_SingleReading | None] = ContextVar("leitura_unica_da_escala")


class ScheduleReadFacade:
    """As leituras de scheduling que outro BC pode fazer, sem autorizar."""

    def __init__(self, schedules: ScheduleRepository, config: ScheduleConfigRepository) -> None:
        self._schedules = schedules
        self._config = config

    @contextmanager
    def single_reading(self) -> Iterator[None]:
        """Dentro do `with`, o que já foi lido de uma unidade serve ao pedido menor dela.

        Vale para toda fachada sobre o mesmo repositório, só neste contexto de execução, e acaba com
        o `with`: nada passa de um pedido para outro. Peça o intervalo maior primeiro. Escrita feita
        aqui dentro não aparece na leitura já guardada.
        """
        token = _open_reading.set(_SingleReading(self._schedules))
        try:
            yield
        finally:
            _open_reading.reset(token)

    def _list_days(
        self, tenant_id: str, unit_id: str, first_day: date, last_day: date
    ) -> tuple[ScheduledDays, ...]:
        reading = _open_reading.get(None)
        # Fachada sobre outro repositório (um teste, um script) não entra na leitura de ninguém.
        if reading is None or reading.schedules is not self._schedules:
            return self._schedules.list_days(
                TenantId(tenant_id), UnitId(unit_id), first_day, last_day
            )
        return reading.list_days(TenantId(tenant_id), UnitId(unit_id), first_day, last_day)

    def list_planned_days(
        self, tenant_id: str, unit_id: str, first_day: date, last_day: date
    ) -> PlannedDays:
        """O previsto de `first_day` a `last_day`, inclusive, na escala vigente."""
        schedules = self._list_days(tenant_id, unit_id, first_day, last_day)
        found = [assignment for schedule in schedules for assignment in _assignments(schedule)]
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
        schedules = self._list_days(tenant_id, unit_id, first_day, last_day)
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
                demand for schedule in schedules for demand in _staffed_demands(schedule)
            ),
        )


class ScheduleUsageFacade:
    """Se a escala ainda cita um registro ou uma função, para quem quer apagá-los."""

    def __init__(self, schedules: ScheduleRepository) -> None:
        self._schedules = schedules

    def is_employee_scheduled(self, tenant_id: str, unit_id: str, employee_id: str) -> bool:
        """Se o registro está alocado em alguma escala da unidade, de qualquer data."""
        return self._schedules.exists_by_employee(
            TenantId(tenant_id), UnitId(unit_id), EmployeeId(employee_id)
        )

    def is_job_function_demanded(self, tenant_id: str, job_function_id: str) -> bool:
        """Se alguma escala do restaurante, em qualquer unidade e data, pede a função."""
        return self._schedules.exists_by_job_function(
            TenantId(tenant_id), JobFunctionId(job_function_id)
        )


def _staffed_demands(schedule: ScheduledDays) -> list[StaffedDemand]:
    return [
        StaffedDemand(
            operational_day=schedule.calendar.operational_day_of(band.time_range.start),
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


def _assignments(schedule: ScheduledDays) -> list[PlannedAssignment]:
    return [
        PlannedAssignment(
            assignment_id=str(assignment.id),
            employee_id=str(assignment.employee_id),
            job_function_id=str(demand.job_function_id),
            operational_day=schedule.calendar.operational_day_of(band.time_range.start),
            start=band.time_range.start,
            end=band.time_range.end,
            break_minutes=band.effective_break_of(assignment),
            planned_minutes=band.time_range.worked_minutes(band.effective_break_of(assignment)),
        )
        for band in schedule.bands
        for demand in band.demands
        for assignment in demand.assignments
    ]
