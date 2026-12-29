"""`SalesFeed` sobre a API pública do Eyemobile (Stage 10.2, ADR 10.2.0001).

A resposta traz o cliente final inteiro (nome, CPF, telefone, endereço) e o XML fiscal. Aqui só se
**escolhem** os campos da venda; o registro bruto não sai destas funções nem vai a log. O log diz
quantidades.
"""

import logging
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, timedelta, tzinfo
from decimal import ROUND_HALF_UP, Decimal
from typing import Any, Final

from restaurant_hub.features.pos.adapters.out.eyemobile import assumptions
from restaurant_hub.features.pos.adapters.out.eyemobile.eyemobile_client import EyemobileClient
from restaurant_hub.features.pos.application.errors import (
    SalesFeedShopNotFoundError,
    SalesFeedUnexpectedAnswerError,
)
from restaurant_hub.features.pos.application.ports.out.sales_feed import (
    FeedDay,
    FeedProduct,
    FeedSales,
    FeedShop,
)
from restaurant_hub.features.pos.domain.exceptions.errors import InvalidSaleValueError
from restaurant_hub.features.pos.domain.value_objects.pos_credentials import PosCredentials
from restaurant_hub.features.pos.domain.value_objects.sold_product import (
    MAX_PRODUCT_NAME_LENGTH,
    MONEY_PLACES,
    QUANTITY_PLACES,
    Money,
    ProductCode,
    ProductName,
    SoldProduct,
    SoldQuantity,
)

logger = logging.getLogger(__name__)

_ACTIVE: Final = 1  # especificação: status 0 - INATIVA(O), 1 - ATIVA(O)
_CENT: Final = Decimal("0.01")
_LARGEST: Final = Decimal(10) ** 12  # além disso não é venda, e o arredondamento estouraria
_ONE_DAY: Final = timedelta(days=1)


@dataclass
class _Sold:
    name: str
    quantity: Decimal = Decimal(0)
    amount: Decimal = Decimal(0)


@dataclass
class _Tally:
    """A soma em curso de uma leitura."""

    days: defaultdict[date, dict[str, _Sold]] = field(default_factory=lambda: defaultdict(dict))
    refunds: int = 0
    unmatched: int = 0


class EyemobileSalesFeed:
    """Implementa `SalesFeed`."""

    def __init__(self, client: EyemobileClient) -> None:
        self._client = client

    def list_shops(self, credentials: PosCredentials) -> tuple[FeedShop, ...]:
        shops: dict[str, FeedShop] = {}
        for record in self._client.start(credentials).records("a lista de lojas", "/points"):
            shop_id = _identifier(record.get("id"))
            name = _name(record.get("label")) or _name(record.get("name")) or shop_id
            shops[shop_id] = FeedShop(shop_id, name, record.get("status") == _ACTIVE)
        return tuple(shops.values())

    def list_products(self, credentials: PosCredentials) -> tuple[FeedProduct, ...]:
        products: dict[str, FeedProduct] = {}
        for record in self._client.start(credentials).records("a lista de produtos", "/products"):
            code = _identifier(assumptions.product_code(record))
            name = _name(record.get("name")) or code
            products[code] = FeedProduct(code, name, record.get("status") == _ACTIVE)
        return tuple(products.values())

    def read_sales(
        self,
        credentials: PosCredentials,
        shop_id: str,
        first: date,
        last: date,
        timezone: tzinfo,
    ) -> FeedSales:
        operation = self._client.start(credentials)
        if not operation.exists("a loja", "/points", shop_id, assumptions.SHOP_NOT_FOUND):
            raise SalesFeedShopNotFoundError
        query = {"point_id": shop_id, **assumptions.sales_window(first, last, timezone)}
        tally, seen = _Tally(), set[str]()
        for sale in operation.records("as vendas", "/transactions", query):
            # A lista anda enquanto se lê: a venda nova empurra uma já lida para a outra página.
            sale_id = _identifier(sale.get("id"))
            if sale_id in seen:
                continue
            seen.add(sale_id)
            if _identifier(_record(sale.get("point")).get("id")) == shop_id:
                _count(sale, first, last, timezone, tally)
        _log(len(seen), tally)
        return FeedSales(
            days=tuple(
                FeedDay(day, _products(tally.days.get(day, {}))) for day in _each_day(first, last)
            ),
            refund_count=tally.refunds,
            unmatched_sale_count=tally.unmatched,
        )


