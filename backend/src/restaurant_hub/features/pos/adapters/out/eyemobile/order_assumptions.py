"""O que a especificação pública do Eyemobile **não** afirma sobre criar pedido (Stage 11.5).

Cada item é uma suposição nossa, com o número de `docs/domain/pos/daily-sales.md` §9 que a confirma
com a chave real. Se ela a desmentir, muda-se aqui. As da leitura de venda estão em
`assumptions.py`.
"""

from collections.abc import Mapping
from datetime import UTC, datetime, timedelta
from typing import Any, Final

# **P1** — o tipo de entrega do pedido da mesa. A especificação só tem 0 - TAG, 1 - TAKEOUT e
# 2 - DELIVERY; nenhum diz "mesa", e TAG (a comanda) é o único de quem consome no local.
TABLE_DELIVERY_TYPE: Final = 0

# **P2** — `event_id` é obrigatório, e a loja não diz qual é o seu. Vale o evento 4 - LIBERADO, no
# período de agora, que tem a loja. A especificação não diz o fuso do período, nem se o fim é a
# meia-noite do último dia: um dia de folga cobre os dois.
_RELEASED: Final = 4
_SLACK: Final = timedelta(days=1)

# **P3** — o que responde a loja que não é do evento.
SHOP_NOT_IN_EVENT: Final = frozenset({400, 404})

# **P4** — os status que dizem que o pedido **não** entrou. 400 é "parâmetros inválidos" na
# especificação; 429 e as chaves recusadas vêm antes de processar. Todo o resto, inclusive
# qualquer 5xx, fica sem certeza: um intermediário pode responder 503 depois de o pedido entrar.
KEYS_REFUSED: Final = frozenset({401, 403})
TOO_MANY: Final = 429
NOT_ACCEPTED: Final = frozenset({400, 404, 422})


def event_is_open(event: Mapping[str, Any], now: datetime) -> bool:
    """**P2** — evento liberado e no período, com a folga; sem fim, continua aberto."""
    start, end = _instant(event.get("start")), _instant(event.get("end"))
    if event.get("status") != _RELEASED or start is None or start - _SLACK > now:
        return False
    return event.get("end") is None or (end is not None and now <= end + _SLACK)


def product_reference(product_code: str) -> dict[str, str]:
    """**P5** — o código do produto é o `id` dele, como na venda (E5), e vai em `product_id`."""
    return {"product_id": product_code}


def _instant(raw: object) -> datetime | None:
    if not isinstance(raw, str):
        return None
    try:
        moment = datetime.fromisoformat(raw)
    except ValueError:
        return None
    return moment if moment.tzinfo is not None else moment.replace(tzinfo=UTC)
