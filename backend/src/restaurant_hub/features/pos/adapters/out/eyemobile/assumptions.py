"""O que a especificação pública do Eyemobile **não** afirma, num lugar só (Stage 10.2).

Cada item é uma suposição nossa, com o número de `docs/domain/pos/daily-sales.md` §8 que a confirma
com a chave real (Stage 10.6). Se ela a desmentir, muda-se aqui; o resto do adapter só usa o que a
especificação 1.10.0 diz.
"""

from collections.abc import Mapping
from datetime import UTC, date, datetime, time, timedelta, tzinfo
from typing import Any, Final

# **E1** — os tipos de transação que são venda ao cliente. A lista de tipos é da especificação;
# que só estes três vendem produto, não. `4 - BAIXA DE PRODUTO` fica fora: é a entrega do que o
# crédito (tipo 0) já pagou, e contá-la dobraria a venda.
SALE_TYPES: Final = frozenset({0, 15, 18})  # venda de crédito/ticket, pedido, ecommerce

# **E2** — a devolução é uma transação à parte, e não se sabe a que venda ela se refere.
REFUND_TYPE: Final = 3

# **E3** — o que responde a loja que não é da conta: a especificação só lista 400 e 401 na rota, e
# o 404 ("Endpoint não encontrado") na introdução.
SHOP_NOT_FOUND: Final = frozenset({400, 404})

# **E4** — quanto se lê além do intervalo: o filtro é pela hora da venda, e o dia é o do turno.
_BEFORE: Final = timedelta(days=1)
_AFTER: Final = timedelta(days=2)


def product_code(product: Mapping[str, Any]) -> object:
    """**E5** — o código do produto é o `id` dele, que é obrigatório; `sku` pode faltar."""
    return product.get("id")


def item_amount(item: Mapping[str, Any]) -> object:
    """**E6** — o `total` do item ("valor líquido") é o que se cobrou por ele: a quantidade toda,
    com os complementos e a parte dele no desconto da venda."""
    return item.get("total")


def shift_day(raw: object, zone: tzinfo) -> date | None:
    """**E7** — o dia em que o turno abriu.

    A especificação descreve `shift.date` como data e o tipa como data e hora. À meia-noite
    exata, é uma data sem hora, seja qual for o fuso escrito: vale como está. Com hora, é um
    instante, lido no fuso da unidade; sem fuso, já é o relógio da loja.
    """
    if not isinstance(raw, str):
        return None
    try:
        moment = datetime.fromisoformat(raw)
        if moment.time() == time.min or moment.tzinfo is None:
            return moment.date()
        return moment.astimezone(zone).date()
    except (ValueError, OverflowError):
        return None


def sales_window(first: date, last: date, zone: tzinfo) -> dict[str, str]:
    """**E4** — `start` e `end` em UTC, com folga dos dois lados.

    A folga do fim cobre o turno que passa da meia-noite; o que ficar aberto por mais de um dia
    além do seu perde as vendas seguintes.
    """
    opening = datetime.combine(first, time.min, zone) - _BEFORE
    closing = datetime.combine(last, time.min, zone) + _AFTER
    return {"start": _utc(opening), "end": _utc(closing)}


def _utc(moment: datetime) -> str:
    return moment.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
