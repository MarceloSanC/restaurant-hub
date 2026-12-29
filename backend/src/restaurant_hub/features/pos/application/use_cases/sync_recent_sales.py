"""Use case: a sincronização agendada da venda de uma unidade (Stage 10.4, ADR 10.4.0001).

Ninguém escolheu os dias nem está olhando. Por isso relê sempre a última semana já encerrada, o
que recupera os dias em que o comando não rodou e pega a venda cancelada depois, e nunca troca a
venda que alguém enviou por arquivo.
"""

from datetime import timedelta
from typing import Final

from restaurant_hub.features.pos.application.dtos.commands import SyncRecentSalesCommand
from restaurant_hub.features.pos.application.dtos.results import SyncSalesResult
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
from restaurant_hub.features.pos.application.use_cases.sync_sales import MAX_SYNC_DAYS
from restaurant_hub.shared.application.ports.out.clock import Clock

_ONE_DAY: Final = timedelta(days=1)


class SyncRecentSalesUseCase:
    """Lê no PDV os `MAX_SYNC_DAYS` dias até ontem e grava os que não vieram por arquivo."""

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

    def execute(self, command: SyncRecentSalesCommand) -> SyncSalesResult:
        """Substitui cada dia; o que tem venda por arquivo fica, e volta em `kept_days`.

        Raises:
            PosConnectionMissingError: não há chaves gravadas.
            UnitNotLinkedError: a unidade não tem loja.
            SalesFeedError: o PDV falhou; nenhum dia foi gravado.
        """
        # Autorização do alvo antes de tudo (ADR 0.0.0020).
        self._guard.authorize(
            command.actor,
            PERMISSION_MANAGE_SALES,
            tenant_id=command.tenant_id,
            unit_id=command.unit_id,
        )
        tenant_id, unit_id = command.tenant_id, command.unit_id
        now = self._clock.now()
        timezone = self._timezones.timezone_of(tenant_id, unit_id)
        # Hoje fica de fora: gravado pela metade, pareceria um dia fechado.
        last = now.astimezone(timezone).date() - _ONE_DAY
        first = last - (MAX_SYNC_DAYS - 1) * _ONE_DAY
        keys, shop_id = connection_of(self._credentials, self._links, tenant_id, unit_id)

        read = self._feed.read_sales(keys, shop_id, first, last, timezone)

        return store_feed_sales(
            self._sales,
            tenant_id,
            unit_id,
            read,
            # Sem autor: ninguém pediu (ADR 10.3.0002 §6).
            author=None,
            at=now,
            keeps_file=lambda _: True,
        )
