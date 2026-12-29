"""Value object `OrderStatus` e as passagens permitidas entre os estados.

    recebido → em preparo → pronto → entregue
        └──────────┴──────────┴──→ cancelado

Um passo de cada vez e sem volta. Entregue e cancelado são finais; os outros três são os
**pendentes**, que formam a fila da cozinha e impedem encerrar o atendimento.
"""

from enum import StrEnum
from typing import Final

from restaurant_hub.features.ordering.domain.exceptions.errors import InvalidStatusTransitionError


class OrderStatus(StrEnum):
    """Estado do pedido."""

    RECEIVED = "received"
    PREPARING = "preparing"
    READY = "ready"
    DELIVERED = "delivered"
    CANCELLED = "cancelled"

    @property
    def is_pending(self) -> bool:
        """True se ainda falta algo: o pedido está na fila."""
        return bool(_NEXT[self])

    def next(self, target: "OrderStatus") -> "OrderStatus":
        """O estado `target`, se ele se alcança daqui.

        Raises:
            InvalidStatusTransitionError: não se alcança, inclusive o próprio estado atual.
        """
        if target not in _NEXT[self]:
            raise InvalidStatusTransitionError(self.value, target.value)
        return target


# Total sobre os estados: estado novo sem entrada aqui quebra o teste.
_NEXT: Final[dict[OrderStatus, frozenset[OrderStatus]]] = {
    OrderStatus.RECEIVED: frozenset({OrderStatus.PREPARING, OrderStatus.CANCELLED}),
    OrderStatus.PREPARING: frozenset({OrderStatus.READY, OrderStatus.CANCELLED}),
    OrderStatus.READY: frozenset({OrderStatus.DELIVERED, OrderStatus.CANCELLED}),
    OrderStatus.DELIVERED: frozenset(),
    OrderStatus.CANCELLED: frozenset(),
}

PENDING_STATUSES: Final = tuple(status for status in OrderStatus if status.is_pending)
