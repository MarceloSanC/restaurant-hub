"""Results do BC ordering — o que sai da camada application, sem entidade de domínio."""

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal

from restaurant_hub.features.ordering.application.ports.out.menu import MenuGroup
from restaurant_hub.features.ordering.domain.entities.dining_table import DiningTable
from restaurant_hub.features.ordering.domain.entities.order import Order
from restaurant_hub.features.ordering.domain.entities.table_service import TableService
from restaurant_hub.features.ordering.domain.entities.till_submission import TillSubmission
from restaurant_hub.features.ordering.domain.value_objects.identifiers import ProductId
from restaurant_hub.features.ordering.domain.value_objects.order_status import OrderStatus
from restaurant_hub.features.ordering.domain.value_objects.till import TillState


@dataclass(frozen=True)
class DiningTableResult:
    """Uma mesa; `code` é o que o QR code dela carrega."""

    table_id: str
    name: str
    code: str
    active: bool


@dataclass(frozen=True)
class TableServiceResult:
    """Um atendimento; `closed_by` e `closed_at` são `None` enquanto aberto."""

    service_id: str
    table_id: str
    opened_by: str
    opened_at: datetime
    closed_by: str | None
    closed_at: datetime | None


@dataclass(frozen=True)
class TableOverviewResult:
    """Uma mesa e o atendimento aberto nela, se houver."""

    table: DiningTableResult
    open_service: TableServiceResult | None


@dataclass(frozen=True)
class OrderItemResult:
    """Um item, com o nome e o preço do instante do pedido."""

    product_id: str
    name: str
    unit_price: Decimal
    quantity: int
    note: str | None
    total: Decimal


@dataclass(frozen=True)
class OrderResult:
    """Um pedido.

    Attributes:
        author_kind: `attendant` ou `table`.
        author_id: a conta do atendente; `None` quando foi a mesa.
        total: a soma dos itens, mesmo de pedido cancelado.
        status_changed_by: a conta que mudou o estado por último; `None` enquanto recebido.
        status_changed_at: quando.
        version: a versão a informar para mudar o estado.
        author_name: o nome do atendente, só nas leituras (ADR 0.0.0039); `None` sem nome.
    """

    order_id: str
    service_id: str
    table_id: str
    author_kind: str
    author_id: str | None
    items: tuple[OrderItemResult, ...]
    total: Decimal
    placed_at: datetime
    status: str
    status_changed_by: str | None
    status_changed_at: datetime | None
    version: int
    author_name: str | None = None


@dataclass(frozen=True)
class QueuedOrderResult:
    """Um pedido na fila da cozinha, com o nome da mesa a que vai."""

    table_name: str
    order: OrderResult


@dataclass(frozen=True)
class TableServiceDetailResult:
    """O atendimento, os pedidos dele e o total da conta, sem os cancelados."""

    service: TableServiceResult
    table_name: str
    orders: tuple[OrderResult, ...]
    total: Decimal


@dataclass(frozen=True)
class CustomerMenuResult:
    """O cardápio para o cliente; `visit_id` é `None` enquanto a equipe não abre a mesa."""

    table_name: str
    visit_id: str | None
    groups: tuple[MenuGroup, ...]


@dataclass(frozen=True)
class CustomerOrderItemResult:
    """Um item, como o cliente o vê."""

    name: str
    unit_price: Decimal
    quantity: int
    note: str | None
    total: Decimal


@dataclass(frozen=True)
class CustomerOrderResult:
    """Um pedido, como o cliente o vê: sem id, sem versão e sem nada de quem atende."""

    items: tuple[CustomerOrderItemResult, ...]
    total: Decimal
    placed_at: datetime
    status: str


@dataclass(frozen=True)
class CustomerOrdersResult:
    """Os pedidos do atendimento aberto e a conta dele, sem os cancelados."""

    table_name: str
    visit_id: str | None
    orders: tuple[CustomerOrderResult, ...]
    total: Decimal


@dataclass(frozen=True)
class TillOrderItemResult:
    """Um item, como se digita no caixa.

    Attributes:
        pos_code: o código de agora no PDV; `None` se o produto ainda não tem.
        left_out: `True` se o pedido foi ao PDV sem ele.
    """

    name: str
    pos_code: str | None
    unit_price: Decimal
    quantity: int
    total: Decimal
    left_out: bool


