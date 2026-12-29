"""`DeliveryOrderFeed` sobre a API pública do Eyemobile (Stage 12.5, ADR 12.5.0001).

Lê `GET /orders`, e não `/transactions`: só o pedido diz que é entrega e de quem veio. Ele não tem
hora, valor nem cancelamento; isso está nos itens, um pedido à API por pedido de entrega.

Do cliente escolhem-se nome, telefone, endereço e observação de entrega, e **só da entrega própria
do intervalo**. Documento, e-mail e o cadastro (`customer`) nem são olhados. O log diz quantidades.
"""

import logging
from collections.abc import Mapping
from datetime import datetime, tzinfo
from decimal import ROUND_HALF_UP, Decimal
from typing import Any, Final
from urllib.parse import quote

from restaurant_hub.features.pos.adapters.out.eyemobile import assumptions
from restaurant_hub.features.pos.adapters.out.eyemobile import (
    delivery_order_assumptions as orders,
)
from restaurant_hub.features.pos.adapters.out.eyemobile.eyemobile_client import (
    EyemobileClient,
    EyemobileOperation,
    Record,
)
from restaurant_hub.features.pos.adapters.out.eyemobile.eyemobile_sales_feed import (
    _identifier,
    _number,
    _record,
    _unexpected,
)
from restaurant_hub.features.pos.application.errors import SalesFeedShopNotFoundError
from restaurant_hub.features.pos.application.ports.out.delivery_order_feed import (
    FeedDeliveryOrder,
)
from restaurant_hub.features.pos.domain.value_objects.pos_credentials import PosCredentials

logger = logging.getLogger(__name__)

_CENT: Final = Decimal("0.01")

# Entre as entregas próprias pode haver centenas de pedidos de mesa e de aplicativo. Um em cada
# tantos da loja também tem a hora lida, para saber até onde a lista já foi; dele não se lê o
# cliente.
_PROBE_EVERY: Final = 20

# Quantas horas de pedidos anteriores ao intervalo se leem à procura do indício de ordem (P2).
_MAX_OLDER: Final = 60


class EyemobileDeliveryOrders:
    """Implementa `DeliveryOrderFeed`."""

    def __init__(self, client: EyemobileClient) -> None:
        self._client = client

    def read_delivery_orders(
        self,
        credentials: PosCredentials,
        shop_id: str,
        start: datetime,
        end: datetime,
        timezone: tzinfo,
    ) -> tuple[FeedDeliveryOrder, ...]:
        operation = self._client.start(credentials)
        if not operation.exists("a loja", "/points", shop_id, assumptions.SHOP_NOT_FOUND):
            raise SalesFeedShopNotFoundError
        found: list[FeedDeliveryOrder] = []
        sampled: list[datetime] = []
        older = others = 0
        seen: set[str] = set()
        for order in operation.records("os pedidos", "/orders"):
            # Como em `/transactions`: a lista anda enquanto se lê.
            order_id = _identifier(order.get("id"))
            if order_id in seen:
                continue
            seen.add(order_id)
            if _identifier(_record(order.get("point")).get("id")) != shop_id:
                continue
            wanted = _is_own_delivery(order)
            others += not wanted
            if not wanted and others % _PROBE_EVERY:
                continue
            items = _items(operation, order_id)
            at = orders.ordered_at(items, timezone)
            if at is None:
                if wanted and items:
                    raise _unexpected("um pedido sem a hora do registro")
                continue
            sampled.append(at)
            if at < start:
                older += 1
                if orders.reached_the_past(sampled, start):
                    break
                if older == _MAX_OLDER:
                    raise _unexpected("os pedidos sem ordem de data")
            elif wanted and at < end:
                found.append(_to_order(order_id, order, items, at, timezone))
        logger.info("Eyemobile: %d pedidos lidos, %d de entrega própria", len(seen), len(found))
        return tuple(sorted(found, key=lambda item: (item.ordered_at, item.order_id)))


def _is_own_delivery(order: Record) -> bool:
    kind, provider = order.get("delivery_type"), order.get("provider")
    if not _is_number(kind) or not _is_number(provider):
        raise _unexpected("um pedido sem o tipo de entrega ou sem a origem")
    return kind == orders.DELIVERY and provider == orders.OWN_PROVIDER


def _is_number(value: object) -> bool:
    return isinstance(value, int | Decimal) and not isinstance(value, bool)


def _items(operation: EyemobileOperation, order_id: str) -> list[Record]:
    path = f"/orders/{quote(order_id, safe='')}/items"
    return list(operation.records("os itens de um pedido", path))


def _to_order(
    order_id: str, order: Record, items: list[Record], at: datetime, zone: tzinfo
) -> FeedDeliveryOrder:
    if not all(_is_number(item.get("status")) for item in items):
        raise _unexpected("um item de pedido sem a situação")
    amount = sum(
        (
            _number(item.get("total"))
            for item in items
            if item["status"] not in orders.CANCELLED_ITEM
        ),
        Decimal(0),
    )
    return FeedDeliveryOrder(
        order_id=order_id,
        ordered_at=at,
        scheduled_for=orders.moment(order.get("schedule_starts_at"), zone),
        state=orders.order_state(item["status"] for item in items),
        amount=amount.quantize(_CENT, ROUND_HALF_UP),
        customer_name=_line(order.get("receiver_name")) or _line(order.get("name")),
        customer_phone=_line(order.get("phone")),
        address=_address(order),
        note=_line(order.get("delivery_comment")),
    )


def _address(order: Mapping[str, Any]) -> str | None:
    """`Rua, número - complemento, bairro, cidade - UF, CEP`; sem a rua, não há endereço."""
    street, number, extra, district, city, state, zipcode = (
        _line(order.get(name))
        for name in ("address", "number", "address2", "district", "city", "state", "zipcode")
    )
    if street is None:
        return None
    door = ", ".join(filter(None, (street, number)))
    return ", ".join(
        part
        for part in (
            " - ".join(filter(None, (door, extra))),
            district,
            " - ".join(filter(None, (city, state))),
            zipcode,
        )
        if part
    )


def _line(value: object) -> str | None:
    """O texto numa linha só, sem caractere de controle; vazio é ausente."""
    if not isinstance(value, str):
        return None
    printable = "".join(char if char.isprintable() else " " for char in value)
    return " ".join(printable.split()) or None
