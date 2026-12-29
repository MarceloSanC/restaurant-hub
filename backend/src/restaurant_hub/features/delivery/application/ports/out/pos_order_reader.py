"""Port de saída: os pedidos de entrega própria do PDV da unidade (Stage 12.5, ADR 12.5.0001).

Só lê, e nada do PDV é gravado por aqui. A falha vem em quatro erros de aplicação, conforme quem a
resolve: `PosKeysNeededError`, `PosShopNeededError`, `PosUnavailableError` e
`PosUnexpectedAnswerError`. Nenhuma mensagem leva dado do cliente (ADR 12.1.0002).
"""

from dataclasses import dataclass, field
from datetime import datetime, tzinfo
from decimal import Decimal
from enum import StrEnum
from typing import Protocol

from restaurant_hub.features.delivery.domain.value_objects.identifiers import TenantId, UnitId


class PosOrderState(StrEnum):
    """O que o PDV diz do pedido, no que interessa à entrega."""

    OPEN = "open"
    AWAITING_PAYMENT = "awaiting_payment"
    CANCELLED = "cancelled"


@dataclass(frozen=True)
class PosOrder:
    """Um pedido de entrega própria, como o PDV o tem.

    Attributes:
        ordered_at: quando foi registrado no PDV.
        scheduled_for: a hora combinada, se é pedido agendado.
        amount: a soma dos itens; o PDV não diz se já foi pago.
    """

    order_id: str
    ordered_at: datetime
    scheduled_for: datetime | None
    state: PosOrderState
    amount: Decimal
    customer_name: str | None = field(repr=False)
    customer_phone: str | None = field(repr=False)
    address: str | None = field(repr=False)
    note: str | None = field(repr=False)


class PosOrderReader(Protocol):
    """Consulta o PDV na hora."""

    def list_orders(
        self,
        tenant_id: TenantId,
        unit_id: UnitId,
        start: datetime,
        end: datetime,
        timezone: tzinfo,
    ) -> tuple[PosOrder, ...]:
        """Os pedidos da unidade registrados em `[start, end)`, em ordem, ou a falha inteira."""
        ...
