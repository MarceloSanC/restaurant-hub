"""Schemas Pydantic de request e response, e os conversores da borda — BC scheduling.

**Pydantic vive só aqui** (LAYOUT §7; skill `fastapi-thin-adapter`). Os use cases recebem e
devolvem dataclasses de `application`; nenhum schema atravessa para dentro. **Nenhuma
entidade de domínio aparece numa resposta**: as respostas são montadas a partir dos results.

Decisões deste módulo (concept 4.5 §4.2; ADR 4.5.0003 §Decision 5):

1. **Nenhum request tem `tenant_id`, `restaurant_id` nem `user_id`.** O tenant vem do token; o
   "eu" de "minha escala" é o sujeito do token (ADR 0.0.0005; ADR 4.3.0002 §4).
2. **O lote é uma lista de operações discriminada por `op`**, uma variante por operação da 4.3,
   cada uma com `extra="forbid"` — o campo a mais numa operação é o estado inválido que a união
   existe para recusar (precedente: a errata do ADR 3.6.0003). Os requests de topo seguem
   permissivos, como os de staff. Inteiros e booleanos são **estritos**: `true` não vira `1`
   numa quantidade, nem `1.0` vira `1`.
3. **No máximo 500 operações e 500 aceites por requisição** (D-BATCH): acima disso, 422 do
   framework, antes de qualquer leitura.
4. **Instantes de parede sem offset, nos dois sentidos** (ADR 3.6.0003 §Decision 3; D-TIME):
   valor com `Z` ou offset é parseado como tz-aware e recusado pelo `TimeRange` (422), nunca
   convertido. Na saída, o `datetime` ingênuo serializa sem offset.
5. **A medida de uma violação viaja como texto decimal**, nos dois sentidos (precedente
   `weekly_hours`, ADR 3.6.0003 §Decision 2). O aceite devolve a `key` **como a recebeu**: a
   borda não reordena nem deduplica os dias (concept 4.5 §4.2).
6. **A configuração do restaurante** (Stage 4.8, ADR 4.8.0001) viaja inteira, na forma do
   contrato do frontend: `calendar` (`week_start`, `day_cutoff` em `HH:MM`) e `validation`
   (uma regra por política configurável, os limites em minutos inteiros e a direção). Os
   sub-objetos recusam campo a mais; o topo segue permissivo. `notify_on_publish` (Stage 4.6,
   ADR 4.6.0001) é booleano estrito e obrigatório no PUT, como o resto da configuração. Dia,
   corte, modo, direção e o teto dos inteiros (o do `INTEGER` do Postgres, acima do qual a
   coluna estouraria com 500) são conferidos por `to_calendar`, `to_validation` e
   `check_expected_settings_version`, com o corpo de scheduling.

**Conversão em dois tempos.** `check_operation_identifiers`/`check_acknowledgement_identifiers`
validam só identificadores e rodam **antes** de autorizar (ADR 3.6.0002); `to_operation` e
`to_acknowledgement` constroem os DTOs (instantes, quantidade, decimais, `TimeRange`) e rodam
**depois**, como a conversão texto → value object de staff. Erro aqui é erro de scheduling, com
o corpo do BC — nunca um `RequestValidationError`, que teria outro corpo.
"""

import re
from collections.abc import Iterable
from datetime import date, datetime, time
from decimal import Decimal, InvalidOperation
from enum import StrEnum
from typing import Annotated, Final, Literal

from pydantic import BaseModel, ConfigDict, Field, StrictBool, StrictInt