def _log(read: int, tally: _Tally) -> None:
    logger.info("Eyemobile: %d transações lidas", read)
    if tally.refunds or tally.unmatched:
        logger.warning(
            "Eyemobile: %d devoluções não descontadas e %d vendas com itens que não somam o total",
            tally.refunds,
            tally.unmatched,
        )


def _count(sale: dict[str, Any], first: date, last: date, zone: tzinfo, tally: _Tally) -> None:
    """Soma uma transação, se ela é venda do intervalo."""
    cancelled, kind = sale.get("cancelled"), sale.get("type")
    if not isinstance(cancelled, bool) or not isinstance(kind, int):
        raise _unexpected("uma transação sem tipo ou sem a marca de cancelada")
    if cancelled or (kind not in assumptions.SALE_TYPES and kind != assumptions.REFUND_TYPE):
        return
    day = assumptions.shift_day(_record(sale.get("shift")).get("date"), zone)
    if day is None:
        raise _unexpected("uma venda sem o dia do turno")
    if not first <= day <= last:
        return
    if kind == assumptions.REFUND_TYPE:
        tally.refunds += 1
        return
    items = sale.get("transaction_items")
    if not isinstance(items, list):
        raise _unexpected("uma venda sem a lista de itens")
    charged = sum((_add_item(_record(item), tally.days[day]) for item in items), Decimal(0))
    if abs(charged - _number(sale.get("total"))) >= _CENT:
        tally.unmatched += 1


def _add_item(item: dict[str, Any], products: dict[str, _Sold]) -> Decimal:
    """Soma o item ao produto dele e devolve o valor."""
    product = _record(item.get("product"))
    code = _identifier(assumptions.product_code(product))
    quantity = _number(item.get("quantity"))
    amount = _number(assumptions.item_amount(item))
    name = _name(item.get("product_name")) or _name(product.get("name")) or code
    if quantity or amount:
        sold = products.setdefault(code, _Sold(name))
        sold.quantity += quantity
        sold.amount += amount
    return amount


def _products(sold: dict[str, _Sold]) -> tuple[SoldProduct, ...]:
    try:
        return tuple(
            SoldProduct(
                code=ProductCode(code),
                name=ProductName(item.name),
                quantity=SoldQuantity(_rounded(item.quantity, QUANTITY_PLACES)),
                amount=Money(_rounded(item.amount, MONEY_PLACES)),
            )
            for code, item in sorted(sold.items())
        )
    except InvalidSaleValueError as error:
        reason = error.reason
    # O defeito é da resposta do PDV, e não do pedido de quem sincroniza (que seria 422).
    raise _unexpected(f"um produto com valor que {reason}")


def _rounded(value: Decimal, places: int) -> Decimal:
    """O PDV manda ponto flutuante; arredonda-se uma vez, no total do dia."""
    return value.quantize(Decimal(1).scaleb(-places), ROUND_HALF_UP)


def _each_day(first: date, last: date) -> list[date]:
    return [first + _ONE_DAY * offset for offset in range((last - first).days + 1)]


def _record(value: object) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise _unexpected("um registro incompleto")
    return value


def _identifier(value: object) -> str:
    """O identificador como texto; a especificação diz texto, e o número também serve."""
    if isinstance(value, int) and not isinstance(value, bool):
        return str(value)
    if not isinstance(value, str) or not value.strip() or not value.strip().isprintable():
        raise _unexpected("um registro sem identificador")
    return value.strip()


def _number(value: object) -> Decimal:
    """Número JSON ou em texto (é como a especificação tipa `quantity`), nunca negativo."""
    number: Decimal | None = None
    if isinstance(value, str):
        if value.isascii() and value.replace(".", "", 1).isdigit():
            number = Decimal(value)
    elif isinstance(value, int | Decimal) and not isinstance(value, bool):
        number = Decimal(value)
    if number is None or not 0 <= number < _LARGEST:
        raise _unexpected("uma quantidade ou um valor negativo ou que não é número")
    return number


def _name(value: object) -> str:
    """O nome numa linha só e no limite do domínio: um nome torto não muda a venda."""
    if not isinstance(value, str):
        return ""
    printable = "".join(char if char.isprintable() else " " for char in value)
    return " ".join(printable.split())[:MAX_PRODUCT_NAME_LENGTH].rstrip()


def _unexpected(what: str) -> SalesFeedUnexpectedAnswerError:
    return SalesFeedUnexpectedAnswerError(f"o Eyemobile devolveu {what}")
