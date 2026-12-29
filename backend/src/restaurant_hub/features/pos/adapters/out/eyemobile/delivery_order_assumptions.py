"""As suposições sobre os **pedidos** do Eyemobile (Stage 12.5), ao lado das de `assumptions.py`.

O que a especificação 1.10.0 diz: `delivery_type` 2 é entrega (0 é tag, 1 é retirada) e `provider`
0 é o próprio Eyemobile (1 é o iFood). É o que separa a entrega própria, e não é palpite. O resto,
abaixo, é: a letra e o número são os de `docs/domain/pos/daily-sales.md` §8, que a chave real
confirma (Stage 10.6).
"""

from collections.abc import Iterable, Mapping, Sequence
from datetime import UTC, datetime, timedelta, tzinfo
from itertools import accumulate
from typing import Any, Final

from restaurant_hub.features.pos.application.ports.out.delivery_order_feed import (
    DeliveryOrderState,
)

# Da especificação. Que o pedido de outro aplicativo não venha com `provider` 0 é **P1**: ela só
# lista os dois valores, e um pedido redigitado no caixa seria indistinguível.
DELIVERY: Final = 2
OWN_PROVIDER: Final = 0

# **P2** — `GET /orders` não tem filtro nem ordem documentada. Supõe-se do mais novo para o mais
# antigo, e só se para de ler com indício disso (`reached_the_past`): tantos pedidos seguidos
# anteriores ao intervalo, e nenhum fora do lugar por mais que a folga. A folga é para o pedido que
# foi aberto antes e só recebeu o primeiro item depois.
_EVIDENCE: Final = 8
_SLACK: Final = timedelta(hours=1)

# **P3** — o pedido não tem hora própria nem situação: são as dos itens.
_AWAITING_PAYMENT: Final = 4
# 5 rejeitado, 6 cancelado pelo cliente, 7 pagamento rejeitado, 8 cancelado pelo operador.
CANCELLED_ITEM: Final = frozenset({5, 6, 7, 8})


def reached_the_past(sampled: Sequence[datetime], start: datetime) -> bool:
    """**P2** — se as horas lidas até aqui, na ordem da lista, provam que o resto é anterior.

    `sampled` são os pedidos da loja pedida, e só dela: a lista pode vir agrupada por loja, e a
    ordem de uma não diz nada da outra.
    """
    if len(sampled) < _EVIDENCE or any(at >= start for at in sampled[-_EVIDENCE:]):
        return False
    oldest = accumulate(sampled, min)
    in_place = all(at - floor <= _SLACK for at, floor in zip(sampled, oldest, strict=True))
    return in_place and sampled[0] - sampled[-1] > _SLACK


def order_state(item_statuses: Iterable[object]) -> DeliveryOrderState:
    """**P3** — cancelado é o pedido com todos os itens cancelados ou rejeitados.

    O item "entregue" (3) ou "coletado" (9) não encerra a entrega: não se sabe se fala da cozinha
    ou da porta do cliente.
    """
    alive = [status for status in item_statuses if status not in CANCELLED_ITEM]
    if not alive:
        return DeliveryOrderState.CANCELLED
    if _AWAITING_PAYMENT in alive:
        return DeliveryOrderState.AWAITING_PAYMENT
    return DeliveryOrderState.OPEN


def ordered_at(items: Iterable[Mapping[str, Any]], zone: tzinfo) -> datetime | None:
    """**P3** — o pedido foi registrado quando o primeiro item dele foi."""
    moments = (moment(item.get("registered_time"), zone) for item in items)
    return min((found for found in moments if found is not None), default=None)


def moment(raw: object, zone: tzinfo) -> datetime | None:
    """**P4** — a hora sem fuso é a do relógio da loja."""
    if not isinstance(raw, str):
        return None
    try:
        parsed = datetime.fromisoformat(raw)
        local = parsed if parsed.tzinfo is not None else parsed.replace(tzinfo=zone)
        return local.astimezone(UTC)
    except (ValueError, OverflowError):
        return None
