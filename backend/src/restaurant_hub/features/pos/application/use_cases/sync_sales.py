"""Use case: buscar no PDV a venda de uma unidade (Stage 10.3, ADR 10.3.0002)."""

from datetime import date, timedelta
from typing import Final

from restaurant_hub.features.pos.application.dtos.commands import SyncSalesCommand
from restaurant_hub.features.pos.application.dtos.results import SyncSalesResult
from restaurant_hub.features.pos.application.errors import InvalidSyncPeriodError
from restaurant_hub.features.pos.application.ports.out.access_guard import (
    PERMISSION_MANAGE_SALES,
    AccessGuard,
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
from restaurant_hub.features.pos.application.ports.out.unit_timezone_reader import (
    UnitTimezoneReader,
)
from restaurant_hub.features.pos.application.use_cases._feed_sales import (
    connection_of,
    store_feed_sales,
)
from restaurant_hub.features.pos.domain.entities.sales_day import EARLIEST_DAY
from restaurant_hub.shared.application.ports.out.clock import Clock

# A leitura acontece dentro da requisição, e uma semana cabe nela (ADR 10.3.0002).
MAX_SYNC_DAYS: Final = 7


def _check_period(first: date, last: date, today: date) -> None:
    if last < first:
        raise InvalidSyncPeriodError("o fim é anterior ao começo")
    if last - first >= timedelta(days=MAX_SYNC_DAYS):
        raise InvalidSyncPeriodError(f"passa de {MAX_SYNC_DAYS} dias")
    if last > today:
        raise InvalidSyncPeriodError("inclui um dia que ainda não começou")
    if first < EARLIEST_DAY:
        raise InvalidSyncPeriodError(f"é anterior a {EARLIEST_DAY.year}")


class SyncSalesUseCase:
    """Lê o período inteiro no PDV e só então grava, pelo mesmo caminho do arquivo."""

    def __init__(  # noqa: PLR0913 — os colaboradores da sincronização
        self,
        credentials: PosCredentialRepository,
        links: ShopLinkRepository,
        timezones: UnitTimezoneReader,
        feed: SalesFeed,
        sales: SalesDayRepository,
        clock: Clock,
        guard: AccessGuard,
    ) -> None:
        self._credentials = credentials
        self._links = links
        self._timezones = timezones
        self._feed = feed
        self._sales = sales
        self._clock = clock
        self._guard = guard

    def execute(self, command: SyncSalesCommand) -> SyncSalesResult:
        """Substitui cada dia do período pelo que o PDV tem.

        Exceção: o dia sem venda no PDV não apaga a venda enviada por arquivo; ela fica, e o dia
        volta em `kept_days`.

        Raises:
            InvalidSyncPeriodError: o período não se sincroniza.
            PosConnectionMissingError: não há chaves gravadas.
            UnitNotLinkedError: a unidade não tem loja.
            SalesFeedError: o PDV falhou; nenhum dia foi gravado.
        """
        # Autorização do alvo antes de tudo (ADR 0.0.0020).
        scope = self._guard.authorize(
            command.actor,
            PERMISSION_MANAGE_SALES,
            tenant_id=command.tenant_id,
            unit_id=command.unit_id,
        )
        tenant_id, unit_id = command.tenant_id, command.unit_id
        first, last = command.first_day, command.last_day
        now = self._clock.now()
        timezone = self._timezones.timezone_of(tenant_id, unit_id)
        _check_period(first, last, now.astimezone(timezone).date())
        keys, shop_id = connection_of(self._credentials, self._links, tenant_id, unit_id)

        read = self._feed.read_sales(keys, shop_id, first, last, timezone)

        return store_feed_sales(
            self._sales,
            tenant_id,
            unit_id,
            read,
            author=scope.user_id,
            at=now,
            keeps_file=lambda item: not item.products,
        )
