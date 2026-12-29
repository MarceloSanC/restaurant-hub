"""Port de saída: entregar um pedido ao PDV do restaurante (Stage 11.5, ADR 11.5.0001).

Neutro: nada aqui é do Eyemobile. Outro PDV é outro adapter.

**As leis** (suíte de contrato, contra o fake e contra o adapter sobre um servidor local):

- **L-OI1 — a falha volta na resposta**, com o motivo de um conjunto fechado, e não como exceção.
- **L-OI2 — na dúvida, `UNKNOWN`**: `NOT_SENT` e `REFUSED` só quando se sabe que o pedido **não**
  entrou no PDV. Quem chama repete com segurança o `NOT_SENT`, e nunca o `UNKNOWN`.
- **L-OI3 — uma entrega por chamada**: o adapter não repete a gravação por conta própria.
- **L-OI4 — nenhuma chave, corpo ou endereço** aparece na resposta nem no log.
"""

from dataclasses import dataclass
from decimal import Decimal
from enum import StrEnum
from typing import Protocol

from restaurant_hub.features.pos.domain.value_objects.pos_credentials import PosCredentials


@dataclass(frozen=True)
class PosOrderLine:
    """Um item: o código no PDV, o preço de uma unidade e quantas são."""

    product_code: str
    unit_price: Decimal
    quantity: int


@dataclass(frozen=True)
class PosOrder:
    """O pedido a entregar. Não leva dado do cliente nem a observação dele.

    Attributes:
        reference: o nosso identificador, o mesmo em toda tentativa.
        label: como o caixa reconhece o pedido ("Mesa 12").
    """

    reference: str
    label: str
    lines: tuple[PosOrderLine, ...]


class IntakeOutcome(StrEnum):
    """O que se sabe do pedido depois da tentativa (L-OI2)."""

    ACCEPTED = "accepted"
    NOT_SENT = "not_sent"
    REFUSED = "refused"
    UNKNOWN = "unknown"


class IntakeProblem(StrEnum):
    """Por que não foi aceito."""

    UNAVAILABLE = "unavailable"
    BUSY = "busy"
    KEYS_REFUSED = "keys_refused"
    NOT_CONNECTED = "not_connected"
    NO_OPEN_EVENT = "no_open_event"
    REFUSED = "refused"
    ANSWER_LOST = "answer_lost"


@dataclass(frozen=True)
class IntakeAnswer:
    """A resposta: `pos_order_id` só no aceito, `problem` só nos outros."""

    outcome: IntakeOutcome
    pos_order_id: str | None = None
    problem: IntakeProblem | None = None


class OrderIntake(Protocol):
    """A entrada de pedidos do PDV."""

    def send(self, credentials: PosCredentials, shop_id: str, order: PosOrder) -> IntakeAnswer:
        """Entrega o pedido à loja, uma vez (L-OI1 a L-OI4)."""
        ...
