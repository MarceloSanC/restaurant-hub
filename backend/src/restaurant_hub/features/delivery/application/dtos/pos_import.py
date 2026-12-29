"""Command e results da importação dos pedidos do PDV (Stage 12.5).

Módulo próprio, na regra dos vizinhos: dado pessoal fora do `repr` (ADR 12.1.0002).
"""

from dataclasses import dataclass, field
from datetime import date, datetime
from enum import StrEnum

from restaurant_hub.features.delivery.application.dtos.results import DeliveryResult
from restaurant_hub.features.delivery.application.ports.out.access_guard import Actor
from restaurant_hub.features.delivery.domain.value_objects.identifiers import TenantId, UnitId


@dataclass(frozen=True)
class ImportPosOrdersCommand:
    """Traz os pedidos de entrega própria de um dia; sem `day`, hoje na unidade."""

    actor: Actor = field(repr=False)
    tenant_id: TenantId
    unit_id: UnitId
    day: date | None


class SkippedOrderReason(StrEnum):
    """Por que um pedido não virou entrega. Corrigido no PDV, ele entra na próxima vez."""

    ADDRESS_MISSING = "address_missing"
    ADDRESS_TOO_LONG = "address_too_long"
    CUSTOMER_NAME_MISSING = "customer_name_missing"
    AWAITING_PAYMENT = "awaiting_payment"
    INVALID_DATA = "invalid_data"


@dataclass(frozen=True)
class SkippedOrderResult:
    """Um pedido que ficou de fora; a hora e o nome são para a pessoa achá-lo no PDV."""

    order_id: str
    ordered_at: datetime
    customer_name: str | None = field(repr=False)
    reason: SkippedOrderReason


@dataclass(frozen=True)
class PosOrdersImportResult:
    """O que a importação fez.

    Attributes:
        day: o dia dos pedidos, no calendário da unidade.
        imported: as entregas criadas agora, pendentes.
        cancelled: as pendentes encerradas porque a venda foi cancelada no PDV.
        cancelled_after_leaving: as que já tinham saído quando a venda foi cancelada; não mudaram.
        skipped: os pedidos que ficaram de fora.
    """

    day: date
    imported: tuple[DeliveryResult, ...]
    cancelled: tuple[DeliveryResult, ...]
    cancelled_after_leaving: tuple[DeliveryResult, ...]
    skipped: tuple[SkippedOrderResult, ...]
