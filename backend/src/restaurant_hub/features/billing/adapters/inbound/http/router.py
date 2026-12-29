"""Rotas HTTP do BC billing — a assinatura do restaurante na plataforma (Stage 13.2).

Adapter fino: autentica por `Depends`, autoriza pelo port, chama **um** use case e mapeia o
result. O use case autoriza de novo; a autorização daqui é defesa em profundidade.

São duas superfícies (ADR 13.2.0001). `GET /subscription` é do dono, e o restaurante sai da
autorização (ADR 0.0.0005). As rotas `/platform/...` são do admin da plataforma, e o restaurante
é o recurso do endereço.

**Marcar pagamento é `PUT` no período pago**: repetir o pedido devolve a mesma assinatura, sem
estender de novo (ADR 13.1.0002).

Os provedores `_get_*` são só as chaves de `app.dependency_overrides`.
"""

from datetime import date
from typing import Annotated, Never

from fastapi import APIRouter, Depends

from restaurant_hub.features.billing.adapters.inbound.http.dependencies import (
    BillingAccessGuard,
    CurrentActor,
    validate_tenant_id,
)
from restaurant_hub.features.billing.adapters.inbound.http.schemas import (
    RecordPaymentRequest,
    SubscriptionResponse,
    to_amount,
)
from restaurant_hub.features.billing.application.dtos.commands import RecordPaymentCommand
from restaurant_hub.features.billing.application.dtos.queries import (
    GetSubscriptionQuery,
    ListSubscriptionsQuery,
)
from restaurant_hub.features.billing.application.ports.out.access_guard import (
    PERMISSION_MANAGE_TENANT,
)
from restaurant_hub.features.billing.application.use_cases.get_subscription import (
    GetSubscriptionUseCase,
)
from restaurant_hub.features.billing.application.use_cases.list_subscriptions import (
    ListSubscriptionsUseCase,
)
from restaurant_hub.features.billing.application.use_cases.record_payment import (
    RecordPaymentUseCase,
)

router = APIRouter(tags=["billing"])


def _not_wired(name: str) -> Never:
    raise RuntimeError(
        f"dependência {name!r} não foi conectada pelo composition root — "
        "veja wire_dependencies() e create_app()"
    )


def _get_get_subscription() -> GetSubscriptionUseCase:
    _not_wired("billing_get_subscription")


def _get_list_subscriptions() -> ListSubscriptionsUseCase:
    _not_wired("billing_list_subscriptions")


def _get_record_payment() -> RecordPaymentUseCase:
    _not_wired("billing_record_payment")


@router.get("/subscription", response_model=SubscriptionResponse)
def get_subscription(
    actor: CurrentActor,
    guard: BillingAccessGuard,
    use_case: Annotated[GetSubscriptionUseCase, Depends(_get_get_subscription)],
) -> SubscriptionResponse:
    """A assinatura do restaurante do dono."""
    scope = guard.authorize_tenant(actor, PERMISSION_MANAGE_TENANT)
    result = use_case.execute(GetSubscriptionQuery(actor=actor, tenant_id=scope.tenant_id))
    return SubscriptionResponse.from_result(result)


@router.get("/platform/subscriptions", response_model=list[SubscriptionResponse])
def list_subscriptions(
    actor: CurrentActor,
    guard: BillingAccessGuard,
    use_case: Annotated[ListSubscriptionsUseCase, Depends(_get_list_subscriptions)],
) -> list[SubscriptionResponse]:
    """A assinatura de todos os restaurantes, por nome."""
    guard.authorize_platform(actor)
    results = use_case.execute(ListSubscriptionsQuery(actor=actor))
    return [SubscriptionResponse.from_result(result) for result in results]


@router.put(
    "/platform/subscriptions/{tenant_id}/payments/{period_starts_on}",
    response_model=SubscriptionResponse,
)
def record_payment(  # noqa: PLR0913 — dois do endereço, o corpo e as três dependências
    tenant_id: str,
    period_starts_on: date,
    payload: RecordPaymentRequest,
    actor: CurrentActor,
    guard: BillingAccessGuard,
    use_case: Annotated[RecordPaymentUseCase, Depends(_get_record_payment)],
) -> SubscriptionResponse:
    """Marca o pagamento recebido por fora; 409 se o período já foi pago ou não é o próximo."""
    restaurant = validate_tenant_id(tenant_id)
    guard.authorize_platform(actor)
    result = use_case.execute(
        RecordPaymentCommand(
            actor=actor,
            tenant_id=restaurant,
            period_starts_on=period_starts_on,
            amount=to_amount(payload.amount),
            received_on=payload.received_on,
        )
    )
    return SubscriptionResponse.from_result(result)
