"""Rotas HTTP do BC delivery para a equipe (Stages 12.2 a 12.4).

Adapter fino: valida identificadores, autoriza a permissão na unidade do path, converte o corpo,
chama **um** use case e mapeia o result. O tenant de todo command sai do escopo autorizado, nunca
da requisição (ADR 0.0.0005), e a unidade é a do path (ADR 3.6.0001).

Cada mudança de estado tem a sua rota. **Dado do cliente só viaja no corpo**: path e query vão para
o log de acesso (ADR 12.1.0002).
"""

from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, Query, status

from restaurant_hub.features.delivery.adapters.inbound.http.dependencies import (
    CurrentActor,
    DeliveryAccessGuard,
    not_wired,
    validate_identifier,
)
from restaurant_hub.features.delivery.adapters.inbound.http.schemas import (
    CancelRunRequest,
    CompleteDeliveryRequest,
    CourierLinkResponse,
    CourierResponse,
    CreateCourierRequest,
    CreateDeliveryRequest,
    CreateRunRequest,
    DeliveryDayResponse,
    DeliveryResponse,
    DepartRunRequest,
    DispatchDeliveryRequest,
    FailDeliveryRequest,
    FailStopRequest,
    IssuedCourierLinkResponse,
    RunDayResponse,
    RunResponse,
    StopRequest,
    UpdateCourierRequest,
    UpdateDeliveryRequest,
    UpdateRunRequest,
)
from restaurant_hub.features.delivery.application.dtos.commands import (
    CancelRunCommand,
    CompleteDeliveryCommand,
    CreateCourierCommand,
    CreateDeliveryCommand,
    CreateRunCommand,
    DepartRunCommand,
    DispatchDeliveryCommand,
    FailDeliveryCommand,
    IssueCourierLinkCommand,
    PlannedStop,
    RecordStopOutcomeCommand,
    RevokeCourierLinkCommand,
    UpdateCourierCommand,
    UpdateDeliveryCommand,
    UpdateRunCommand,
)
from restaurant_hub.features.delivery.application.dtos.queries import (
    GetCourierLinkQuery,
    GetRunQuery,
    ListCouriersQuery,
    ListDeliveriesQuery,
    ListRunsQuery,
)
from restaurant_hub.features.delivery.application.ports.out.access_guard import (
    PERMISSION_MANAGE_DELIVERIES,
)
from restaurant_hub.features.delivery.application.use_cases.cancel_run import (
    CancelRunUseCase,
)
from restaurant_hub.features.delivery.application.use_cases.complete_delivery import (
    CompleteDeliveryUseCase,
)
from restaurant_hub.features.delivery.application.use_cases.create_courier import (
    CreateCourierUseCase,
)
from restaurant_hub.features.delivery.application.use_cases.create_delivery import (
    CreateDeliveryUseCase,
)
from restaurant_hub.features.delivery.application.use_cases.create_run import (
    CreateRunUseCase,
)
from restaurant_hub.features.delivery.application.use_cases.depart_run import (
    DepartRunUseCase,
)
from restaurant_hub.features.delivery.application.use_cases.dispatch_delivery import (
    DispatchDeliveryUseCase,
)
from restaurant_hub.features.delivery.application.use_cases.fail_delivery import (
    FailDeliveryUseCase,
)
from restaurant_hub.features.delivery.application.use_cases.get_courier_link import (
    GetCourierLinkUseCase,
)
from restaurant_hub.features.delivery.application.use_cases.get_run import (
    GetRunUseCase,
)
from restaurant_hub.features.delivery.application.use_cases.issue_courier_link import (
    IssueCourierLinkUseCase,
)
from restaurant_hub.features.delivery.application.use_cases.list_couriers import (
    ListCouriersUseCase,
)
from restaurant_hub.features.delivery.application.use_cases.list_deliveries import (
    ListDeliveriesUseCase,
)
from restaurant_hub.features.delivery.application.use_cases.list_runs import (
    ListRunsUseCase,
)
from restaurant_hub.features.delivery.application.use_cases.record_stop_outcome import (
    RecordStopOutcomeUseCase,
)
from restaurant_hub.features.delivery.application.use_cases.revoke_courier_link import (
    RevokeCourierLinkUseCase,
)
from restaurant_hub.features.delivery.application.use_cases.update_courier import (
    UpdateCourierUseCase,
)
from restaurant_hub.features.delivery.application.use_cases.update_delivery import (
    UpdateDeliveryUseCase,
)
from restaurant_hub.features.delivery.application.use_cases.update_run import (
    UpdateRunUseCase,
)
from restaurant_hub.features.delivery.domain.value_objects.delivery_status import (
    NotDeliveredReason,
)
from restaurant_hub.features.delivery.domain.value_objects.identifiers import (
    CourierId,
    DeliveryId,
    RunId,
    UnitId,
)

