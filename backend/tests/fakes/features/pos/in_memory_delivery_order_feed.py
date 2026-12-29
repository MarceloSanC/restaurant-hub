"""Fake in-memory de `DeliveryOrderFeed`; obedece L-DF2, L-DF3 e L-DF5 (suíte de contrato)."""

from dataclasses import dataclass, field
from datetime import datetime, tzinfo

from restaurant_hub.features.pos.application.errors import (
    SalesFeedCredentialsRefusedError,
    SalesFeedShopNotFoundError,
)
from restaurant_hub.features.pos.application.ports.out.delivery_order_feed import (
    DeliveryOrderFeed,
    FeedDeliveryOrder,
)
from restaurant_hub.features.pos.domain.value_objects.pos_credentials import PosCredentials


@dataclass
class InMemoryDeliveryOrderFeed:
    """Os pedidos de entrega própria, cada um com a loja dele.

    Attributes:
        failure: levantada por toda leitura, para o PDV fora do ar.
        calls: quantas vezes foi consultado.
    """

    accepted: PosCredentials
    shops: set[str] = field(default_factory=set)
    orders: list[tuple[str, FeedDeliveryOrder]] = field(default_factory=list)
    failure: Exception | None = None
    calls: int = 0

    def read_delivery_orders(
        self,
        credentials: PosCredentials,
        shop_id: str,
        start: datetime,
        end: datetime,
        timezone: tzinfo,
    ) -> tuple[FeedDeliveryOrder, ...]:
        self.calls += 1
        if self.failure is not None:
            raise self.failure
        if credentials != self.accepted:
            raise SalesFeedCredentialsRefusedError("o PDV recusou as chaves")
        if shop_id not in self.shops:
            raise SalesFeedShopNotFoundError
        found = [o for shop, o in self.orders if shop == shop_id and start <= o.ordered_at < end]
        return tuple(sorted(found, key=lambda order: (order.ordered_at, order.order_id)))


_conforms: DeliveryOrderFeed = InMemoryDeliveryOrderFeed(PosCredentials("acesso", "segredo"))
