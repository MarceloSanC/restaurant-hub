"""Entidade `Order`: o que uma mesa pediu de uma vez, e em que ponto está.

Raiz de agregado, com os itens dentro. **Os itens não mudam**: quem quer mais faz outro pedido, e
quem desistiu cancela. Só o estado anda (`move_to`), e cada passo sobe a versão, que é o que
impede duas pessoas de mudarem o mesmo pedido sem se verem.

Entidade **frozen**, revalidada também na leitura do banco. Igualdade por identidade.
"""

import dataclasses
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from typing import Final

from restaurant_hub.features.ordering.domain.exceptions.errors import (
    InvalidIdentifierError,
    InvalidOrderError,
)
from restaurant_hub.features.ordering.domain.value_objects._text import text_defect
from restaurant_hub.features.ordering.domain.value_objects.identifiers import (
    DiningTableId,
    OrderId,
    TableServiceId,
    TenantId,
    UnitId,
)
from restaurant_hub.features.ordering.domain.value_objects.order_author import OrderAuthor
from restaurant_hub.features.ordering.domain.value_objects.order_item import OrderItem
from restaurant_hub.features.ordering.domain.value_objects.order_status import OrderStatus

FIRST_VERSION: Final = 1
MAX_ORDER_ITEMS: Final = 50
MAX_REQUEST_KEY_LENGTH: Final = 64


@dataclass(frozen=True)
class StatusChange:
    """Quem mudou o estado pela última vez, e quando."""

    changed_by: str
    changed_at: datetime

    def __post_init__(self) -> None:
        if not self.changed_by.strip():
            raise InvalidOrderError("mudança de estado sem autor")
        if self.changed_at.tzinfo is None:
            raise InvalidOrderError("mudança de estado com instante sem fuso")


@dataclass(frozen=True, eq=False)
class Order:
    """Pedido de um atendimento.

    Attributes:
        id: identidade do pedido.
        tenant_id: o restaurante dono.
        unit_id: a unidade cuja cozinha o prepara.
        service_id: o atendimento a que pertence.
        table_id: a mesa do atendimento, repetida aqui para a cozinha saber aonde levar.
        author: quem pediu.
        items: de 1 a 50 itens, na ordem em que foram ditos.
        placed_at: quando foi feito; é a ordem da fila.
        status: em que ponto está.
        last_change: a última mudança de estado; `None` enquanto só foi recebido.
        version: a versão gravada, para a mudança concorrente.
        request_key: a chave que o celular do cliente deu ao envio, para a repetição dele não
            virar outro pedido; `None` no lançado pelo atendente.
    """

    id: OrderId
    tenant_id: TenantId
    unit_id: UnitId
    service_id: TableServiceId
    table_id: DiningTableId
    author: OrderAuthor
    items: tuple[OrderItem, ...]
    placed_at: datetime
    status: OrderStatus = OrderStatus.RECEIVED
    last_change: StatusChange | None = None
    version: int = FIRST_VERSION
    request_key: str | None = None

    def __post_init__(self) -> None:
        for value, entity in (
            (self.id, "pedido"),
            (self.tenant_id, "restaurante do pedido"),
            (self.unit_id, "unidade do pedido"),
            (self.service_id, "atendimento do pedido"),
            (self.table_id, "mesa do pedido"),
        ):
            if not value.strip():
                raise InvalidIdentifierError(entity)
        if not 1 <= len(self.items) <= MAX_ORDER_ITEMS:
            raise InvalidOrderError(f"um pedido tem de 1 a {MAX_ORDER_ITEMS} itens")
        if self.placed_at.tzinfo is None:
            raise InvalidOrderError("instante do pedido sem fuso")
        if (self.status is OrderStatus.RECEIVED) != (self.last_change is None):
            raise InvalidOrderError("só o pedido recém-recebido não tem mudança de estado")
        if (self.status is OrderStatus.RECEIVED) != (self.version == FIRST_VERSION):
            raise InvalidOrderError(f"versão {self.version} não cabe em {self.status.value!r}")
        if self.request_key is not None:
            defect = text_defect(self.request_key, MAX_REQUEST_KEY_LENGTH)
            if defect is not None:
                raise InvalidOrderError(f"a chave do envio {defect}")

    @property
    def total(self) -> Decimal:
        """A soma dos itens."""
        return sum((item.total for item in self.items), Decimal("0.00"))

    @property
    def amount_due(self) -> Decimal:
        """O que o pedido soma na conta: cancelado não se cobra."""
        return Decimal("0.00") if self.status is OrderStatus.CANCELLED else self.total

    def move_to(self, target: OrderStatus, *, by: str, at: datetime) -> "Order":
        """O pedido no estado `target`, na versão seguinte.

        Raises:
            InvalidStatusTransitionError: `target` não se alcança do estado atual.
        """
        return dataclasses.replace(
            self,
            status=self.status.next(target),
            last_change=StatusChange(by, at),
            version=self.version + 1,
        )

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, Order):
            return NotImplemented
        return self.id == other.id

    def __hash__(self) -> int:
        return hash(self.id)