from restaurant_hub.features.scheduling.adapters.inbound.http.dependencies import (
    validate_creation_id,
    validate_identifier,
    validate_instant,
)
from restaurant_hub.features.scheduling.application.dtos.commands import (
    AssignEmployee,
    ChangeDemandQuantity,
    DeclareAllocationBreak,
    DeclareDemand,
    DeclareWorkloadCounting,
    DisableBand,
    EnableBand,
    RedeclareBandBreak,
    RescheduleBand,
    ScheduleOperation,
    UnassignEmployee,
    ViolationAcknowledgement,
    WithdrawDemand,
)
from restaurant_hub.features.scheduling.application.dtos.results import (
    AssignmentResult,
    AutofillPreviewResult,
    BandResult,
    CalendarResult,
    DemandResult,
    EvaluationResult,
    MyScheduleResult,
    MyShiftResult,
    ScheduleResult,
    ScheduleSummaryResult,
    SchedulingSettingsResult,
    StaffLoadResult,
)
from restaurant_hub.features.scheduling.application.errors import InvalidScheduleRequestError
from restaurant_hub.features.scheduling.domain.exceptions.errors import (
    InvalidDayCutoffError,
    InvalidValidationConfigError,
)
from restaurant_hub.features.scheduling.domain.value_objects.autofill_proposal import (
    CandidateImpediment,
    UncoveredDemand,
)
from restaurant_hub.features.scheduling.domain.value_objects.demand_quantity import (
    DemandQuantity,
)
from restaurant_hub.features.scheduling.domain.value_objects.identifiers import (
    AssignmentId,
    EmployeeId,
    JobFunctionId,
    ShiftBandId,
    ShiftDemandId,
)
from restaurant_hub.features.scheduling.domain.value_objects.operational_calendar import (
    DayCutoff,
    OperationalCalendar,
    Weekday,
)
from restaurant_hub.features.scheduling.domain.value_objects.time_range import TimeRange
from restaurant_hub.features.scheduling.domain.value_objects.validation_config import (
    EnforcementMode,
    PolicyKind,
    PolicyRule,
    ValidationConfig,
    WorkloadDirection,
)
from restaurant_hub.features.scheduling.domain.value_objects.violation import (
    Violation,
    ViolationKey,
)
from restaurant_hub.shared.application.input_limits import (
    MAX_ID_LENGTH,
    MAX_LIST_ITEMS,
    MAX_MEASURE_LENGTH,
    MAX_WORD_LENGTH,
)

MAX_BATCH: Final = 500
# O teto de uma medida de violação no aceite: 15 dígitos inteiros. Acima disso, a subtração do
# aceite (`_publish._covers`) pode estourar o contexto decimal padrão (`decimal.Overflow`) e
# responderia 500 (Checkpoint C, bloco 04–06). Casas decimais não têm teto: expoente negativo
# grande não estoura (underflow não é armadilha no contexto padrão), e o servidor emite medidas
# com tantas casas quanto a carga contratada em staff tiver — recusá-las travaria o aceite.
MAX_INTEGER_DIGITS: Final = 15
# O teto da coluna `quantity` (`INTEGER` do Postgres, -2147483648 a +2147483647 — D-QTY).
MAX_QUANTITY: Final = 2_147_483_647

_BAND, _DEMAND, _ASSIGNMENT = "faixa", "demanda", "alocação"
_EMPLOYEE, _FUNCTION = "funcionário", "função de trabalho"

_OPERATION_CONFIG: Final = ConfigDict(extra="forbid")


# Os tetos comuns do que chega em texto e em lista (ADR 0.0.0041).
RequestedId = Annotated[str, Field(max_length=MAX_ID_LENGTH)]
Word = Annotated[str, Field(max_length=MAX_WORD_LENGTH)]
MeasureText = Annotated[str, Field(max_length=MAX_MEASURE_LENGTH)]

# ---------------------------------------------------------------------------
# Requests
# ---------------------------------------------------------------------------


class CreateScheduleRequest(BaseModel):
    """S1 — criação da escala do período que começa em `first_day` (id do servidor)."""

    first_day: date


class EnableBandOperation(BaseModel):
    """Habilita a faixa `band_id` (UUID criado pelo cliente)."""

    model_config = _OPERATION_CONFIG
    op: Literal["enable_band"]
    band_id: RequestedId
    start: datetime
    end: datetime
    break_minutes: StrictInt = 0


class RescheduleBandOperation(BaseModel):
    """Move os limites da faixa."""

    model_config = _OPERATION_CONFIG
    op: Literal["reschedule_band"]
    band_id: RequestedId
    start: datetime
    end: datetime


class RedeclareBandBreakOperation(BaseModel):
    """Redeclara o intervalo da faixa."""

    model_config = _OPERATION_CONFIG
    op: Literal["redeclare_band_break"]
    band_id: RequestedId
    break_minutes: StrictInt


class DisableBandOperation(BaseModel):
    """Desabilita a faixa."""

    model_config = _OPERATION_CONFIG
    op: Literal["disable_band"]
    band_id: RequestedId


class DeclareDemandOperation(BaseModel):
    """Declara a demanda `demand_id` (UUID criado pelo cliente) de uma função na faixa."""

    model_config = _OPERATION_CONFIG
    op: Literal["declare_demand"]
    demand_id: RequestedId
    band_id: RequestedId
    job_function_id: RequestedId
    quantity: StrictInt


