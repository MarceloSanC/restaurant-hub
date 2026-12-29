"""Schemas Pydantic de response — BC hub (ADR 8.2.0001).

**Desconhecido é `null`, nunca zero**, e o campo vem sempre. As linhas são planas e cada uma leva
`unit_id`: a Unidade Geral é a mesma resposta com mais unidades, e `units` diz quais entraram.
"""

from datetime import date, datetime

from pydantic import BaseModel

from restaurant_hub.features.hub.application.dtos.results import (
    HubOverviewResult,
    UnitOverviewResult,
)
from restaurant_hub.features.hub.domain.value_objects.facts import ShiftStatus


class HubUnitResponse(BaseModel):
    """Uma unidade que entrou na conta, e o que falta saber dela.

    `days_without_schedule` conta os dias do período sem escala. `covered_until` nulo é "não se
    sabe até quando há marcação": nada é falta. `last_sync_at` não diz nada sobre a cobertura.
    """

    unit_id: str
    name: str
    timezone: str
    days_without_schedule: int
    has_clock: bool
    covered_until: datetime | None
    last_sync_at: datetime | None

    @classmethod
    def from_result(cls, result: UnitOverviewResult) -> "HubUnitResponse":
        return cls(
            unit_id=result.unit.unit_id,
            name=result.unit.name,
            timezone=result.unit.timezone,
            days_without_schedule=result.panel.days_without_schedule,
            has_clock=result.has_clock,
            covered_until=result.covered_until,
            last_sync_at=result.last_synced_at,
        )


class HubCoverageResponse(BaseModel):
    """Vagas pedidas e preenchidas de um dia; nulas no dia sem escala."""

    operational_day: date
    unit_id: str
    demanded_slots: int | None
    filled_slots: int | None


class HubUsageResponse(BaseModel):
    """Os minutos escalados de um dia, em três partes que não se repetem; nulas sem escala.

    `extra_period_minutes` é de quem tem jornada fixa, em período que não conta para a carga;
    `on_demand_minutes`, de quem trabalha sob demanda.
    """

    operational_day: date
    unit_id: str
    fixed_minutes: int | None
    extra_period_minutes: int | None
    on_demand_minutes: int | None


class HubHoursResponse(BaseModel):
    """As horas de uma pessoa no período.

    `contracted_minutes` é a carga proporcional aos dias com escala. `worked_minutes` se compara
    com `compared_minutes`, o previsto dos mesmos turnos; `unknown_shifts` são os que ficaram fora
    dos dois. `unscheduled_minutes` é o trabalhado fora da escala, à parte.
    """

    unit_id: str
    employee_id: str
    display_name: str
    on_demand: bool
    contracted_minutes: int | None
    scheduled_minutes: int | None
    extra_period_minutes: int | None
    worked_minutes: int | None
    compared_minutes: int
    unknown_shifts: int
    unscheduled_minutes: int | None


class HubAttendanceResponse(BaseModel):
    """Quantas linhas do ponto estão numa situação, num dia; a que não tem nenhuma não vem."""

    unit_id: str
    operational_day: date
    status: ShiftStatus
    count: int


class HubOverviewResponse(BaseModel):
    """Os painéis do período. Listas por dia, por dia e unidade; `hours`, por unidade e nome."""

    first_day: date
    last_day: date
    units: list[HubUnitResponse]
    coverage: list[HubCoverageResponse]
    hours: list[HubHoursResponse]
    on_demand: list[HubUsageResponse]
    attendance: list[HubAttendanceResponse]

    @classmethod
    def from_result(cls, result: HubOverviewResult) -> "HubOverviewResponse":
        panels = [(entry.unit.unit_id, entry.panel) for entry in result.units]
        return cls(
            first_day=result.first_day,
            last_day=result.last_day,
            units=[HubUnitResponse.from_result(entry) for entry in result.units],
            coverage=sorted(
                (
                    HubCoverageResponse(
                        operational_day=day.operational_day,
                        unit_id=unit_id,
                        demanded_slots=day.demanded_slots,
                        filled_slots=day.filled_slots,
                    )
                    for unit_id, panel in panels
                    for day in panel.coverage
                ),
                key=lambda row: (row.operational_day, row.unit_id),
            ),
            hours=[
                HubHoursResponse(
                    unit_id=unit_id,
                    employee_id=person.employee_id,
                    display_name=person.display_name,
                    on_demand=person.on_demand,
                    contracted_minutes=person.contracted_minutes,
                    scheduled_minutes=person.scheduled_minutes,
                    extra_period_minutes=person.extra_period_minutes,
                    worked_minutes=person.worked_minutes,
                    compared_minutes=person.compared_minutes,
                    unknown_shifts=person.unknown_shifts,
                    unscheduled_minutes=person.unscheduled_minutes,
                )
                for unit_id, panel in panels
                for person in panel.hours
            ],
            on_demand=sorted(
                (
                    HubUsageResponse(
                        operational_day=day.operational_day,
                        unit_id=unit_id,
                        fixed_minutes=day.fixed_minutes,
                        extra_period_minutes=day.extra_period_minutes,
                        on_demand_minutes=day.on_demand_minutes,
                    )
                    for unit_id, panel in panels
                    for day in panel.usage
                ),
                key=lambda row: (row.operational_day, row.unit_id),
            ),
            attendance=sorted(
                (
                    HubAttendanceResponse(
                        unit_id=unit_id,
                        operational_day=entry.operational_day,
                        status=entry.status,
                        count=entry.count,
                    )
                    for unit_id, panel in panels
                    for entry in panel.attendance
                ),
                key=lambda row: (row.operational_day, row.unit_id, row.status),
            ),
        )
