"""Entidade `TableService`: o atendimento de uma mesa, de quando abre até a conta.

Quem abre é o atendente, e é isso que impede pedido falso pelo QR code de uma mesa vazia. Os
pedidos penduram nele, e só enquanto está aberto. **Uma mesa tem no máximo um aberto**: quem
garante é o repositório, porque a regra é sobre o conjunto gravado.

Pagamento e divisão de conta não são daqui. Entidade **frozen**, igualdade por identidade.
"""

import dataclasses
from dataclasses import dataclass
from datetime import datetime

from restaurant_hub.features.ordering.domain.entities.order import Order
from restaurant_hub.features.ordering.domain.exceptions.errors import (
    InvalidIdentifierError,
    InvalidTableServiceError,
    PendingOrdersError,
    TableServiceClosedError,
)
from restaurant_hub.features.ordering.domain.value_objects.identifiers import (
    DiningTableId,
    OrderId,
    TableServiceId,
    TenantId,
    UnitId,
)
from restaurant_hub.features.ordering.domain.value_objects.order_author import OrderAuthor
from restaurant_hub.features.ordering.domain.value_objects.order_item import OrderItem


@dataclass(frozen=True, eq=False)
class TableService:
    """Atendimento de uma mesa.

    Attributes:
        id: identidade do atendimento.
        tenant_id: o restaurante dono.
        unit_id: a unidade da mesa.
        table_id: a mesa.
        opened_by: a conta de quem abriu.
        opened_at: quando abriu.
        closed_by: a conta de quem encerrou; `None` enquanto aberto.
        closed_at: quando encerrou; `None` enquanto aberto.
    """

    id: TableServiceId
    tenant_id: TenantId
    unit_id: UnitId
    table_id: DiningTableId
    opened_by: str
    opened_at: datetime
    closed_by: str | None = None
    closed_at: datetime | None = None

    def __post_init__(self) -> None:
        for value, entity in (
            (self.id, "atendimento"),
            (self.tenant_id, "restaurante do atendimento"),
            (self.unit_id, "unidade do atendimento"),
            (self.table_id, "mesa do atendimento"),
        ):
            if not value.strip():
                raise InvalidIdentifierError(entity)
        if not self.opened_by.strip():
            raise InvalidTableServiceError("aberto sem autor")
        if self.opened_at.tzinfo is None:
            raise InvalidTableServiceError("instante de abertura sem fuso")
        if (self.closed_by is None) != (self.closed_at is None):
            raise InvalidTableServiceError("o encerramento leva autor e instante, os dois")
        if self.closed_by is not None and not self.closed_by.strip():
            raise InvalidTableServiceError("encerrado sem autor")
        if self.closed_at is not None and self.closed_at.tzinfo is None:
            raise InvalidTableServiceError("instante de encerramento sem fuso")

    @property
    def is_open(self) -> bool:
        """True enquanto a mesa está em atendimento."""
        return self.closed_at is None

    def place_order(
        self,
        order_id: OrderId,
        *,
        author: OrderAuthor,
        items: tuple[OrderItem, ...],
        at: datetime,
        request_key: str | None = None,
    ) -> Order:
        """Um pedido novo deste atendimento.

        Raises:
            TableServiceClosedError: a conta já foi encerrada.
            InvalidOrderError: nenhum item, ou itens demais.
        """
        self._require_open()
        return Order(
            id=order_id,
            tenant_id=self.tenant_id,
            unit_id=self.unit_id,
            service_id=self.id,
            table_id=self.table_id,
            author=author,
            items=items,
            placed_at=at,
            request_key=request_key,
        )

    def close(self, *, by: str, at: datetime, pending_orders: int) -> "TableService":
        """O atendimento encerrado.

        Raises:
            TableServiceClosedError: já estava encerrado.
            PendingOrdersError: há pedido por entregar.
        """
        self._require_open()
        if pending_orders:
            raise PendingOrdersError(pending_orders)
        return dataclasses.replace(self, closed_by=by, closed_at=at)

    def _require_open(self) -> None:
        if not self.is_open:
            raise TableServiceClosedError(self.id)

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, TableService):
            return NotImplemented
        return self.id == other.id

    def __hash__(self) -> int:
        return hash(self.id)