class ChangeDemandQuantityOperation(BaseModel):
    """Troca a quantidade-alvo da demanda."""

    model_config = _OPERATION_CONFIG
    op: Literal["change_demand_quantity"]
    demand_id: RequestedId
    quantity: StrictInt


class WithdrawDemandOperation(BaseModel):
    """Retira a demanda."""

    model_config = _OPERATION_CONFIG
    op: Literal["withdraw_demand"]
    demand_id: RequestedId


class AssignEmployeeOperation(BaseModel):
    """Aloca o registro à demanda com a alocação `assignment_id` (UUID criado pelo cliente)."""

    model_config = _OPERATION_CONFIG
    op: Literal["assign_employee"]
    assignment_id: RequestedId
    demand_id: RequestedId
    employee_id: RequestedId
    counts_toward_workload: StrictBool = True


class UnassignEmployeeOperation(BaseModel):
    """Desaloca."""

    model_config = _OPERATION_CONFIG
    op: Literal["unassign_employee"]
    assignment_id: RequestedId


class DeclareWorkloadCountingOperation(BaseModel):
    """Re-declara se as horas da alocação contam para a carga."""

    model_config = _OPERATION_CONFIG
    op: Literal["declare_workload_counting"]
    assignment_id: RequestedId
    counts: StrictBool


class DeclareAllocationBreakOperation(BaseModel):
    """Declara o intervalo próprio da alocação; `null` volta a herdar o da faixa."""

    model_config = _OPERATION_CONFIG
    op: Literal["declare_allocation_break"]
    assignment_id: RequestedId
    break_minutes: StrictInt | None


OperationPayload = Annotated[
    EnableBandOperation
    | RescheduleBandOperation
    | RedeclareBandBreakOperation
    | DisableBandOperation
    | DeclareDemandOperation
    | ChangeDemandQuantityOperation
    | WithdrawDemandOperation
    | AssignEmployeeOperation
    | UnassignEmployeeOperation
    | DeclareWorkloadCountingOperation
    | DeclareAllocationBreakOperation,
    Field(discriminator="op"),
]


class ViolationKeyPayload(BaseModel):
    """A identidade de aceite de uma violação, ecoada como a resposta a trouxe."""

    model_config = _OPERATION_CONFIG
    policy: Word
    employee_id: RequestedId | None
    demand_id: RequestedId | None
    operational_days: Annotated[list[date], Field(max_length=MAX_LIST_ITEMS)]
    assignment_ids: Annotated[list[RequestedId], Field(max_length=MAX_LIST_ITEMS)]


class AcknowledgementPayload(BaseModel):
    """Aceite consciente de uma violação `warn`: a `key` e a medida que a gerente viu."""

    model_config = _OPERATION_CONFIG
    key: ViolationKeyPayload
    observed: MeasureText
    limit: MeasureText


class EvaluateScheduleRequest(BaseModel):
    """S3 — o lote a avaliar sobre a versão que o editor viu."""

    expected_version: StrictInt
    operations: list[OperationPayload] = Field(max_length=MAX_BATCH)


class PreviewAutofillRequest(BaseModel):
    """S8 — a versão da escala que o editor viu; a proposta é sobre a escala gravada."""

    expected_version: StrictInt


class PublishScheduleRequest(BaseModel):
    """S4 — o lote a publicar, com os aceites dos avisos que ele introduz."""

    expected_version: StrictInt
    operations: list[OperationPayload] = Field(max_length=MAX_BATCH)
    acknowledgements: list[AcknowledgementPayload] = Field(
        default_factory=list, max_length=MAX_BATCH
    )


# ---------------------------------------------------------------------------
# A configuração do restaurante (Stage 4.8) — o mesmo modelo na ida e na volta
# ---------------------------------------------------------------------------

_SETTINGS_CONFIG: Final = ConfigDict(extra="forbid")
# `HH:MM` de 00:00 a 23:59 — o corte é de minuto inteiro (`DayCutoff`).
_HH_MM: Final = re.compile(r"([01][0-9]|2[0-3]):[0-5][0-9]")


class PolicyRulePayload(BaseModel):
    """Habilitação e modo de uma política configurável (`mode`: `block` ou `warn`)."""

    model_config = _SETTINGS_CONFIG

    enabled: StrictBool
    mode: Word