router = APIRouter(tags=["delivery"])

_UNIT = "unidade"
_COURIER = "entregador"
_DELIVERY = "entrega"
_RUN = "saída"


def _get_create_courier() -> CreateCourierUseCase:
    not_wired("delivery_create_courier")


def _get_update_courier() -> UpdateCourierUseCase:
    not_wired("delivery_update_courier")


def _get_list_couriers() -> ListCouriersUseCase:
    not_wired("delivery_list_couriers")


def _get_create_delivery() -> CreateDeliveryUseCase:
    not_wired("delivery_create_delivery")


def _get_update_delivery() -> UpdateDeliveryUseCase:
    not_wired("delivery_update_delivery")


def _get_dispatch_delivery() -> DispatchDeliveryUseCase:
    not_wired("delivery_dispatch_delivery")


def _get_complete_delivery() -> CompleteDeliveryUseCase:
    not_wired("delivery_complete_delivery")


def _get_fail_delivery() -> FailDeliveryUseCase:
    not_wired("delivery_fail_delivery")


def _get_list_deliveries() -> ListDeliveriesUseCase:
    not_wired("delivery_list_deliveries")


def _get_cancel_run() -> CancelRunUseCase:
    not_wired("delivery_cancel_run")


def _get_create_run() -> CreateRunUseCase:
    not_wired("delivery_create_run")


def _get_depart_run() -> DepartRunUseCase:
    not_wired("delivery_depart_run")


def _get_get_run() -> GetRunUseCase:
    not_wired("delivery_get_run")


def _get_list_runs() -> ListRunsUseCase:
    not_wired("delivery_list_runs")


def _get_record_stop_outcome() -> RecordStopOutcomeUseCase:
    not_wired("delivery_record_stop_outcome")


def _get_update_run() -> UpdateRunUseCase:
    not_wired("delivery_update_run")


def _get_get_courier_link() -> GetCourierLinkUseCase:
    not_wired("delivery_get_courier_link")


def _get_issue_courier_link() -> IssueCourierLinkUseCase:
    not_wired("delivery_issue_courier_link")


def _get_revoke_courier_link() -> RevokeCourierLinkUseCase:
    not_wired("delivery_revoke_courier_link")


# ---------------------------------------------------------------------------
# Entregadores da unidade
# ---------------------------------------------------------------------------


@router.get(
    "/units/{unit_id}/couriers",
    response_model=list[CourierResponse],
)
def list_couriers(
    unit_id: str,
    actor: CurrentActor,
    guard: DeliveryAccessGuard,
    use_case: Annotated[ListCouriersUseCase, Depends(_get_list_couriers)],
    include_inactive: bool = False,
) -> list[CourierResponse]:
    """Os entregadores da unidade, por nome; os desativados só com `include_inactive`."""
    unit = validate_identifier(unit_id, entity=_UNIT)
    scope = guard.authorize(actor, PERMISSION_MANAGE_DELIVERIES, unit_id=unit)
    result = use_case.execute(
        ListCouriersQuery(
            actor=actor,
            tenant_id=scope.tenant_id,
            unit_id=UnitId(unit),
            include_inactive=include_inactive,
        )
    )
    return [CourierResponse.from_result(courier) for courier in result]


