"""Commands do BC ordering. Todos levam o ator: o use case autoriza de novo."""

from dataclasses import dataclass
from decimal import Decimal

from restaurant_hub.features.ordering.application.ports.out.access_guard import Actor
from restaurant_hub.features.ordering.domain.value_objects.identifiers import (
    DiningTableId,
    OrderId,
    ProductId,
    TableServiceId,
    TenantId,
    UnitId,
)
from restaurant_hub.features.ordering.domain.value_objects.order_status import OrderStatus


@dataclass(frozen=True)
class CreateTableCommand:
    """Cadastrar uma mesa na unidade."""

    actor: Actor
    tenant_id: TenantId
    unit_id: UnitId
    name: str


@dataclass(frozen=True)
class UpdateTableCommand:
    """Renomear, desativar ou reativar uma mesa; `None` deixa como está."""

    actor: Actor
    tenant_id: TenantId
    unit_id: UnitId
    table_id: DiningTableId
    name: str | None = None
    active: bool | None = None


@dataclass(frozen=True)
class RotateTableCodeCommand:
    """Trocar o código da mesa; o QR code impresso deixa de valer."""

    actor: Actor
    tenant_id: TenantId
    unit_id: UnitId
    table_id: DiningTableId


@dataclass(frozen=True)
class OpenTableServiceCommand:
    """Abrir o atendimento de uma mesa."""

    actor: Actor
    tenant_id: TenantId
    unit_id: UnitId
    table_id: DiningTableId


@dataclass(frozen=True)
class CloseTableServiceCommand:
    """Encerrar o atendimento, na conta."""

    actor: Actor
    tenant_id: TenantId
    unit_id: UnitId
    service_id: TableServiceId


@dataclass(frozen=True)
class OrderLine:
    """Um item pedido. Nome e preço são os informados, até a Stage 11.4 lê-los do cardápio."""

    product_id: ProductId
    name: str
    unit_price: Decimal
    quantity: int
    note: str | None = None


@dataclass(frozen=True)
class PlaceOrderCommand:
    """Lançar um pedido no atendimento; o autor é o ator autenticado."""

    actor: Actor
    tenant_id: TenantId
    unit_id: UnitId
    service_id: TableServiceId
    lines: tuple[OrderLine, ...]


@dataclass(frozen=True)
class ChangeOrderStatusCommand:
    """Passar o pedido para `status`, sobre a versão que a pessoa viu."""

    actor: Actor
    tenant_id: TenantId
    unit_id: UnitId
    order_id: OrderId
    status: OrderStatus
    expected_version: int