class OperationalCalendarPayload(BaseModel):
    """O calendário operacional: dia de início da semana e corte do dia (`HH:MM`)."""

    model_config = _SETTINGS_CONFIG

    week_start: Word
    day_cutoff: Word


class ValidationConfigPayload(BaseModel):
    """A configuração de validação: as oito políticas configuráveis e os limites em minutos."""

    model_config = _SETTINGS_CONFIG

    overlap: PolicyRulePayload
    rest_between_shifts: PolicyRulePayload
    daily_cap: PolicyRulePayload
    weekly_cap: PolicyRulePayload
    workload: PolicyRulePayload
    function_mismatch: PolicyRulePayload
    over_coverage: PolicyRulePayload
    break_divergence: PolicyRulePayload
    min_rest_minutes: StrictInt
    daily_cap_minutes: StrictInt
    weekly_cap_minutes: StrictInt
    workload_tolerance_minutes: StrictInt
    workload_direction: Word


class UpdateSchedulingSettingsRequest(BaseModel):
    """`PUT /scheduling-settings` — a configuração inteira sobre a versão vista (0: nunca)."""

    calendar: OperationalCalendarPayload
    validation: ValidationConfigPayload
    notify_on_publish: StrictBool
    expected_version: StrictInt


class SchedulingSettingsResponse(BaseModel):
    """A configuração vigente e a versão dela (0: os defaults, nunca gravada)."""

    calendar: OperationalCalendarPayload
    validation: ValidationConfigPayload
    notify_on_publish: bool
    version: int

    @classmethod
    def from_result(cls, result: SchedulingSettingsResult) -> "SchedulingSettingsResponse":
        validation = result.validation
        rules = {
            name: PolicyRulePayload(enabled=rule.enabled, mode=rule.mode.value)
            for name in ValidationConfigPayload.model_fields
            if isinstance(rule := getattr(validation, name), PolicyRule)
        }
        return cls(
            calendar=OperationalCalendarPayload(
                week_start=result.calendar.week_start.value,
                day_cutoff=result.calendar.day_cutoff.at.strftime("%H:%M"),
            ),
            validation=ValidationConfigPayload(
                **rules,
                min_rest_minutes=validation.min_rest_minutes,
                daily_cap_minutes=validation.daily_cap_minutes,
                weekly_cap_minutes=validation.weekly_cap_minutes,
                workload_tolerance_minutes=validation.workload_tolerance_minutes,
                workload_direction=validation.workload_direction.value,
            ),
            notify_on_publish=result.notify_on_publish,
            version=result.version,
        )


def to_calendar(payload: OperationalCalendarPayload) -> OperationalCalendar:
    """O calendário do corpo, pelos construtores do domínio.

    Raises:
        InvalidWeekdayError: dia da semana desconhecido (422).
        InvalidDayCutoffError: corte fora de `HH:MM` entre 00:00 e 23:59 (422).
    """
    if _HH_MM.fullmatch(payload.day_cutoff) is None:
        raise InvalidDayCutoffError(f"esperado HH:MM, recebido {payload.day_cutoff!r}")
    return OperationalCalendar(
        week_start=Weekday.from_string(payload.week_start),
        day_cutoff=DayCutoff(at=time.fromisoformat(payload.day_cutoff)),
    )


def _enum_or_refuse[E: StrEnum](kind: type[E], value: str, name: str) -> E:
    try:
        return kind(value)
    except ValueError as exc:
        raise InvalidValidationConfigError(f"{name} desconhecido: {value!r}") from exc


def to_validation(payload: ValidationConfigPayload) -> ValidationConfig:
    """A validação do corpo, pelo construtor do domínio (que barra os limites inválidos).

    O teto de cada limite é o do `INTEGER` do Postgres: acima dele, a coluna estouraria (500).

    Raises:
        InvalidValidationConfigError: modo ou direção desconhecidos, limite fora da faixa (422).
    """
    fields: dict[str, object] = {}
    for name in ValidationConfigPayload.model_fields:
        value = getattr(payload, name)
        if isinstance(value, PolicyRulePayload):
            mode = _enum_or_refuse(EnforcementMode, value.mode, f"{name}.mode")
            fields[name] = PolicyRule(enabled=value.enabled, mode=mode)
        elif isinstance(value, int):
            if value > MAX_QUANTITY:
                raise InvalidValidationConfigError(f"{name} acima de {MAX_QUANTITY}")
            fields[name] = value
    fields["workload_direction"] = _enum_or_refuse(
        WorkloadDirection, payload.workload_direction, "workload_direction"
    )
    return ValidationConfig(**fields)  # type: ignore[arg-type]


