"""Fake in-memory de `SalesFeed`; obedece L-FD1 a L-FD6 (suíte de contrato)."""

from collections import defaultdict
from dataclasses import dataclass, field, replace
from datetime import date, timedelta, tzinfo
from decimal import Decimal

from restaurant_hub.features.pos.application.errors import (
    SalesFeedCredentialsRefusedError,
    SalesFeedShopNotFoundError,
)
from restaurant_hub.features.pos.application.ports.out.sales_feed import (
    FeedDay,
    FeedProduct,
    FeedSales,
    FeedShop,
    SalesFeed,
)
from restaurant_hub.features.pos.domain.value_objects.pos_credentials import PosCredentials
from restaurant_hub.features.pos.domain.value_objects.sold_product import (
    Money,
    SoldProduct,
    SoldQuantity,
)


@dataclass(frozen=True)
class FeedSale:
    """Uma venda do PDV de mentira; `shift_day` é o dia em que o turno abriu."""

    shop_id: str
    shift_day: date
    products: tuple[SoldProduct, ...]
    cancelled: bool = False


@dataclass
class InMemorySalesFeed:
    """O PDV em memória.

    Attributes:
        accepted: as chaves que a conta aceita.
        failure: levantada por toda leitura, para o PDV fora do ar.
        calls: os métodos chamados, com o que receberam além das chaves.
    """

    accepted: PosCredentials
    shops: list[FeedShop] = field(default_factory=list)
    products: list[FeedProduct] = field(default_factory=list)
    sales: list[FeedSale] = field(default_factory=list)
    refund_count: int = 0
    unmatched_sale_count: int = 0
    failure: Exception | None = None
    calls: list[tuple[object, ...]] = field(default_factory=list)

    def list_shops(self, credentials: PosCredentials) -> tuple[FeedShop, ...]:
        self._enter(credentials, "list_shops")
        return tuple(self.shops)

    def list_products(self, credentials: PosCredentials) -> tuple[FeedProduct, ...]:
        self._enter(credentials, "list_products")
        return tuple(self.products)

    def read_sales(
        self,
        credentials: PosCredentials,
        shop_id: str,
        first: date,
        last: date,
        timezone: tzinfo,
    ) -> FeedSales:
        self._enter(credentials, "read_sales", shop_id, first, last, str(timezone))
        if shop_id not in {shop.shop_id for shop in self.shops}:
            raise SalesFeedShopNotFoundError
        days: defaultdict[date, dict[str, SoldProduct]] = defaultdict(dict)
        for sale in self.sales:
            if sale.shop_id != shop_id or sale.cancelled:
                continue
            for product in sale.products:
                _sum(days[sale.shift_day], product)
        span = [first + timedelta(days=offset) for offset in range((last - first).days + 1)]
        return FeedSales(
            days=tuple(
                FeedDay(day, tuple(days[day][code] for code in sorted(days[day]))) for day in span
            ),
            refund_count=self.refund_count,
            unmatched_sale_count=self.unmatched_sale_count,
        )

    def _enter(self, credentials: PosCredentials, *call: object) -> None:
        self.calls.append(call)
        if self.failure is not None:
            raise self.failure
        if credentials != self.accepted:
            raise SalesFeedCredentialsRefusedError("chaves recusadas")


def _sum(products: dict[str, SoldProduct], sold: SoldProduct) -> None:
    before = products.get(sold.code.value)
    quantity = before.quantity.value if before else Decimal(0)
    amount = before.amount.value if before else Decimal(0)
    products[sold.code.value] = replace(
        before or sold,
        quantity=SoldQuantity(quantity + sold.quantity.value),
        amount=Money(amount + sold.amount.value),
    )


_conforms: SalesFeed = InMemorySalesFeed(PosCredentials("a", "s"))
