"""O que a sincronização pedida e a agendada fazem do mesmo jeito."""

from collections.abc import Callable
from datetime import datetime

from restaurant_hub.features.pos.application.dtos.results import (
    SyncSalesResult,
    to_imported_day_result,
)
from restaurant_hub.features.pos.application.errors import (
    PosConnectionMissingError,
    UnitNotLinkedError,
)
from restaurant_hub.features.pos.application.ports.out.pos_credential_repository import (
    PosCredentialRepository,
)
from restaurant_hub.features.pos.application.ports.out.sales_day_repository import (
    SalesDayRepository,
)
from restaurant_hub.features.pos.application.ports.out.sales_feed import FeedDay, FeedSales
from restaurant_hub.features.pos.application.ports.out.shop_link_repository import (
    ShopLinkRepository,
)
from restaurant_hub.features.pos.domain.entities.sales_day import SalesDay, SalesSource
from restaurant_hub.features.pos.domain.value_objects.identifiers import TenantId, UnitId
from restaurant_hub.features.pos.domain.value_objects.pos_credentials import PosCredentials


def connection_of(
    credentials: PosCredentialRepository,
    links: ShopLinkRepository,
    tenant_id: TenantId,
    unit_id: UnitId,
) -> tuple[PosCredentials, str]:
    """As chaves do restaurante e a loja da unidade.

    Raises:
        PosConnectionMissingError: não há chaves gravadas.
        UnitNotLinkedError: a unidade não tem loja.
    """
    keys = credentials.find_credentials(tenant_id)
    if keys is None:
        raise PosConnectionMissingError
    link = links.find_link(tenant_id, unit_id)
    if link is None:
        raise UnitNotLinkedError
    return keys, link.shop_id


def store_feed_sales(  # noqa: PLR0913 — o endereço, o que se leu, quem pediu e o que se guarda
    sales: SalesDayRepository,
    tenant_id: TenantId,
    unit_id: UnitId,
    read: FeedSales,
    *,
    author: str | None,
    at: datetime,
    keeps_file: Callable[[FeedDay], bool],
) -> SyncSalesResult:
    """Grava os dias lidos, salvo o que veio por arquivo com venda e `keeps_file` manda guardar."""
    sold_by_file = {
        total.day
        for total in sales.list_totals(tenant_id, unit_id, read.days[0].day, read.days[-1].day)
        if total.source is SalesSource.FILE and total.product_count
    }
    kept = tuple(item.day for item in read.days if item.day in sold_by_file and keeps_file(item))
    days = [
        SalesDay(item.day, SalesSource.SYNC, author, at, item.products)
        for item in read.days
        if item.day not in kept
    ]
    replaced = sales.replace_days(tenant_id, unit_id, days)
    return SyncSalesResult(
        days=tuple(to_imported_day_result(day, replaced=day.day in replaced) for day in days),
        kept_days=kept,
        refund_count=read.refund_count,
        unmatched_sale_count=read.unmatched_sale_count,
    )