def check_expected_settings_version(value: int) -> int:
    """A versão esperada cabe na coluna depois do `+ 1` da gravação (`INTEGER`).

    O piso (`>= 0`) é do use case (`require_version`).

    Raises:
        InvalidScheduleRequestError: acima de `MAX_QUANTITY - 1` (422).
    """
    if value >= MAX_QUANTITY:
        raise InvalidScheduleRequestError(f"expected_version acima de {MAX_QUANTITY - 1}")
    return value


# ---------------------------------------------------------------------------
# Conversores de entrada
# ---------------------------------------------------------------------------


def check_operation_identifiers(operations: Iterable[OperationPayload]) -> None:
    """Valida os identificadores do lote — **antes** de autorizar (ADR 3.6.0002; D-IDS).

    Ids de criação (`band_id` de `enable_band`, `demand_id` de `declare_demand`,
    `assignment_id` de `assign_employee`) exigem UUID canônico; os de referência, só não ser
    vazio, só-espaço nem conter NUL.
    """
    for op in operations:
        match op:
            case EnableBandOperation():
                validate_creation_id(op.band_id, entity=_BAND)
            case DeclareDemandOperation():
                validate_creation_id(op.demand_id, entity=_DEMAND)
                validate_identifier(op.band_id, entity=_BAND)
                validate_identifier(op.job_function_id, entity=_FUNCTION)
            case AssignEmployeeOperation():
                validate_creation_id(op.assignment_id, entity=_ASSIGNMENT)
                validate_identifier(op.demand_id, entity=_DEMAND)
                validate_identifier(op.employee_id, entity=_EMPLOYEE)
            case RescheduleBandOperation() | RedeclareBandBreakOperation() | DisableBandOperation():
                validate_identifier(op.band_id, entity=_BAND)
            case ChangeDemandQuantityOperation() | WithdrawDemandOperation():
                validate_identifier(op.demand_id, entity=_DEMAND)
            case (
                UnassignEmployeeOperation()
                | DeclareWorkloadCountingOperation()
                | DeclareAllocationBreakOperation()
            ):
                validate_identifier(op.assignment_id, entity=_ASSIGNMENT)


def check_acknowledgement_identifiers(acknowledgements: Iterable[AcknowledgementPayload]) -> None:
    """Valida os identificadores das `key` dos aceites — antes de autorizar."""
    for ack in acknowledgements:
        if ack.key.employee_id is not None:
            validate_identifier(ack.key.employee_id, entity=_EMPLOYEE)
        if ack.key.demand_id is not None:
            validate_identifier(ack.key.demand_id, entity=_DEMAND)
        for assignment_id in ack.key.assignment_ids:
            validate_identifier(assignment_id, entity=_ASSIGNMENT)


def _quantity(value: int) -> DemandQuantity:
    if value > MAX_QUANTITY:
        raise InvalidScheduleRequestError(f"quantidade acima do máximo ({MAX_QUANTITY})")
    return DemandQuantity(value)


def to_operation(op: OperationPayload) -> ScheduleOperation:  # noqa: PLR0911 — um ramo por operação
    """O DTO de application da operação (instantes, quantidade e `TimeRange` aqui).

    Raises:
        InvalidScheduleRequestError: instante extremo ou quantidade acima do `INTEGER`.
        InvalidTimeRangeError, InvalidDemandQuantityError: do domínio, sem tradução.
    """
    match op:
        case EnableBandOperation():
            return EnableBand(
                band_id=ShiftBandId(op.band_id),
                time_range=TimeRange(
                    start=validate_instant(op.start, name="start"),
                    end=validate_instant(op.end, name="end"),
                    break_minutes=op.break_minutes,
                ),
            )
        case RescheduleBandOperation():
            return RescheduleBand(
                band_id=ShiftBandId(op.band_id),
                start=validate_instant(op.start, name="start"),
                end=validate_instant(op.end, name="end"),
            )
        case RedeclareBandBreakOperation():
            return RedeclareBandBreak(ShiftBandId(op.band_id), op.break_minutes)
        case DisableBandOperation():
            return DisableBand(ShiftBandId(op.band_id))
        case DeclareDemandOperation():
            return DeclareDemand(
                demand_id=ShiftDemandId(op.demand_id),
                band_id=ShiftBandId(op.band_id),
                job_function_id=JobFunctionId(op.job_function_id),
                quantity=_quantity(op.quantity),
            )
        case ChangeDemandQuantityOperation():
            return ChangeDemandQuantity(ShiftDemandId(op.demand_id), _quantity(op.quantity))
        case WithdrawDemandOperation():
            return WithdrawDemand(ShiftDemandId(op.demand_id))
        case AssignEmployeeOperation():
            return AssignEmployee(
                assignment_id=AssignmentId(op.assignment_id),
                demand_id=ShiftDemandId(op.demand_id),
                employee_id=EmployeeId(op.employee_id),
                counts_toward_workload=op.counts_toward_workload,
            )
        case UnassignEmployeeOperation():
            return UnassignEmployee(AssignmentId(op.assignment_id))
        case DeclareWorkloadCountingOperation():
            return DeclareWorkloadCounting(AssignmentId(op.assignment_id), op.counts)
        case DeclareAllocationBreakOperation():
            return DeclareAllocationBreak(AssignmentId(op.assignment_id), op.break_minutes)


