"""O ambiente dos use cases de pos sobre os fakes."""

from dataclasses import dataclass, field
from typing import Any

from restaurant_hub.features.pos.application.ports.out.access_guard import (
    PERMISSION_MANAGE_POS_CONNECTION,
    PERMISSION_MANAGE_SALES,
)
from restaurant_hub.features.pos.application.ports.out.sales_feed import FeedShop
from restaurant_hub.features.pos.application.ports.out.shop_link_repository import ShopLink
from restaurant_hub.features.pos.application.use_cases.delete_pos_credentials import (
    DeletePosCredentialsUseCase,
)
from restaurant_hub.features.pos.application.use_cases.import_sales_file import (
    ImportSalesFileUseCase,
)
from restaurant_hub.features.pos.application.use_cases.link_unit_shop import LinkUnitShopUseCase
from restaurant_hub.features.pos.application.use_cases.list_linked_units import (
    ListLinkedUnitsUseCase,
)
from restaurant_hub.features.pos.application.use_cases.list_pos_shops import ListPosShopsUseCase
from restaurant_hub.features.pos.application.use_cases.read_pos_connection import (
    ReadPosConnectionUseCase,
)
from restaurant_hub.features.pos.application.use_cases.read_sales_day import ReadSalesDayUseCase
from restaurant_hub.features.pos.application.use_cases.read_sales_month import (
    ReadSalesMonthUseCase,
)
from restaurant_hub.features.pos.application.use_cases.save_pos_credentials import (
    SavePosCredentialsUseCase,
)
from restaurant_hub.features.pos.application.use_cases.sync_recent_sales import (
    SyncRecentSalesUseCase,
)
from restaurant_hub.features.pos.application.use_cases.sync_sales import SyncSalesUseCase
from restaurant_hub.features.pos.application.use_cases.unlink_unit_shop import (
    UnlinkUnitShopUseCase,
)
from restaurant_hub.features.pos.domain.value_objects.pos_credentials import PosCredentials
from tests.contract.features.pos.support import NOW, T1, U1
from tests.fakes.features.pos.in_memory_access_guard import InMemoryAccessGuard
from tests.fakes.features.pos.in_memory_author_names import InMemoryAuthorNames
from tests.fakes.features.pos.in_memory_pos_credential_repository import (
    InMemoryPosCredentialRepository,
)
from tests.fakes.features.pos.in_memory_sales_day_repository import InMemorySalesDayRepository
from tests.fakes.features.pos.in_memory_sales_feed import InMemorySalesFeed
from tests.fakes.features.pos.in_memory_shop_link_repository import InMemoryShopLinkRepository
from tests.fakes.features.pos.in_memory_unit_timezone_reader import InMemoryUnitTimezoneReader
from tests.fakes.shared.fake_clock import FakeClock

KEYS = PosCredentials("acesso-da-conta", "segredo-da-conta")
CENTRO, PRAIA = FeedShop("loja-1", "Centro", True), FeedShop("loja-2", "Praia", False)

HEADER = "dia;codigo;nome;quantidade;valor_total"


def sheet(*lines: str, header: str = HEADER) -> bytes:
    """O arquivo em UTF-8, com o cabeçalho do modelo."""
    return "\r\n".join((header, *lines, "")).encode()


@dataclass
class World:
    """Os fakes, com a dona `ana` autorizada na unidade `u1`, que está ligada à loja do centro."""

    guard: InMemoryAccessGuard = field(default_factory=InMemoryAccessGuard)
    sales: InMemorySalesDayRepository = field(default_factory=InMemorySalesDayRepository)
    clock: FakeClock = field(default_factory=lambda: FakeClock(NOW))
    credentials: InMemoryPosCredentialRepository = field(
        default_factory=InMemoryPosCredentialRepository
    )
    links: InMemoryShopLinkRepository = field(default_factory=InMemoryShopLinkRepository)
    timezones: InMemoryUnitTimezoneReader = field(
        default_factory=lambda: InMemoryUnitTimezoneReader({(T1, U1): "America/Sao_Paulo"})
    )
    feed: InMemorySalesFeed = field(
        default_factory=lambda: InMemorySalesFeed(KEYS, shops=[CENTRO, PRAIA])
    )
    authors: InMemoryAuthorNames = field(default_factory=InMemoryAuthorNames)
    actor: Any = None

    def __post_init__(self) -> None:
        self.actor = self.guard.issue("ana", T1)
        self.guard.grant(PERMISSION_MANAGE_SALES, tenant_id=T1, unit_id=U1)
        self.guard.grant(PERMISSION_MANAGE_POS_CONNECTION, tenant_id=T1, unit_id=U1)
        self.guard.grant_tenant(PERMISSION_MANAGE_POS_CONNECTION, tenant_id=T1)
        self.credentials.save(T1, KEYS, saved_by="ana", saved_at=NOW)
        self.links.save(T1, ShopLink(U1, "loja-1", "Centro", "ana", NOW))

    def revoke(self) -> None:
        """Tira de `ana` toda permissão."""
        self.guard.grants.clear()
        self.guard.tenant_grants.clear()

    def use_cases(self) -> dict[str, Any]:
        """Todos os use cases do BC, pelo nome do módulo."""
        return {
            "import_sales_file": ImportSalesFileUseCase(self.sales, self.clock, self.guard),
            "read_sales_day": ReadSalesDayUseCase(self.sales, self.authors, self.guard),
            "read_sales_month": ReadSalesMonthUseCase(self.sales, self.guard),
            "read_pos_connection": ReadPosConnectionUseCase(
                self.credentials, self.links, self.guard
            ),
            "save_pos_credentials": SavePosCredentialsUseCase(
                self.credentials, self.clock, self.guard
            ),
            "delete_pos_credentials": DeletePosCredentialsUseCase(self.credentials, self.guard),
            "list_pos_shops": ListPosShopsUseCase(self.credentials, self.feed, self.guard),
            "link_unit_shop": LinkUnitShopUseCase(
                self.credentials, self.links, self.feed, self.clock, self.guard
            ),
            "unlink_unit_shop": UnlinkUnitShopUseCase(self.links, self.guard),
            "sync_sales": SyncSalesUseCase(
                self.credentials,
                self.links,
                self.timezones,
                self.feed,
                self.sales,
                self.clock,
                self.guard,
            ),
            "sync_recent_sales": SyncRecentSalesUseCase(
                self.credentials,
                self.links,
                self.timezones,
                self.feed,
                self.sales,
                self.clock,
                self.guard,
            ),
            "list_linked_units": ListLinkedUnitsUseCase(self.links),
        }
