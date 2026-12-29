"""Queries do BC delivery."""

from dataclasses import dataclass, field
from datetime import date

from restaurant_hub.features.delivery.application.dtos.commands import CourierCredential
from restaurant_hub.features.delivery.application.ports.out.access_guard import Actor
from restaurant_hub.features.delivery.domain.value_objects.identifiers import (
    RunId,
    TenantId,
    UnitId,
)


@dataclass(frozen=True)
class ListCouriersQuery:
    """Os entregadores da unidade; os desativados só quando pedidos."""

    actor: Actor = field(repr=False)
    tenant_id: TenantId
    unit_id: UnitId
    include_inactive: bool


@dataclass(frozen=True)
class ListDeliveriesQuery:
    """As entregas digitadas num dia da unidade; `day` ausente é hoje, no relógio dela."""

    actor: Actor = field(repr=False)
    tenant_id: TenantId
    unit_id: UnitId
    day: date | None


@dataclass(frozen=True)
class ListRunsQuery:
    """As saídas abertas num dia da unidade; `day` ausente é hoje, no relógio dela."""

    actor: Actor = field(repr=False)
    tenant_id: TenantId
    unit_id: UnitId
    day: date | None


@dataclass(frozen=True)
class GetRunQuery:
    """Uma saída da unidade."""

    actor: Actor = field(repr=False)
    tenant_id: TenantId
    unit_id: UnitId
    run_id: RunId


@dataclass(frozen=True)
class GetCourierLinkQuery:
    """Se a saída tem um link valendo."""

    actor: Actor = field(repr=False)
    tenant_id: TenantId
    unit_id: UnitId
    run_id: RunId


@dataclass(frozen=True)
class GetCourierRunQuery:
    """A saída do link, para o entregador sem login."""

    credential: CourierCredential