def to_decimal(raw: str, *, name: str) -> Decimal:
    """Texto decimal finito — a medida de uma violação (decisão 5 do módulo).

    Raises:
        InvalidScheduleRequestError: não numérico, `NaN`/`Infinity`, ou mais de 15 dígitos
            inteiros — 422, nunca 500.
    """
    try:
        value = Decimal(raw)
    except InvalidOperation as exc:
        raise InvalidScheduleRequestError(f"{name} não é número decimal") from exc
    if not value.is_finite():
        raise InvalidScheduleRequestError(f"{name} não é número finito")
    # `adjusted()` não usa contexto decimal: não estoura nem com `1E+1000000`.
    if value != 0 and value.adjusted() >= MAX_INTEGER_DIGITS:
        raise InvalidScheduleRequestError(f"{name} fora do tamanho de uma medida")
    return value


def to_acknowledgement(ack: AcknowledgementPayload) -> ViolationAcknowledgement:
    """O aceite, com a `key` como o cliente a ecoou.

    Raises:
        InvalidScheduleRequestError: política desconhecida ou medida que não é decimal finito.
    """
    try:
        policy = PolicyKind(ack.key.policy)
    except ValueError as exc:
        raise InvalidScheduleRequestError(f"política desconhecida: {ack.key.policy!r}") from exc
    return ViolationAcknowledgement(
        key=ViolationKey(
            policy=policy,
            employee_id=(
                EmployeeId(ack.key.employee_id) if ack.key.employee_id is not None else None
            ),
            demand_id=(ShiftDemandId(ack.key.demand_id) if ack.key.demand_id is not None else None),
            operational_days=tuple(ack.key.operational_days),
            assignment_ids=frozenset(AssignmentId(a) for a in ack.key.assignment_ids),
        ),
        observed=to_decimal(ack.observed, name="observed"),
        limit=to_decimal(ack.limit, name="limit"),
    )


# ---------------------------------------------------------------------------
# Responses
# ---------------------------------------------------------------------------


def _decimal_text(value: Decimal) -> str:
    """Decimal sem notação científica (`Decimal("6.6E+2")` sai `"660"`)."""
    return format(value, "f")


class ScheduleSummaryResponse(BaseModel):
    """Resumo de uma escala."""

    schedule_id: str
    unit_id: str
    first_day: date
    last_day: date
    version: int

    @classmethod
    def from_result(cls, result: ScheduleSummaryResult) -> "ScheduleSummaryResponse":
        return cls(
            schedule_id=result.schedule_id,
            unit_id=result.unit_id,
            first_day=result.first_day,
            last_day=result.last_day,
            version=result.version,
        )


class AssignmentResponse(BaseModel):
    """Uma alocação de registro ativo."""

    assignment_id: str
    employee_id: str
    display_name: str
    counts_toward_workload: bool
    function_exception: bool
    break_minutes: int | None
    worked_minutes: int

    @classmethod
    def from_result(cls, result: AssignmentResult) -> "AssignmentResponse":
        return cls(
            assignment_id=result.assignment_id,
            employee_id=result.employee_id,
            display_name=result.display_name,
            counts_toward_workload=result.counts_toward_workload,
            function_exception=result.function_exception,
            break_minutes=result.break_minutes,
            worked_minutes=result.worked_minutes,
        )


