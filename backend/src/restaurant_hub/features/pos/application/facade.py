"""Fachada de leitura de pos — o único módulo de pos que outro BC pode importar.

A forma das de staff e de catalog (ADR 4.4.0004): entra e sai primitivo, e **não autoriza**
(quem consome já autorizou com a permissão dele). Consumidores: a baixa de estoque de inventory
(ADR 9.6.0001) e, previsto no ADR 0.0.0034, o hub (Step 8).

**As leis** (`tests/contract/features/pos/test_sales_read_facade_laws.py`):

- **L-SF1 — o produto é o código do PDV**, exato como foi vendido. Quem precisa do produto do
  `catalog` casa por `CatalogReadFacade.list_products_by_pos_codes`, e o código sem produto é
  pendência, não erro (ADR 0.0.0034 §2).
- **L-SF2 — `None` é o dia que ninguém importou**; `products` vazio é o dia sem venda.
- **L-SF3 — um item por código no dia**, com a quantidade e o valor inteiros do dia: não há o que
  somar.
- **L-SF4 — o dia é de um envio só**, e `imported_at` o identifica. Quem guardou o que calculou
  com o dia compara por diferença, e não por "mais novo": `imported_at` diferente é dia enviado
  de novo, às vezes com a mesma venda. Quem não pode refazer à toa compara também os produtos.
- **L-SF5 — nunca cruza restaurante nem unidade.**
- **L-SF6 — `list_revenue` traz só os dias importados** do intervalo, inclusive nas pontas, em
  ordem, cada um com o seu `imported_at` (L-SF4); o dia que falta não é zero.

A `PosProductFacade` é outra: consulta o PDV, e quem a consome é a importação de produtos do
`catalog` (Stage 10.5, ADR 10.5.0001).

A `PosDeliveryOrderFacade` também: é a única que entrega dado do cliente final, e só a `delivery`,
que o guarda com prazo (Stage 12.5, ADR 12.5.0001).

A `PosOrderFacade` envia pedido ao PDV, para ordering (Stage 11.5). Mora em `order_facade.py` e é
publicada por aqui.
"""

from dataclasses import dataclass, field
from datetime import date, datetime, tzinfo
from decimal import Decimal

from restaurant_hub.features.pos.application.errors import (
    CredentialEncryptionNotConfiguredError,
    CredentialUnreadableError,
    PosConnectionMissingError,
    SalesFeedBusyError,
    SalesFeedCredentialsRefusedError,
    SalesFeedError,
    SalesFeedShopNotFoundError,
    SalesFeedUnavailableError,
    UnitNotLinkedError,
)
from restaurant_hub.features.pos.application.order_facade import PosOrderFacade
from restaurant_hub.features.pos.application.ports.out.delivery_order_feed import (
    DeliveryOrderFeed,
)
from restaurant_hub.features.pos.application.ports.out.order_intake import (
    IntakeAnswer,
    IntakeOutcome,
    IntakeProblem,
    PosOrder,
    PosOrderLine,
)
from restaurant_hub.features.pos.application.ports.out.pos_credential_repository import (
    PosCredentialRepository,
)
from restaurant_hub.features.pos.application.ports.out.sales_day_repository import (
    SalesDayRepository,
)
from restaurant_hub.features.pos.application.ports.out.sales_feed import SalesFeed
from restaurant_hub.features.pos.application.ports.out.shop_link_repository import (
    ShopLinkRepository,
)
from restaurant_hub.features.pos.application.use_cases._feed_sales import connection_of
from restaurant_hub.features.pos.domain.value_objects.identifiers import TenantId, UnitId

# O que cada fachada recebe, devolve e levanta sai por aqui: quem a consome não importa outro
# módulo de pos.
__all__ = [
    "CredentialEncryptionNotConfiguredError",
    "CredentialUnreadableError",
    "DailyRevenueRecord",
    "IntakeAnswer",
    "IntakeOutcome",
    "IntakeProblem",
    "PosConnectionMissingError",
    "PosDeliveryOrderFacade",
    "PosDeliveryOrderRecord",
    "PosOrder",
    "PosOrderFacade",
    "PosOrderLine",
    "PosProductFacade",
    "PosProductRecord",
    "SalesDayRecord",
    "SalesFeedBusyError",
    "SalesFeedCredentialsRefusedError",
    "SalesFeedError",
    "SalesFeedShopNotFoundError",
    "SalesFeedUnavailableError",
    "SalesReadFacade",
    "SoldProductRecord",
    "UnitNotLinkedError",
]


@dataclass(frozen=True)
class SoldProductRecord:
    """Um produto vendido no dia.

    Attributes:
        product_code: o código no PDV.
        product_name: o nome com que o PDV o vendeu, para listar a pendência.
        quantity: até três casas.
        amount: o total cobrado, em reais, com duas casas.
    """

    product_code: str
    product_name: str
    quantity: Decimal
    amount: Decimal


@dataclass(frozen=True)
class SalesDayRecord:
    """A venda de um dia da unidade (L-SF2 a L-SF4)."""

    day: date
    imported_at: datetime
    products: tuple[SoldProductRecord, ...]


