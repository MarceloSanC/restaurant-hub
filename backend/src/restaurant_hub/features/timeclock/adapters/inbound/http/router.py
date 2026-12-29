"""Rotas HTTP do BC timeclock (Stage 7.5, ADR 7.5.0001).

Adapter fino: valida identificadores, autoriza a permissão no alvo do path, converte o corpo,
chama **um** use case e mapeia o result. O tenant de todo command sai do escopo autorizado,
nunca da requisição (ADR 0.0.0005), e a unidade é a do path (ADR 3.6.0001).

O vínculo é endereçado pelo **funcionário**, como o `login-link` de staff: o código da pessoa no
relógio é dado pessoal e só viaja em corpo, porque URL acaba em log de acesso.
"""

from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, status

from restaurant_hub.features.timeclock.adapters.inbound.http.dependencies import (
    CurrentActor,
    TimeclockAccessGuard,
    not_wired,
    validate_identifier,
)
from restaurant_hub.features.timeclock.adapters.inbound.http.schemas import (
    AttendanceResponse,
    ClockPeopleResponse,
    LinkClockPersonRequest,
    SyncResponse,
    SyncTimeRecordsRequest,
    TimeclockSettingsRequest,
    TimeclockSettingsResponse,
)
from restaurant_hub.features.timeclock.application.dtos.commands import (
    LinkClockPersonCommand,
    SyncTimeRecordsCommand,
    UnlinkClockPersonCommand,
    UpdateTolerancesCommand,
)
from restaurant_hub.features.timeclock.application.dtos.queries import (
    GetAttendanceQuery,
    GetTolerancesQuery,
    ListClockPeopleQuery,
)
from restaurant_hub.features.timeclock.application.ports.out.access_guard import (
    PERMISSION_MANAGE_ATTENDANCE,
    PERMISSION_MANAGE_STAFF,
    PERMISSION_MANAGE_TENANT,
)
from restaurant_hub.features.timeclock.application.use_cases.get_attendance import (
    GetAttendanceUseCase,
)
from restaurant_hub.features.timeclock.application.use_cases.get_tolerances import (
    GetTolerancesUseCase,
)
from restaurant_hub.features.timeclock.application.use_cases.link_clock_person import (
    LinkClockPersonUseCase,
)
from restaurant_hub.features.timeclock.application.use_cases.list_clock_people import (
    ListClockPeopleUseCase,
)
from restaurant_hub.features.timeclock.application.use_cases.sync_time_records import (
    SyncTimeRecordsUseCase,
)
from restaurant_hub.features.timeclock.application.use_cases.unlink_clock_person import (
    UnlinkClockPersonUseCase,
)
from restaurant_hub.features.timeclock.application.use_cases.update_tolerances import (
    UpdateTolerancesUseCase,
)
from restaurant_hub.features.timeclock.domain.value_objects.identifiers import (
    ClockSourceId,
    EmployeeId,
    PersonRef,
    UnitId,
)

router = APIRouter(tags=["timeclock"])

_UNIT = "unidade"
_EMPLOYEE = "funcionário"
_SOURCE = "relógio"
_PERSON = "pessoa no relógio"


def _get_get_attendance() -> GetAttendanceUseCase:
    not_wired("timeclock_get_attendance")


def _get_get_tolerances() -> GetTolerancesUseCase:
    not_wired("timeclock_get_tolerances")


def _get_link_clock_person() -> LinkClockPersonUseCase:
    not_wired("timeclock_link_clock_person")


def _get_list_clock_people() -> ListClockPeopleUseCase:
    not_wired("timeclock_list_clock_people")


def _get_sync_time_records() -> SyncTimeRecordsUseCase:
    not_wired("timeclock_sync_time_records")


def _get_unlink_clock_person() -> UnlinkClockPersonUseCase:
    not_wired("timeclock_unlink_clock_person")


def _get_update_tolerances() -> UpdateTolerancesUseCase:
    not_wired("timeclock_update_tolerances")


# ---------------------------------------------------------------------------
# Previsto contra realizado
# ---------------------------------------------------------------------------


@router.post("/units/{unit_id}/time-records/sync", response_model=SyncResponse)
def sync_time_records(
    unit_id: str,
    payload: SyncTimeRecordsRequest,
    actor: CurrentActor,
    guard: TimeclockAccessGuard,
    use_case: Annotated[SyncTimeRecordsUseCase, Depends(_get_sync_time_records)],
) -> SyncResponse:
    """Lê do relógio a próxima página de marcações; repita enquanto `has_more`."""
    unit = validate_identifier(unit_id, entity=_UNIT)
    source = validate_identifier(payload.source_id, entity=_SOURCE)
    scope = guard.authorize(actor, PERMISSION_MANAGE_ATTENDANCE, unit_id=unit)
    result = use_case.execute(
        SyncTimeRecordsCommand(
            actor=actor,
            tenant_id=scope.tenant_id,
            unit_id=UnitId(unit),
            source_id=ClockSourceId(source),
        )
    )
    return SyncResponse.from_result(result)


