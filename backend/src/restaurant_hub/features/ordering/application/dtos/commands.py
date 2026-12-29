"""Commands do BC ordering.

Os da equipe levam o ator, que o use case autoriza de novo. Os do cliente levam a
`TableCredential`: nem restaurante, nem unidade, nem mesa (ADR 11.4.0001).
"""

from dataclasses import dataclass, field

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
from restaurant_hub.features.ordering.domain.value_objects.till import TillTask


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
    """Um item pedido; o nome e o preço são do cardápio, e quem pede não os informa."""

    product_id: ProductId
    quantity: int
    note: str | None = field(default=None, repr=False)


@dataclass(frozen=True)
class PlaceOrderCommand:
    """Lançar um pedido no atendimento; o autor é o ator autenticado.

    `request_key` é a chave que a tela deu a este envio e repete se precisar reenviá-lo.
    """

    actor: Actor
    tenant_id: TenantId
    unit_id: UnitId
    service_id: TableServiceId
    lines: tuple[OrderLine, ...]
    request_key: str | None = None


@dataclass(frozen=True)
class ChangeOrderStatusCommand:
    """Passar o pedido para `status`, sobre a versão que a pessoa viu."""

    actor: Actor
    tenant_id: TenantId
    unit_id: UnitId
    order_id: OrderId
    status: OrderStatus
    expected_version: int


@dataclass(frozen=True)
class TableCredential:
    """O que quem não tem login apresenta. O `repr` não mostra nada, para não parar em log.

    Attributes:
        code: o código da mesa, como veio; quem o confere é `TableAccess`.
        origin: o endereço de rede de onde a requisição chegou, só para o limite.
    """

    code: str = field(repr=False)
    origin: str = field(repr=False)


@dataclass(frozen=True)
class PlaceCustomerOrderCommand:
    """O pedido do cliente, da mesa.

    Attributes:
        credential: o código da mesa e a origem.
        visit_id: o atendimento que o cliente viu na tela; se já é outro, o pedido é recusado.
        request_key: a chave que o celular deu a este envio e repete se precisar reenviá-lo.
        lines: o que foi pedido.
    """

    credential: TableCredential
    visit_id: TableServiceId
    request_key: str
    lines: tuple[OrderLine, ...]


@dataclass(frozen=True)
class SettleTillOrderCommand:
    """Dizer que se fez no caixa o que faltava, sobre a versão que a pessoa viu."""

    actor: Actor
    tenant_id: TenantId
    unit_id: UnitId
    order_id: OrderId
    task: TillTask
    expected_version: int


@dataclass(frozen=True)
class HoldTillOrderCommand:
    """Tirar da fila do caixa o pedido que alguém vai digitar."""

    actor: Actor
    tenant_id: TenantId
    unit_id: UnitId
    order_id: OrderId
    expected_version: int


@dataclass(frozen=True)
class ResendTillOrderCommand:
    """Enviar de novo ao caixa, depois de conferir que o pedido não está lá."""

    actor: Actor
    tenant_id: TenantId
    unit_id: UnitId
    order_id: OrderId
    expected_version: int


@dataclass(frozen=True)
class SendDueOrdersCommand:
    """Levar ao PDV os pedidos da unidade que estão na hora (o comando agendado)."""

    actor: Actor
    tenant_id: TenantId
    unit_id: UnitId
