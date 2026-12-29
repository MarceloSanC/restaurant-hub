"""Commands do BC delivery. `actor` e todo dado pessoal ficam fora do `repr` (ADR 12.1.0002)."""

from dataclasses import dataclass, field
from decimal import Decimal

from restaurant_hub.features.delivery.application.ports.out.access_guard import Actor
from restaurant_hub.features.delivery.domain.value_objects.delivery_status import (
    NotDeliveredReason,
)
from restaurant_hub.features.delivery.domain.value_objects.identifiers import (
    CourierId,
    DeliveryId,
    TenantId,
    UnitId,
)


@dataclass(frozen=True)
class CreateCourierCommand:
    """Cadastra um entregador, que nasce ativo."""

    actor: Actor = field(repr=False)
    tenant_id: TenantId
    unit_id: UnitId
    name: str = field(repr=False)
    phone: str = field(repr=False)


@dataclass(frozen=True)
class UpdateCourierCommand:
    """Substitui o cadastro inteiro sobre a versão vista; é também como se desativa e reativa."""

    actor: Actor = field(repr=False)
    tenant_id: TenantId
    unit_id: UnitId
    courier_id: CourierId
    name: str = field(repr=False)
    phone: str = field(repr=False)
    active: bool
    expected_version: int


@dataclass(frozen=True)
class DeliveryDetails:
    """O que se digita numa entrega, ao criar e ao corrigir."""

    customer_name: str = field(repr=False)
    address: str = field(repr=False)
    customer_phone: str | None = field(repr=False)
    amount_due: Decimal
    note: str | None = field(repr=False)


@dataclass(frozen=True)
class CreateDeliveryCommand:
    """Digita uma entrega, que nasce pendente."""

    actor: Actor = field(repr=False)
    tenant_id: TenantId
    unit_id: UnitId
    details: DeliveryDetails


@dataclass(frozen=True)
class UpdateDeliveryCommand:
    """Corrige os dados de uma entrega não encerrada, sobre a versão vista."""

    actor: Actor = field(repr=False)
    tenant_id: TenantId
    unit_id: UnitId
    delivery_id: DeliveryId
    details: DeliveryDetails
    expected_version: int


@dataclass(frozen=True)
class DispatchDeliveryCommand:
    """Pendente → em rota, com o entregador."""

    actor: Actor = field(repr=False)
    tenant_id: TenantId
    unit_id: UnitId
    delivery_id: DeliveryId
    courier_id: CourierId
    expected_version: int


@dataclass(frozen=True)
class CompleteDeliveryCommand:
    """Em rota → entregue."""

    actor: Actor = field(repr=False)
    tenant_id: TenantId
    unit_id: UnitId
    delivery_id: DeliveryId
    expected_version: int


@dataclass(frozen=True)
class FailDeliveryCommand:
    """Pendente ou em rota → não entregue, com o motivo."""

    actor: Actor = field(repr=False)
    tenant_id: TenantId
    unit_id: UnitId
    delivery_id: DeliveryId
    reason: NotDeliveredReason
    expected_version: int