@router.post(
    "/units/{unit_id}/couriers",
    response_model=CourierResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_courier(
    unit_id: str,
    payload: CreateCourierRequest,
    actor: CurrentActor,
    guard: DeliveryAccessGuard,
    use_case: Annotated[CreateCourierUseCase, Depends(_get_create_courier)],
) -> CourierResponse:
    """Cadastra um entregador."""
    unit = validate_identifier(unit_id, entity=_UNIT)
    scope = guard.authorize(actor, PERMISSION_MANAGE_DELIVERIES, unit_id=unit)
    result = use_case.execute(
        CreateCourierCommand(
            actor=actor,
            tenant_id=scope.tenant_id,
            unit_id=UnitId(unit),
            name=payload.name,
            phone=payload.phone,
            request_key=payload.request_key,
        )
    )
    return CourierResponse.from_result(result)


@router.put(
    "/units/{unit_id}/couriers/{courier_id}",
    response_model=CourierResponse,
)
def update_courier(  # noqa: PLR0913 — endereço (2) + corpo + ator, guard e use case
    unit_id: str,
    courier_id: str,
    payload: UpdateCourierRequest,
    actor: CurrentActor,
    guard: DeliveryAccessGuard,
    use_case: Annotated[UpdateCourierUseCase, Depends(_get_update_courier)],
) -> CourierResponse:
    """Substitui o cadastro; é também como se desativa e se reativa."""
    unit = validate_identifier(unit_id, entity=_UNIT)
    courier = validate_identifier(courier_id, entity=_COURIER)
    scope = guard.authorize(actor, PERMISSION_MANAGE_DELIVERIES, unit_id=unit)
    result = use_case.execute(
        UpdateCourierCommand(
            actor=actor,
            tenant_id=scope.tenant_id,
            unit_id=UnitId(unit),
            courier_id=CourierId(courier),
            name=payload.name,
            phone=payload.phone,
            active=payload.active,
            expected_version=payload.expected_version,
        )
    )
    return CourierResponse.from_result(result)


# ---------------------------------------------------------------------------
# Entregas da unidade
# ---------------------------------------------------------------------------


@router.get(
    "/units/{unit_id}/deliveries",
    response_model=DeliveryDayResponse,
)
def list_deliveries(
    unit_id: str,
    actor: CurrentActor,
    guard: DeliveryAccessGuard,
    use_case: Annotated[ListDeliveriesUseCase, Depends(_get_list_deliveries)],
    day: Annotated[date | None, Query()] = None,
) -> DeliveryDayResponse:
    """As entregas digitadas no dia, por hora; sem `day`, hoje no relógio da unidade."""
    unit = validate_identifier(unit_id, entity=_UNIT)
    scope = guard.authorize(actor, PERMISSION_MANAGE_DELIVERIES, unit_id=unit)
    result = use_case.execute(
        ListDeliveriesQuery(
            actor=actor,
            tenant_id=scope.tenant_id,
            unit_id=UnitId(unit),
            day=day,
        )
    )
    return DeliveryDayResponse.from_result(result)


@router.post(
    "/units/{unit_id}/deliveries",
    response_model=DeliveryResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_delivery(
    unit_id: str,
    payload: CreateDeliveryRequest,
    actor: CurrentActor,
    guard: DeliveryAccessGuard,
    use_case: Annotated[CreateDeliveryUseCase, Depends(_get_create_delivery)],
) -> DeliveryResponse:
    """Digita uma entrega, que nasce pendente."""
    unit = validate_identifier(unit_id, entity=_UNIT)
    scope = guard.authorize(actor, PERMISSION_MANAGE_DELIVERIES, unit_id=unit)
    result = use_case.execute(
        CreateDeliveryCommand(
            actor=actor,
            tenant_id=scope.tenant_id,
            unit_id=UnitId(unit),
            details=payload.to_details(),
            request_key=payload.request_key,
        )
    )
    return DeliveryResponse.from_result(result)


@router.put(
    "/units/{unit_id}/deliveries/{delivery_id}",
    response_model=DeliveryResponse,
)
def update_delivery(  # noqa: PLR0913 — endereço (2) + corpo + ator, guard e use case
    unit_id: str,
    delivery_id: str,
    payload: UpdateDeliveryRequest,
    actor: CurrentActor,
    guard: DeliveryAccessGuard,
    use_case: Annotated[UpdateDeliveryUseCase, Depends(_get_update_delivery)],
) -> DeliveryResponse:
    """Corrige os dados de uma entrega que ainda não foi encerrada."""
    unit = validate_identifier(unit_id, entity=_UNIT)
    delivery = validate_identifier(delivery_id, entity=_DELIVERY)
    scope = guard.authorize(actor, PERMISSION_MANAGE_DELIVERIES, unit_id=unit)
    result = use_case.execute(
        UpdateDeliveryCommand(
            actor=actor,
            tenant_id=scope.tenant_id,
            unit_id=UnitId(unit),
            delivery_id=DeliveryId(delivery),
            details=payload.to_details(),
            expected_version=payload.expected_version,
        )
    )
    return DeliveryResponse.from_result(result)


@router.post(
    "/units/{unit_id}/deliveries/{delivery_id}/dispatch",
    response_model=DeliveryResponse,
)
def dispatch_delivery(  # noqa: PLR0913 — endereço (2) + corpo + ator, guard e use case
    unit_id: str,
    delivery_id: str,
    payload: DispatchDeliveryRequest,
    actor: CurrentActor,
    guard: DeliveryAccessGuard,
    use_case: Annotated[DispatchDeliveryUseCase, Depends(_get_dispatch_delivery)],
) -> DeliveryResponse:
    """Pendente → em rota."""
    unit = validate_identifier(unit_id, entity=_UNIT)
    delivery = validate_identifier(delivery_id, entity=_DELIVERY)
    courier = validate_identifier(payload.courier_id, entity=_COURIER)
    scope = guard.authorize(actor, PERMISSION_MANAGE_DELIVERIES, unit_id=unit)
    result = use_case.execute(
        DispatchDeliveryCommand(
            actor=actor,
            tenant_id=scope.tenant_id,
            unit_id=UnitId(unit),
            delivery_id=DeliveryId(delivery),
            courier_id=CourierId(courier),
            expected_version=payload.expected_version,
        )
    )
    return DeliveryResponse.from_result(result)


@router.post(
    "/units/{unit_id}/deliveries/{delivery_id}/completion",
    response_model=DeliveryResponse,
)
def complete_delivery(  # noqa: PLR0913 — endereço (2) + corpo + ator, guard e use case
    unit_id: str,
    delivery_id: str,
    payload: CompleteDeliveryRequest,
    actor: CurrentActor,
    guard: DeliveryAccessGuard,
    use_case: Annotated[CompleteDeliveryUseCase, Depends(_get_complete_delivery)],
) -> DeliveryResponse:
    """Em rota → entregue."""
    unit = validate_identifier(unit_id, entity=_UNIT)
    delivery = validate_identifier(delivery_id, entity=_DELIVERY)
    scope = guard.authorize(actor, PERMISSION_MANAGE_DELIVERIES, unit_id=unit)
    result = use_case.execute(
        CompleteDeliveryCommand(
            actor=actor,
            tenant_id=scope.tenant_id,
            unit_id=UnitId(unit),
            delivery_id=DeliveryId(delivery),
            expected_version=payload.expected_version,
        )
    )
    return DeliveryResponse.from_result(result)


@router.post(
    "/units/{unit_id}/deliveries/{delivery_id}/failure",
    response_model=DeliveryResponse,
)
def fail_delivery(  # noqa: PLR0913 — endereço (2) + corpo + ator, guard e use case
    unit_id: str,
    delivery_id: str,
    payload: FailDeliveryRequest,
    actor: CurrentActor,
    guard: DeliveryAccessGuard,
    use_case: Annotated[FailDeliveryUseCase, Depends(_get_fail_delivery)],
) -> DeliveryResponse:
    """Pendente ou em rota → não entregue, com o motivo."""
    unit = validate_identifier(unit_id, entity=_UNIT)
    delivery = validate_identifier(delivery_id, entity=_DELIVERY)
    scope = guard.authorize(actor, PERMISSION_MANAGE_DELIVERIES, unit_id=unit)
    result = use_case.execute(
        FailDeliveryCommand(
            actor=actor,
            tenant_id=scope.tenant_id,
            unit_id=UnitId(unit),
            delivery_id=DeliveryId(delivery),
            reason=payload.reason,
            expected_version=payload.expected_version,
        )
    )
    return DeliveryResponse.from_result(result)


# ---------------------------------------------------------------------------
# Saídas da unidade (Stage 12.3)
# ---------------------------------------------------------------------------


def _planned_stops(raw: list[StopRequest]) -> tuple[PlannedStop, ...]:
    return tuple(
        PlannedStop(
            delivery_id=DeliveryId(validate_identifier(stop.delivery_id, entity=_DELIVERY)),
            expected_version=stop.expected_version,
        )
        for stop in raw
    )


@router.get(
    "/units/{unit_id}/runs",
    response_model=RunDayResponse,
)
def list_runs(
    unit_id: str,
    actor: CurrentActor,
    guard: DeliveryAccessGuard,
    use_case: Annotated[ListRunsUseCase, Depends(_get_list_runs)],
    day: Annotated[date | None, Query()] = None,
) -> RunDayResponse:
    """As saídas abertas no dia, por hora; sem `day`, hoje no relógio da unidade."""
    unit = validate_identifier(unit_id, entity=_UNIT)
    scope = guard.authorize(actor, PERMISSION_MANAGE_DELIVERIES, unit_id=unit)
    result = use_case.execute(
        ListRunsQuery(actor=actor, tenant_id=scope.tenant_id, unit_id=UnitId(unit), day=day)
    )
    return RunDayResponse.from_result(result)


@router.post(
    "/units/{unit_id}/runs",
    response_model=RunResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_run(
    unit_id: str,
    payload: CreateRunRequest,
    actor: CurrentActor,
    guard: DeliveryAccessGuard,
    use_case: Annotated[CreateRunUseCase, Depends(_get_create_run)],
) -> RunResponse:
    """Abre uma saída em montagem; a entrega não entregue volta a pendente ao entrar nela."""
    unit = validate_identifier(unit_id, entity=_UNIT)
    courier = validate_identifier(payload.courier_id, entity=_COURIER)
    stops = _planned_stops(payload.stops)
    scope = guard.authorize(actor, PERMISSION_MANAGE_DELIVERIES, unit_id=unit)
    result = use_case.execute(
        CreateRunCommand(
            actor=actor,
            tenant_id=scope.tenant_id,
            unit_id=UnitId(unit),
            courier_id=CourierId(courier),
            stops=stops,
        )
    )
    return RunResponse.from_result(result)


@router.get(
    "/units/{unit_id}/runs/{run_id}",
    response_model=RunResponse,
)
def get_run(
    unit_id: str,
    run_id: str,
    actor: CurrentActor,
    guard: DeliveryAccessGuard,
    use_case: Annotated[GetRunUseCase, Depends(_get_get_run)],
) -> RunResponse:
    """Uma saída, com as paradas na ordem."""
    unit = validate_identifier(unit_id, entity=_UNIT)
    run = validate_identifier(run_id, entity=_RUN)
    scope = guard.authorize(actor, PERMISSION_MANAGE_DELIVERIES, unit_id=unit)
    result = use_case.execute(
        GetRunQuery(actor=actor, tenant_id=scope.tenant_id, unit_id=UnitId(unit), run_id=RunId(run))
    )
    return RunResponse.from_result(result)


@router.put(
    "/units/{unit_id}/runs/{run_id}",
    response_model=RunResponse,
)
def update_run(  # noqa: PLR0913 — endereço (2) + corpo + ator, guard e use case
    unit_id: str,
    run_id: str,
    payload: UpdateRunRequest,
    actor: CurrentActor,
    guard: DeliveryAccessGuard,
    use_case: Annotated[UpdateRunUseCase, Depends(_get_update_run)],
) -> RunResponse:
    """Substitui o entregador e as paradas, antes de sair; a retirada continua pendente."""
    unit = validate_identifier(unit_id, entity=_UNIT)
    run = validate_identifier(run_id, entity=_RUN)
    courier = validate_identifier(payload.courier_id, entity=_COURIER)
    stops = _planned_stops(payload.stops)
    scope = guard.authorize(actor, PERMISSION_MANAGE_DELIVERIES, unit_id=unit)
    result = use_case.execute(
        UpdateRunCommand(
            actor=actor,
            tenant_id=scope.tenant_id,
            unit_id=UnitId(unit),
            run_id=RunId(run),
            courier_id=CourierId(courier),
            stops=stops,
            expected_version=payload.expected_version,
        )
    )
    return RunResponse.from_result(result)


@router.post(
    "/units/{unit_id}/runs/{run_id}/departure",
    response_model=RunResponse,
)
def depart_run(  # noqa: PLR0913 — endereço (2) + corpo + ator, guard e use case
    unit_id: str,
    run_id: str,
    payload: DepartRunRequest,
    actor: CurrentActor,
    guard: DeliveryAccessGuard,
    use_case: Annotated[DepartRunUseCase, Depends(_get_depart_run)],
) -> RunResponse:
    """A saída sai, e todas as entregas dela ficam em rota."""
    unit = validate_identifier(unit_id, entity=_UNIT)
    run = validate_identifier(run_id, entity=_RUN)
    scope = guard.authorize(actor, PERMISSION_MANAGE_DELIVERIES, unit_id=unit)
    result = use_case.execute(
        DepartRunCommand(
            actor=actor,
            tenant_id=scope.tenant_id,
            unit_id=UnitId(unit),
            run_id=RunId(run),
            expected_version=payload.expected_version,
        )
    )
    return RunResponse.from_result(result)


@router.post(
    "/units/{unit_id}/runs/{run_id}/cancellation",
    response_model=RunResponse,
)
def cancel_run(  # noqa: PLR0913 — endereço (2) + corpo + ator, guard e use case
    unit_id: str,
    run_id: str,
    payload: CancelRunRequest,
    actor: CurrentActor,
    guard: DeliveryAccessGuard,
    use_case: Annotated[CancelRunUseCase, Depends(_get_cancel_run)],
) -> RunResponse:
    """Desiste da saída em montagem; as entregas ficam pendentes."""
    unit = validate_identifier(unit_id, entity=_UNIT)
    run = validate_identifier(run_id, entity=_RUN)
    scope = guard.authorize(actor, PERMISSION_MANAGE_DELIVERIES, unit_id=unit)
    result = use_case.execute(
        CancelRunCommand(
            actor=actor,
            tenant_id=scope.tenant_id,
            unit_id=UnitId(unit),
            run_id=RunId(run),
            expected_version=payload.expected_version,
        )
    )
    return RunResponse.from_result(result)


@router.post(
    "/units/{unit_id}/runs/{run_id}/stops/{delivery_id}/completion",
    response_model=RunResponse,
)
def complete_stop(  # noqa: PLR0913 — endereço (3) + ator, guard e use case
    unit_id: str,
    run_id: str,
    delivery_id: str,
    actor: CurrentActor,
    guard: DeliveryAccessGuard,
    use_case: Annotated[RecordStopOutcomeUseCase, Depends(_get_record_stop_outcome)],
) -> RunResponse:
    """A entrega da parada foi feita; o último desfecho encerra a saída."""
    return _record_outcome(unit_id, run_id, delivery_id, None, actor, guard, use_case)


@router.post(
    "/units/{unit_id}/runs/{run_id}/stops/{delivery_id}/failure",
    response_model=RunResponse,
)
def fail_stop(  # noqa: PLR0913 — endereço (3) + corpo + ator, guard e use case
    unit_id: str,
    run_id: str,
    delivery_id: str,
    payload: FailStopRequest,
    actor: CurrentActor,
    guard: DeliveryAccessGuard,
    use_case: Annotated[RecordStopOutcomeUseCase, Depends(_get_record_stop_outcome)],
) -> RunResponse:
    """A entrega da parada não foi feita, com o motivo; ela pode ir em outra saída."""
    return _record_outcome(unit_id, run_id, delivery_id, payload.reason, actor, guard, use_case)


def _record_outcome(  # noqa: PLR0913 — o que as duas rotas acima recebem
    unit_id: str,
    run_id: str,
    delivery_id: str,
    reason: NotDeliveredReason | None,
    actor: CurrentActor,
    guard: DeliveryAccessGuard,
    use_case: RecordStopOutcomeUseCase,
) -> RunResponse:
    unit = validate_identifier(unit_id, entity=_UNIT)
    run = validate_identifier(run_id, entity=_RUN)
    delivery = validate_identifier(delivery_id, entity=_DELIVERY)
    scope = guard.authorize(actor, PERMISSION_MANAGE_DELIVERIES, unit_id=unit)
    result = use_case.execute(
        RecordStopOutcomeCommand(
            actor=actor,
            tenant_id=scope.tenant_id,
            unit_id=UnitId(unit),
            run_id=RunId(run),
            delivery_id=DeliveryId(delivery),
            reason=reason,
        )
    )
    return RunResponse.from_result(result)


# ---------------------------------------------------------------------------
# Link do entregador (Stage 12.4); as rotas que ele abre estão em `courier_router.py`
# ---------------------------------------------------------------------------


@router.get(
    "/units/{unit_id}/runs/{run_id}/courier-link",
    response_model=CourierLinkResponse,
)
def get_courier_link(
    unit_id: str,
    run_id: str,
    actor: CurrentActor,
    guard: DeliveryAccessGuard,
    use_case: Annotated[GetCourierLinkUseCase, Depends(_get_get_courier_link)],
) -> CourierLinkResponse:
    """Se a saída tem um link valendo, e desde quando; o valor dele não volta."""
    unit = validate_identifier(unit_id, entity=_UNIT)
    run = validate_identifier(run_id, entity=_RUN)
    scope = guard.authorize(actor, PERMISSION_MANAGE_DELIVERIES, unit_id=unit)
    result = use_case.execute(
        GetCourierLinkQuery(
            actor=actor, tenant_id=scope.tenant_id, unit_id=UnitId(unit), run_id=RunId(run)
        )
    )
    return CourierLinkResponse.from_result(result)


@router.post(
    "/units/{unit_id}/runs/{run_id}/courier-link",
    response_model=IssuedCourierLinkResponse,
    status_code=status.HTTP_201_CREATED,
)
def issue_courier_link(
    unit_id: str,
    run_id: str,
    actor: CurrentActor,
    guard: DeliveryAccessGuard,
    use_case: Annotated[IssueCourierLinkUseCase, Depends(_get_issue_courier_link)],
) -> IssuedCourierLinkResponse:
    """Gera o link do entregador; o que havia deixa de valer."""
    unit = validate_identifier(unit_id, entity=_UNIT)
    run = validate_identifier(run_id, entity=_RUN)
    scope = guard.authorize(actor, PERMISSION_MANAGE_DELIVERIES, unit_id=unit)
    result = use_case.execute(
        IssueCourierLinkCommand(
            actor=actor, tenant_id=scope.tenant_id, unit_id=UnitId(unit), run_id=RunId(run)
        )
    )
    return IssuedCourierLinkResponse.from_result(result)


@router.delete(
    "/units/{unit_id}/runs/{run_id}/courier-link",
    status_code=status.HTTP_204_NO_CONTENT,
)
def revoke_courier_link(
    unit_id: str,
    run_id: str,
    actor: CurrentActor,
    guard: DeliveryAccessGuard,
    use_case: Annotated[RevokeCourierLinkUseCase, Depends(_get_revoke_courier_link)],
) -> None:
    """O link deixa de valer; a saída segue, e a equipe a encerra pelas rotas dela."""
    unit = validate_identifier(unit_id, entity=_UNIT)
    run = validate_identifier(run_id, entity=_RUN)
    scope = guard.authorize(actor, PERMISSION_MANAGE_DELIVERIES, unit_id=unit)
    use_case.execute(
        RevokeCourierLinkCommand(
            actor=actor, tenant_id=scope.tenant_id, unit_id=UnitId(unit), run_id=RunId(run)
        )
    )