@router.get("/units/{unit_id}/attendance", response_model=AttendanceResponse)
def get_attendance(  # noqa: PLR0913 — endereço + recorte (3) + ator, guard e use case
    unit_id: str,
    first_day: date,
    last_day: date,
    actor: CurrentActor,
    guard: TimeclockAccessGuard,
    use_case: Annotated[GetAttendanceUseCase, Depends(_get_get_attendance)],
    employee_id: str | None = None,
) -> AttendanceResponse:
    """As linhas de até 42 dias; `employee_id` recorta uma pessoa."""
    unit = validate_identifier(unit_id, entity=_UNIT)
    employee = None if employee_id is None else validate_identifier(employee_id, entity=_EMPLOYEE)
    scope = guard.authorize(actor, PERMISSION_MANAGE_ATTENDANCE, unit_id=unit)
    result = use_case.execute(
        GetAttendanceQuery(
            actor=actor,
            tenant_id=scope.tenant_id,
            unit_id=UnitId(unit),
            first_day=first_day,
            last_day=last_day,
            employee_id=None if employee is None else EmployeeId(employee),
        )
    )
    return AttendanceResponse.from_result(result, first_day=first_day, last_day=last_day)


# ---------------------------------------------------------------------------
# As pessoas do relógio e o cadastro
# ---------------------------------------------------------------------------


@router.get("/units/{unit_id}/clock-people", response_model=ClockPeopleResponse)
def list_clock_people(
    unit_id: str,
    actor: CurrentActor,
    guard: TimeclockAccessGuard,
    use_case: Annotated[ListClockPeopleUseCase, Depends(_get_list_clock_people)],
    include_never_punched: bool = False,
) -> ClockPeopleResponse:
    """As pessoas da unidade, ligadas ou não; `include_never_punched` só para o dono."""
    unit = validate_identifier(unit_id, entity=_UNIT)
    scope = guard.authorize(actor, PERMISSION_MANAGE_STAFF, unit_id=unit)
    result = use_case.execute(
        ListClockPeopleQuery(
            actor=actor,
            tenant_id=scope.tenant_id,
            unit_id=UnitId(unit),
            include_never_punched=include_never_punched,
        )
    )
    return ClockPeopleResponse.from_result(result)


@router.post(
    "/units/{unit_id}/employees/{employee_id}/clock-link",
    status_code=status.HTTP_204_NO_CONTENT,
)
def link_clock_person(  # noqa: PLR0913 — endereço (2) + corpo + ator, guard e use case
    unit_id: str,
    employee_id: str,
    payload: LinkClockPersonRequest,
    actor: CurrentActor,
    guard: TimeclockAccessGuard,
    use_case: Annotated[LinkClockPersonUseCase, Depends(_get_link_clock_person)],
) -> None:
    """Liga o funcionário a uma pessoa do relógio; repetir o mesmo par não muda nada."""
    unit = validate_identifier(unit_id, entity=_UNIT)
    employee = validate_identifier(employee_id, entity=_EMPLOYEE)
    person = validate_identifier(payload.person_ref, entity=_PERSON)
    scope = guard.authorize(actor, PERMISSION_MANAGE_STAFF, unit_id=unit)
    use_case.execute(
        LinkClockPersonCommand(
            actor=actor,
            tenant_id=scope.tenant_id,
            unit_id=UnitId(unit),
            employee_id=EmployeeId(employee),
            person_ref=PersonRef(person),
            before_first_punch=payload.before_first_punch,
        )
    )


@router.delete(
    "/units/{unit_id}/employees/{employee_id}/clock-link",
    status_code=status.HTTP_204_NO_CONTENT,
)
def unlink_clock_person(
    unit_id: str,
    employee_id: str,
    actor: CurrentActor,
    guard: TimeclockAccessGuard,
    use_case: Annotated[UnlinkClockPersonUseCase, Depends(_get_unlink_clock_person)],
) -> None:
    """Desfaz o vínculo; as marcações ficam, sem identificação."""
    unit = validate_identifier(unit_id, entity=_UNIT)
    employee = validate_identifier(employee_id, entity=_EMPLOYEE)
    scope = guard.authorize(actor, PERMISSION_MANAGE_STAFF, unit_id=unit)
    use_case.execute(
        UnlinkClockPersonCommand(
            actor=actor,
            tenant_id=scope.tenant_id,
            unit_id=UnitId(unit),
            employee_id=EmployeeId(employee),
        )
    )


# ---------------------------------------------------------------------------
# Tolerâncias do restaurante
# ---------------------------------------------------------------------------


@router.get("/timeclock-settings", response_model=TimeclockSettingsResponse)
def get_tolerances(
    actor: CurrentActor,
    guard: TimeclockAccessGuard,
    use_case: Annotated[GetTolerancesUseCase, Depends(_get_get_tolerances)],
) -> TimeclockSettingsResponse:
    """As tolerâncias, só para o dono; os outros as leem no relatório."""
    scope = guard.authorize_tenant(actor, PERMISSION_MANAGE_TENANT)
    result = use_case.execute(GetTolerancesQuery(actor=actor, tenant_id=scope.tenant_id))
    return TimeclockSettingsResponse.from_result(result)


@router.put("/timeclock-settings", response_model=TimeclockSettingsResponse)
def update_tolerances(
    payload: TimeclockSettingsRequest,
    actor: CurrentActor,
    guard: TimeclockAccessGuard,
    use_case: Annotated[UpdateTolerancesUseCase, Depends(_get_update_tolerances)],
) -> TimeclockSettingsResponse:
    """Troca as duas; muda também a leitura do passado."""
    scope = guard.authorize_tenant(actor, PERMISSION_MANAGE_TENANT)
    result = use_case.execute(
        UpdateTolerancesCommand(
            actor=actor,
            tenant_id=scope.tenant_id,
            late_minutes=payload.late_tolerance_minutes,
            early_leave_minutes=payload.early_leave_tolerance_minutes,
        )
    )
    return TimeclockSettingsResponse.from_result(result)
