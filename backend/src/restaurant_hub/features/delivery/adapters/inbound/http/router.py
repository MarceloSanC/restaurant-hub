"""Rotas HTTP do BC delivery (Stage 12.2).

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
    CompleteDeliveryRequest,
    CourierResponse,
    CreateCourierRequest,
    CreateDeliveryRequest,
    DeliveryDayResponse,
    DeliveryResponse,
    DispatchDeliveryRequest,
    FailDeliveryRequest,
    UpdateCourierRequest,
    UpdateDeliveryRequest,
)
from restaurant_hub.features.delivery.application.dtos.commands import (
    CompleteDeliveryCommand,
    CreateCourierCommand,
    CreateDeliveryCommand,
    DispatchDeliveryCommand,
    FailDeliveryCommand,
    UpdateCourierCommand,
    UpdateDeliveryCommand,
)
from restaurant_hub.features.delivery.application.dtos.queries import (
    ListCouriersQuery,
    ListDeliveriesQuery,
)
from restaurant_hub.features.delivery.application.ports.out.access_guard import (
    PERMISSION_MANAGE_DELIVERIES,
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
from restaurant_hub.features.delivery.application.use_cases.dispatch_delivery import (
    DispatchDeliveryUseCase,
)
from restaurant_hub.features.delivery.application.use_cases.fail_delivery import (
    FailDeliveryUseCase,
)
from restaurant_hub.features.delivery.application.use_cases.list_couriers import (
    ListCouriersUseCase,
)
from restaurant_hub.features.delivery.application.use_cases.list_deliveries import (
    ListDeliveriesUseCase,
)
from restaurant_hub.features.delivery.application.use_cases.update_courier import (
    UpdateCourierUseCase,
)
from restaurant_hub.features.delivery.application.use_cases.update_delivery import (
    UpdateDeliveryUseCase,
)
from restaurant_hub.features.delivery.domain.value_objects.identifiers import (
    CourierId,
    DeliveryId,
    UnitId,
)

router = APIRouter(tags=["delivery"])

_UNIT = "unidade"
_COURIER = "entregador"
_DELIVERY = "entrega"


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
