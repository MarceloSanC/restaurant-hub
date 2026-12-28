"""Queries do BC billing."""

from dataclasses import dataclass, field

from restaurant_hub.features.billing.application.ports.out.access_guard import Actor
from restaurant_hub.features.billing.domain.value_objects.identifiers import TenantId


@dataclass(frozen=True)
class GetSubscriptionQuery:
    """O dono vê a assinatura do restaurante dele."""

    actor: Actor = field(repr=False)
    tenant_id: TenantId


@dataclass(frozen=True)
class ListSubscriptionsQuery:
    """O admin da plataforma lista a assinatura de todos os restaurantes."""

    actor: Actor = field(repr=False)