class DemandResponse(BaseModel):
    """Uma demanda; `function_enabled_in_unit` falso é a demanda órfã (ADR 4.3.0005)."""

    demand_id: str
    job_function_id: str
    job_function_name: str | None
    function_enabled_in_unit: bool
    quantity: int
    assignments: list[AssignmentResponse]

    @classmethod
    def from_result(cls, result: DemandResult) -> "DemandResponse":
        return cls(
            demand_id=result.demand_id,
            job_function_id=result.job_function_id,
            job_function_name=result.job_function_name,
            function_enabled_in_unit=result.function_enabled_in_unit,
            quantity=result.quantity,
            assignments=[AssignmentResponse.from_result(a) for a in result.assignments],
        )


class BandResponse(BaseModel):
    """Uma faixa, em wall-clock da unidade, sem offset."""

    band_id: str
    schedule_id: str
    operational_day: date
    start: datetime
    end: datetime
    break_minutes: int
    demands: list[DemandResponse]

    @classmethod
    def from_result(cls, result: BandResult) -> "BandResponse":
        return cls(
            band_id=result.band_id,
            schedule_id=result.schedule_id,
            operational_day=result.operational_day,
            start=result.time_range.start,
            end=result.time_range.end,
            break_minutes=result.time_range.break_minutes,
            demands=[DemandResponse.from_result(d) for d in result.demands],
        )


class ViolationKeyResponse(BaseModel):
    """A identidade de aceite (ADR 4.2.0002) — o que o aceite devolve."""

    policy: str
    employee_id: str | None
    demand_id: str | None
    operational_days: list[date]
    assignment_ids: list[str]


class ViolationResponse(BaseModel):
    """Uma violação: política, modo, sujeito, dias, alocações e a medida; sem texto (D-TEXT)."""

    policy: str
    mode: str
    employee_id: str | None
    demand_id: str | None
    operational_days: list[date]
    assignment_ids: list[str]
    observed: str
    limit: str
    key: ViolationKeyResponse

    @classmethod
    def from_violation(cls, violation: Violation) -> "ViolationResponse":
        key = violation.key
        return cls(
            policy=violation.policy.value,
            mode=violation.mode.value,
            employee_id=violation.employee_id,
            demand_id=violation.demand_id,
            operational_days=list(violation.operational_days),
            assignment_ids=sorted(violation.assignment_ids),
            observed=_decimal_text(violation.observed),
            limit=_decimal_text(violation.limit),
            key=ViolationKeyResponse(
                policy=key.policy.value,
                employee_id=key.employee_id,
                demand_id=key.demand_id,
                operational_days=list(key.operational_days),
                assignment_ids=sorted(key.assignment_ids),
            ),
        )


class ScheduleResponse(BaseModel):
    """A escala com faixas e as violações atuais."""

    summary: ScheduleSummaryResponse
    bands: list[BandResponse]
    violations: list[ViolationResponse]

    @classmethod
    def from_result(cls, result: ScheduleResult) -> "ScheduleResponse":
        return cls(
            summary=ScheduleSummaryResponse.from_result(result.summary),
            bands=[BandResponse.from_result(b) for b in result.bands],
            violations=[ViolationResponse.from_violation(v) for v in result.violations],
        )


class EvaluationResponse(BaseModel):
    """A escala resultante do lote e as violações que ele **introduz**, por modo."""

    schedule: ScheduleResponse
    blocking: list[ViolationResponse]
    warnings: list[ViolationResponse]

    @classmethod
    def from_result(cls, result: EvaluationResult) -> "EvaluationResponse":
        return cls(
            schedule=ScheduleResponse.from_result(result.schedule),
            blocking=[ViolationResponse.from_violation(v) for v in result.blocking],
            warnings=[ViolationResponse.from_violation(v) for v in result.warnings],
        )


class ProposedAssignmentResponse(BaseModel):
    """Uma alocação proposta, na forma da operação `assign_employee`: volta como veio no S4."""

    op: Literal["assign_employee"]
    assignment_id: str
    demand_id: str
    employee_id: str
    counts_toward_workload: bool

    @classmethod
    def from_operation(cls, operation: AssignEmployee) -> "ProposedAssignmentResponse":
        return cls(
            op="assign_employee",
            assignment_id=operation.assignment_id,
            demand_id=operation.demand_id,
            employee_id=operation.employee_id,
            counts_toward_workload=operation.counts_toward_workload,
        )


