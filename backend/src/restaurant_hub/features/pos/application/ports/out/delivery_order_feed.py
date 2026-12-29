"""Port de saída: os pedidos de entrega própria do PDV (Stage 12.5, ADR 12.5.0001).

Separado de `SalesFeed` de propósito: aquele nunca devolve nada do cliente final (L-FD5), e este
existe para devolver o pouco que a entrega guarda (ADR 12.1.0002). Só lê; nada é gravado no PDV.

**As leis** (suíte de contrato, contra o fake e o adapter do Eyemobile):

- **L-DF1 — só a entrega própria da loja**: pedido de aplicativo, de balcão, de mesa ou de outra
  loja não sai daqui.
- **L-DF2 — o intervalo é `[start, end)` do registro do pedido**, e cada pedido vem uma vez, em
  ordem de registro.
- **L-DF3 — tudo ou erro**, como L-FD4: a leitura que não se completa levanta.
- **L-DF4 — só o que a entrega guarda**: nome, telefone, endereço e observação. Nenhum deles
  aparece em `repr`, em mensagem de erro nem em log.
- **L-DF5 — loja que não existe na conta é `SalesFeedShopNotFoundError`**, como L-FD6.
"""

from dataclasses import dataclass, field
from datetime import datetime, tzinfo
from decimal import Decimal
from enum import StrEnum
from typing import Protocol

from restaurant_hub.features.pos.domain.value_objects.pos_credentials import PosCredentials


class DeliveryOrderState(StrEnum):
    """O que o PDV diz do pedido, no que interessa à entrega."""

    OPEN = "open"
    AWAITING_PAYMENT = "awaiting_payment"
    CANCELLED = "cancelled"


@dataclass(frozen=True)
class FeedDeliveryOrder:
    """Um pedido de entrega própria.

    Attributes:
        order_id: o identificador no PDV.
        ordered_at: quando foi registrado, em UTC.
        scheduled_for: a hora combinada, em UTC, se é pedido agendado.
        amount: a soma dos itens que não foram cancelados. **Não se sabe se já foi pago**, e a taxa
            de entrega só entra se for um item.
        customer_name: quem recebe; ausente se o PDV não o tem.
        address: o endereço numa linha; ausente se o PDV não tem a rua.
        note: a observação de entrega, e não a do preparo.
    """

    order_id: str
    ordered_at: datetime
    scheduled_for: datetime | None
    state: DeliveryOrderState
    amount: Decimal
    customer_name: str | None = field(repr=False)
    customer_phone: str | None = field(repr=False)
    address: str | None = field(repr=False)
    note: str | None = field(repr=False)


class DeliveryOrderFeed(Protocol):
    """Lê os pedidos com as chaves do restaurante."""

    def read_delivery_orders(
        self,
        credentials: PosCredentials,
        shop_id: str,
        start: datetime,
        end: datetime,
        timezone: tzinfo,
    ) -> tuple[FeedDeliveryOrder, ...]:
        """Os pedidos da loja registrados em `[start, end)` (L-DF1, L-DF2).

        `timezone` é o relógio da loja, para a hora que o PDV mandar sem fuso.

        Raises:
            SalesFeedShopNotFoundError: a loja não existe na conta (L-DF5).
            SalesFeedError: o PDV recusou as chaves, não respondeu ou respondeu torto (L-DF3).
        """
        ...
