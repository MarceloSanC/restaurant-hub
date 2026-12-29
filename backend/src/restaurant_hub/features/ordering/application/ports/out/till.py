"""Port de saída: o caixa (o PDV) da unidade, dito no vocabulário de ordering (Stage 11.5).

- **L-TL1** — `is_connected` só lê o banco, e é o que se pergunta ao lançar o pedido.
- **L-TL2** — `send` chama a rede e pode levar um minuto: nunca dentro de uma transação, e só o
  comando agendado o chama. A falha volta na resposta, não como exceção.
- **L-TL3** — `NOT_SENT` e `REFUSED` afirmam que o pedido não entrou. Na dúvida, `UNKNOWN`.
"""

from dataclasses import dataclass
from decimal import Decimal
from enum import StrEnum
from typing import Protocol

from restaurant_hub.features.ordering.domain.value_objects.identifiers import (
    OrderId,
    TenantId,
    UnitId,
)
from restaurant_hub.features.ordering.domain.value_objects.till import TillProblem


@dataclass(frozen=True)
class TillLine:
    """Um item, pelo código no PDV."""

    pos_code: str
    unit_price: Decimal
    quantity: int


@dataclass(frozen=True)
class TillOrder:
    """O que vai ao caixa: sem o cliente e sem a observação, que é texto livre dele."""

    order_id: OrderId
    table_name: str
    lines: tuple[TillLine, ...]


class TillOutcome(StrEnum):
    """O que se sabe do pedido depois da tentativa (L-TL3)."""

    ACCEPTED = "accepted"
    NOT_SENT = "not_sent"
    REFUSED = "refused"
    UNKNOWN = "unknown"


@dataclass(frozen=True)
class TillAnswer:
    """A resposta: `till_order_id` só no aceito, `problem` só nos outros."""

    outcome: TillOutcome
    till_order_id: str | None = None
    problem: TillProblem | None = None


class Till(Protocol):
    """O caixa da unidade."""

    def is_connected(self, tenant_id: TenantId, unit_id: UnitId) -> bool:
        """Se os pedidos desta unidade vão ao PDV (L-TL1)."""
        ...

    def send(self, tenant_id: TenantId, unit_id: UnitId, order: TillOrder) -> TillAnswer:
        """Entrega o pedido, uma vez (L-TL2, L-TL3)."""
        ...