class ImpedimentResponse(BaseModel):
    """Por que um registro ativo com a função não cobre a vaga, em códigos.

    `policies` traz os mesmos códigos de `ViolationResponse.policy`; vazia só quando
    `already_in_band` (o registro já ocupa outra vaga da mesma faixa).
    """

    employee_id: str
    already_in_band: bool
    policies: list[str]

    @classmethod
    def from_impediment(cls, impediment: CandidateImpediment) -> "ImpedimentResponse":
        return cls(
            employee_id=impediment.employee_id,
            already_in_band=impediment.already_in_band,
            policies=[policy.value for policy in impediment.policies],
        )


class UnfilledDemandResponse(BaseModel):
    """Uma demanda que a proposta não completa.

    `reason`: `no_active_holder` (ninguém ativo na unidade exerce a função) ou
    `holders_impeded` (quem exerce não pode; o porquê de cada um está em `impediments`).
    """

    demand_id: str
    missing: int
    reason: str
    impediments: list[ImpedimentResponse]

    @classmethod
    def from_uncovered(cls, uncovered: UncoveredDemand) -> "UnfilledDemandResponse":
        return cls(
            demand_id=uncovered.demand_id,
            missing=uncovered.missing,
            reason=uncovered.reason.value,
            impediments=[ImpedimentResponse.from_impediment(i) for i in uncovered.impediments],
        )


class StaffLoadResponse(BaseModel):
    """A semana de um registro ativo com a proposta aplicada."""

    employee_id: str
    display_name: str
    proposed_minutes: int
    contracted_minutes: int | None
    weekend_shifts: int

    @classmethod
    def from_result(cls, result: StaffLoadResult) -> "StaffLoadResponse":
        return cls(
            employee_id=result.employee_id,
            display_name=result.display_name,
            proposed_minutes=result.proposed_minutes,
            contracted_minutes=result.contracted_minutes,
            weekend_shifts=result.weekend_shifts,
        )


class AutofillPreviewResponse(BaseModel):
    """A proposta de auto-preenchimento (Stage 5.2, ADR 5.2.0001)."""

    operations: list[ProposedAssignmentResponse]
    unfilled: list[UnfilledDemandResponse]
    fairness: list[StaffLoadResponse]

    @classmethod
    def from_result(cls, result: AutofillPreviewResult) -> "AutofillPreviewResponse":
        return cls(
            operations=[ProposedAssignmentResponse.from_operation(o) for o in result.operations],
            unfilled=[UnfilledDemandResponse.from_uncovered(u) for u in result.uncovered],
            fairness=[StaffLoadResponse.from_result(load) for load in result.loads],
        )


class CalendarResponse(BaseModel):
    """As escalas que cruzam o recorte e as faixas cujo dia operacional cai nele."""

    first_day: date
    last_day: date
    schedules: list[ScheduleSummaryResponse]
    bands: list[BandResponse]

    @classmethod
    def from_result(cls, result: CalendarResult) -> "CalendarResponse":
        return cls(
            first_day=result.first_day,
            last_day=result.last_day,
            schedules=[ScheduleSummaryResponse.from_result(s) for s in result.schedules],
            bands=[BandResponse.from_result(b) for b in result.bands],
        )


class MyShiftResponse(BaseModel):
    """Um turno do próprio ator."""

    schedule_id: str
    band_id: str
    assignment_id: str
    employee_id: str
    operational_day: date
    start: datetime
    end: datetime
    job_function_id: str
    job_function_name: str | None
    worked_minutes: int

    @classmethod
    def from_result(cls, result: MyShiftResult) -> "MyShiftResponse":
        return cls(
            schedule_id=result.schedule_id,
            band_id=result.band_id,
            assignment_id=result.assignment_id,
            employee_id=result.employee_id,
            operational_day=result.operational_day,
            start=result.start,
            end=result.end,
            job_function_id=result.job_function_id,
            job_function_name=result.job_function_name,
            worked_minutes=result.worked_minutes,
        )


class MyScheduleResponse(BaseModel):
    """Os turnos do próprio ator no recorte."""

    first_day: date
    last_day: date
    shifts: list[MyShiftResponse]

    @classmethod
    def from_result(cls, result: MyScheduleResult) -> "MyScheduleResponse":
        return cls(
            first_day=result.first_day,
            last_day=result.last_day,
            shifts=[MyShiftResponse.from_result(s) for s in result.shifts],
        )