@dataclass(frozen=True)
class TillOrderResult:
    """Um pedido que a equipe precisa ver no caixa.

    Attributes:
        state: `TillState`; `task`: `TillTask`, ou `None` se só espera a próxima tentativa.
        problem: `TillProblem`; `None` quando o que falta é só cancelar lá.
        next_attempt_at: quando o comando tenta de novo, se vai tentar.
        till_order_id: o id do pedido no PDV, se ele confirmou.
        version: a versão a informar para acertar ou reenviar.
    """

    order_id: str
    service_id: str
    table_name: str
    placed_at: datetime
    order_status: str
    items: tuple[TillOrderItemResult, ...]
    total: Decimal
    state: str
    task: str | None
    problem: str | None
    attempts: int
    next_attempt_at: datetime | None
    till_order_id: str | None
    version: int


@dataclass(frozen=True)
class DueUnitResult:
    """O endereço de uma unidade com pedido por enviar."""

    tenant_id: str
    unit_id: str


@dataclass(frozen=True)
class SendDueOrdersResult:
    """Quantos pedidos entraram no PDV, quantos vão esperar e quantos uma pessoa tem de ver."""

    sent: int
    waiting: int
    to_check: int


def to_table_result(table: DiningTable) -> DiningTableResult:
    """`DiningTable` → result."""
    return DiningTableResult(
        table_id=table.id, name=table.name, code=table.code.value, active=table.active
    )


def to_service_result(service: TableService) -> TableServiceResult:
    """`TableService` → result."""
    return TableServiceResult(
        service_id=service.id,
        table_id=service.table_id,
        opened_by=service.opened_by,
        opened_at=service.opened_at,
        closed_by=service.closed_by,
        closed_at=service.closed_at,
    )


def to_order_result(order: Order) -> OrderResult:
    """`Order` → result."""
    change = order.last_change
    return OrderResult(
        order_id=order.id,
        service_id=order.service_id,
        table_id=order.table_id,
        author_kind=order.author.kind.value,
        author_id=order.author.user_id,
        items=tuple(
            OrderItemResult(
                product_id=item.product_id,
                name=item.name,
                unit_price=item.unit_price.amount,
                quantity=item.quantity,
                note=item.note,
                total=item.total,
            )
            for item in order.items
        ),
        total=order.total,
        placed_at=order.placed_at,
        status=order.status.value,
        status_changed_by=change.changed_by if change is not None else None,
        status_changed_at=change.changed_at if change is not None else None,
        version=order.version,
    )


def to_customer_order_result(order: Order) -> CustomerOrderResult:
    """`Order` → result do cliente."""
    return CustomerOrderResult(
        items=tuple(
            CustomerOrderItemResult(
                name=item.name,
                unit_price=item.unit_price.amount,
                quantity=item.quantity,
                note=item.note,
                total=item.total,
            )
            for item in order.items
        ),
        total=order.total,
        placed_at=order.placed_at,
        status=order.status.value,
    )


@dataclass(frozen=True)
class TillSendingResult:
    """Se o pedido lançado agora na unidade vai sozinho ao caixa."""

    sends_orders: bool


def to_till_order_result(
    submission: TillSubmission, order: Order, table_name: str, codes: Mapping[ProductId, str]
) -> TillOrderResult:
    """O envio e o pedido dele → result."""
    task = submission.task(cancelled=order.status is OrderStatus.CANCELLED)
    return TillOrderResult(
        order_id=order.id,
        service_id=order.service_id,
        table_name=table_name,
        placed_at=order.placed_at,
        order_status=order.status.value,
        items=tuple(
            TillOrderItemResult(
                name=item.name,
                pos_code=codes.get(item.product_id),
                unit_price=item.unit_price.amount,
                quantity=item.quantity,
                total=item.total,
                left_out=position in submission.left_out,
            )
            for position, item in enumerate(order.items, start=1)
        ),
        total=order.total,
        state=submission.state.value,
        task=task.value if task is not None else None,
        problem=submission.problem.value if submission.problem is not None else None,
        attempts=submission.attempts,
        next_attempt_at=submission.due_at if submission.state is TillState.PENDING else None,
        till_order_id=submission.till_order_id,
        version=submission.version,
    )
