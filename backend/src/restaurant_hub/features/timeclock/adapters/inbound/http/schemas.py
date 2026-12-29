"""Schemas Pydantic de request e response — BC timeclock (ADR 7.5.0001).

**Desconhecido é `null`, nunca zero nem falta**: `covered_until` nulo quer dizer que não se sabe
até quando as marcações chegaram, e `worked_minutes` nulo, que não se sabe quanto a pessoa
trabalhou. Os campos vêm sempre, mesmo nulos.

Horário de turno e de batida sai no relógio da unidade, sem fuso, como na escala; `covered_until`
e `last_sync_at` são instantes, com fuso. **Nenhum campo traz CPF**: `person_ref` é um código
opaco, e nome e matrícula chegam limpos do adapter.

Os requests recusam campo desconhecido, para que um nome errado não vire ausência silenciosa.
"""

from collections import Counter
from datetime import date, datetime

from pydantic import BaseModel, ConfigDict, Field, StrictBool, StrictInt

from restaurant_hub.features.timeclock.application.dtos.results import (
    AttendanceResult,
    AttendanceRowResult,
    ClockPeopleResult,
    ClockPersonResult,
    ClockSourceResult,
    SyncResult,
    ToleranceResult,
)
from restaurant_hub.features.timeclock.application.ports.out.time_record_source import (
    LineIssueReason,
)
from restaurant_hub.features.timeclock.domain.value_objects.attendance import AttendanceStatus
from restaurant_hub.shared.application.input_limits import MAX_ID_LENGTH


class _Request(BaseModel):
    model_config = ConfigDict(extra="forbid")


class SyncTimeRecordsRequest(_Request):
    """Qual relógio da unidade ler; os da unidade vêm em `sources`, no relatório."""

    source_id: str = Field(max_length=MAX_ID_LENGTH)


class LinkClockPersonRequest(_Request):
    """Quem, no relógio, é o funcionário do path.

    `before_first_punch` aceita quem ainda não marcou o ponto na unidade; só o dono.
    """

    person_ref: str = Field(max_length=MAX_ID_LENGTH)
    before_first_punch: StrictBool = False


class TimeclockSettingsRequest(_Request):
    """As duas tolerâncias, de 0 a 120 minutos."""

    late_tolerance_minutes: StrictInt
    early_leave_tolerance_minutes: StrictInt


class TimeclockSettingsResponse(BaseModel):
    """As tolerâncias do restaurante, em minutos."""

    late_tolerance_minutes: int
    early_leave_tolerance_minutes: int

    @classmethod
    def from_result(cls, result: ToleranceResult) -> "TimeclockSettingsResponse":
        """Result → resposta."""
        return cls(
            late_tolerance_minutes=result.late_minutes,
            early_leave_tolerance_minutes=result.early_leave_minutes,
        )


class LineIssueCountResponse(BaseModel):
    """Quantas linhas do relógio tiveram aquele problema."""

    reason: LineIssueReason
    count: int


class SyncResponse(BaseModel):
    """O que uma página de leitura trouxe; com `has_more`, chame de novo."""

    source_id: str
    imported_records: int
    conflicts: int
    issues: list[LineIssueCountResponse]
    has_more: bool
    covered_until: datetime | None
    last_sync_at: datetime

    @classmethod
    def from_result(cls, result: SyncResult) -> "SyncResponse":
        """Result → resposta."""
        reasons = Counter(issue.reason for issue in result.issues)
        return cls(
            source_id=result.source_id,
            imported_records=result.imported,
            conflicts=result.conflicts,
            issues=[
                LineIssueCountResponse(reason=LineIssueReason(reason), count=count)
                for reason, count in sorted(reasons.items())
            ],
            has_more=result.has_more,
            covered_until=result.covered_until,
            last_sync_at=result.last_synced_at,
        )


class ClockPersonResponse(BaseModel):
    """Uma pessoa do relógio; `name` nulo quando ele não a conhece mais."""

    person_ref: str
    name: str | None
    registration: str | None
    employee_id: str | None
    has_punched: bool

    @classmethod
    def from_result(cls, result: ClockPersonResult) -> "ClockPersonResponse":
        """Result → resposta."""
        return cls(
            person_ref=result.person_ref,
            name=result.name,
            registration=result.registration,
            employee_id=result.employee_id,
            has_punched=result.has_punched,
        )