@dataclass(frozen=True)
class DailyRevenueRecord:
    """O faturamento de um dia importado."""

    day: date
    imported_at: datetime
    amount: Decimal


class SalesReadFacade:
    """As leituras de pos que outro BC pode fazer, sem autorizar."""

    def __init__(self, sales: SalesDayRepository) -> None:
        self._sales = sales

    def find_day(self, tenant_id: str, unit_id: str, day: date) -> SalesDayRecord | None:
        """A venda do dia, ou `None` se ninguém a importou."""
        sales = self._sales.find_day(TenantId(tenant_id), UnitId(unit_id), day)
        if sales is None:
            return None
        return SalesDayRecord(
            day=sales.day,
            imported_at=sales.imported_at,
            products=tuple(
                SoldProductRecord(
                    product_code=product.code.value,
                    product_name=product.name.value,
                    quantity=product.quantity.value,
                    amount=product.amount.value,
                )
                for product in sales.products
            ),
        )

    def list_revenue(
        self, tenant_id: str, unit_id: str, first: date, last: date
    ) -> tuple[DailyRevenueRecord, ...]:
        """O faturamento por dia, de `first` a `last` (L-SF6)."""
        totals = self._sales.list_totals(TenantId(tenant_id), UnitId(unit_id), first, last)
        return tuple(
            DailyRevenueRecord(day=total.day, imported_at=total.imported_at, amount=total.amount)
            for total in totals
        )


@dataclass(frozen=True)
class PosProductRecord:
    """Um produto do cadastro do PDV; `code` é o código com que a venda chega (L-SF1)."""

    code: str
    name: str
    active: bool


class PosProductFacade:
    """O cadastro de produtos do PDV, lido na hora com as chaves do restaurante, sem autorizar.

    A chave não sai daqui: nem no retorno, nem na mensagem do erro (L-FD5).
    """

    def __init__(self, credentials: PosCredentialRepository, feed: SalesFeed) -> None:
        self._credentials = credentials
        self._feed = feed

    def list_products(self, tenant_id: str) -> tuple[PosProductRecord, ...]:
        """Os produtos, um por código, na ordem do PDV.

        Raises:
            PosConnectionMissingError: não há chaves gravadas.
            CredentialUnreadableError, CredentialEncryptionNotConfiguredError: elas não abrem.
            SalesFeedError: o PDV recusou as chaves ou não respondeu.
        """
        credentials = self._credentials.find_credentials(TenantId(tenant_id))
        if credentials is None:
            raise PosConnectionMissingError
        return tuple(
            PosProductRecord(code=product.code, name=product.name, active=product.active)
            for product in self._feed.list_products(credentials)
        )


@dataclass(frozen=True)
class PosDeliveryOrderRecord:
    """Um pedido de entrega própria do PDV, com o que a entrega guarda do cliente e nada mais.

    Attributes:
        state: `open`, `awaiting_payment` ou `cancelled`.
        amount: a soma dos itens. O PDV não diz se já foi pago.
        scheduled_for: a hora combinada, em UTC, se é pedido agendado.
    """

    order_id: str
    ordered_at: datetime
    scheduled_for: datetime | None
    state: str
    amount: Decimal
    customer_name: str | None = field(repr=False)
    customer_phone: str | None = field(repr=False)
    address: str | None = field(repr=False)
    note: str | None = field(repr=False)


class PosDeliveryOrderFacade:
    """Os pedidos de entrega própria da loja da unidade, lidos na hora, sem autorizar.

    Nada é gravado em pos. A chave não sai daqui, e a mensagem do erro não leva dado do cliente.
    """

    def __init__(
        self,
        credentials: PosCredentialRepository,
        links: ShopLinkRepository,
        feed: DeliveryOrderFeed,
    ) -> None:
        self._credentials = credentials
        self._links = links
        self._feed = feed

    def list_orders(
        self, tenant_id: str, unit_id: str, start: datetime, end: datetime, timezone: tzinfo
    ) -> tuple[PosDeliveryOrderRecord, ...]:
        """Os registrados em `[start, end)`, em ordem; `timezone` é o relógio da unidade.

        Raises:
            PosConnectionMissingError: não há chaves gravadas.
            UnitNotLinkedError: a unidade não tem loja.
            CredentialUnreadableError, CredentialEncryptionNotConfiguredError: elas não abrem.
            SalesFeedError: o PDV recusou as chaves, não tem a loja ou não respondeu.
        """
        keys, shop_id = connection_of(
            self._credentials, self._links, TenantId(tenant_id), UnitId(unit_id)
        )
        return tuple(
            PosDeliveryOrderRecord(
                order_id=order.order_id,
                ordered_at=order.ordered_at,
                scheduled_for=order.scheduled_for,
                state=order.state.value,
                amount=order.amount,
                customer_name=order.customer_name,
                customer_phone=order.customer_phone,
                address=order.address,
                note=order.note,
            )
            for order in self._feed.read_delivery_orders(keys, shop_id, start, end, timezone)
        )
