"""Os estados da entrega e os motivos de uma entrega não feita (ADR 12.1.0001)."""

from enum import StrEnum


class DeliveryStatus(StrEnum):
    """Pendente → em rota → entregue ou não entregue; as duas últimas são finais."""

    PENDING = "pending"
    EN_ROUTE = "en_route"
    DELIVERED = "delivered"
    NOT_DELIVERED = "not_delivered"

    @property
    def is_finished(self) -> bool:
        """`True` se a entrega não muda mais."""
        return self in (DeliveryStatus.DELIVERED, DeliveryStatus.NOT_DELIVERED)


class NotDeliveredReason(StrEnum):
    """Por que não foi entregue. Lista fechada: texto livre guardaria dado do cliente."""

    CUSTOMER_ABSENT = "customer_absent"
    ADDRESS_NOT_FOUND = "address_not_found"
    CUSTOMER_REFUSED = "customer_refused"
    CANCELLED = "cancelled"
    OTHER = "other"