class ClockPeopleResponse(BaseModel):
    """As pessoas, e quantas estão no relógio sem documento e não têm como ser ligadas."""

    people: list[ClockPersonResponse]
    without_document: int

    @classmethod
    def from_result(cls, result: ClockPeopleResult) -> "ClockPeopleResponse":
        """Result → resposta."""
        return cls(
            people=[ClockPersonResponse.from_result(person) for person in result.people],
            without_document=result.without_document,
        )


class ClockSourceResponse(BaseModel):
    """Um relógio da unidade; os dois instantes são nulos se nunca foi sincronizado."""

    source_id: str
    name: str
    last_sync_at: datetime | None
    covered_until: datetime | None

    @classmethod
    def from_result(cls, result: ClockSourceResult) -> "ClockSourceResponse":
        """Result → resposta."""
        return cls(
            source_id=result.source_id,
            name=result.name,
            last_sync_at=result.last_synced_at,
            covered_until=result.covered_until,
        )


class UnidentifiedResponse(BaseModel):
    """As marcações do período que não são de ninguém do cadastro."""

    people: int
    punches: int


class AttendanceRowResponse(BaseModel):
    """Um turno previsto, ou o trabalho fora de escala de uma pessoa num dia.

    `planned_*`, `assignment_id` e `job_function_id` são do turno: em `unscheduled` não há
    previsto, e `planned_minutes` é zero. `*_inferred` diz que não houve batida naquele horário.
    """

    assignment_id: str | None
    job_function_id: str | None
    employee_id: str
    display_name: str
    linked: bool
    operational_day: date
    status: AttendanceStatus
    planned_start: datetime | None
    planned_end: datetime | None
    planned_minutes: int
    actual_in: datetime | None
    actual_in_inferred: bool
    actual_out: datetime | None
    actual_out_inferred: bool
    worked_minutes: int | None
    late_minutes: int | None
    early_leave_minutes: int | None

    @classmethod
    def from_result(cls, result: AttendanceRowResult) -> "AttendanceRowResponse":
        """Result → resposta."""
        planned, actual_in, actual_out = result.planned, result.actual_in, result.actual_out
        return cls(
            assignment_id=planned.assignment_id if planned else None,
            job_function_id=planned.job_function_id if planned else None,
            employee_id=result.employee_id,
            display_name=result.display_name,
            linked=result.linked,
            operational_day=result.operational_day,
            status=AttendanceStatus(result.status),
            planned_start=planned.start if planned else None,
            planned_end=planned.end if planned else None,
            planned_minutes=planned.planned_minutes if planned else 0,
            actual_in=actual_in.at if actual_in else None,
            actual_in_inferred=actual_in is not None and actual_in.inferred,
            actual_out=actual_out.at if actual_out else None,
            actual_out_inferred=actual_out is not None and actual_out.inferred,
            worked_minutes=result.worked_minutes,
            late_minutes=result.late_minutes,
            early_leave_minutes=result.early_leave_minutes,
        )


class AttendanceResponse(BaseModel):
    """O previsto contra o realizado da unidade.

    `covered_until` nulo é "não se sabe": nenhuma linha é falta. `last_sync_at` é a leitura mais
    recente entre os relógios, e nulo se nenhum foi lido; não diz nada sobre a cobertura.
    """

    first_day: date
    last_day: date
    covered_until: datetime | None
    last_sync_at: datetime | None
    tolerances: TimeclockSettingsResponse
    sources: list[ClockSourceResponse]
    unidentified: UnidentifiedResponse
    rows: list[AttendanceRowResponse]

    @classmethod
    def from_result(
        cls, result: AttendanceResult, *, first_day: date, last_day: date
    ) -> "AttendanceResponse":
        """Result → resposta, com o período pedido."""
        return cls(
            first_day=first_day,
            last_day=last_day,
            covered_until=result.covered_until,
            last_sync_at=max(
                (s.last_synced_at for s in result.sources if s.last_synced_at is not None),
                default=None,
            ),
            tolerances=TimeclockSettingsResponse.from_result(result.tolerances),
            sources=[ClockSourceResponse.from_result(source) for source in result.sources],
            unidentified=UnidentifiedResponse(
                people=result.unidentified.people, punches=result.unidentified.punches
            ),
            rows=[AttendanceRowResponse.from_result(row) for row in result.rows],
        )
