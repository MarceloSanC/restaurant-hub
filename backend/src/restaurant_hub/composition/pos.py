"""A montagem de pos: a venda diária e a ligação com o PDV."""

from collections.abc import Callable
from dataclasses import dataclass

from restaurant_hub.composition.common import Common, IdentityFacades, ModuleHttp
from restaurant_hub.features.identity.application.facade import AccessPrincipal
from restaurant_hub.features.pos.adapters.inbound.cli.sales_sync_job import SalesSyncJob
from restaurant_hub.features.pos.adapters.inbound.http import dependencies, error_handlers, router
from restaurant_hub.features.pos.adapters.out.eyemobile.eyemobile_client import EyemobileClient
from restaurant_hub.features.pos.adapters.out.eyemobile.eyemobile_delivery_orders import (
    EyemobileDeliveryOrders,
)
from restaurant_hub.features.pos.adapters.out.eyemobile.eyemobile_order_intake import (
    EyemobileOrderIntake,
)
from restaurant_hub.features.pos.adapters.out.eyemobile.eyemobile_sales_feed import (
    EyemobileSalesFeed,
)
from restaurant_hub.features.pos.adapters.out.fernet.credential_cipher import CredentialCipher
from restaurant_hub.features.pos.adapters.out.identity.local_access_guard import LocalAccessGuard
from restaurant_hub.features.pos.adapters.out.identity.local_author_names import LocalAuthorNames
from restaurant_hub.features.pos.adapters.out.identity.local_unit_timezone_reader import (
    LocalUnitTimezoneReader,
)
from restaurant_hub.features.pos.adapters.out.postgres.pos_credential_repository import (
    PostgresPosCredentialRepository,
)
from restaurant_hub.features.pos.adapters.out.postgres.sales_day_repository import (
    PostgresSalesDayRepository,
)
from restaurant_hub.features.pos.adapters.out.postgres.shop_link_repository import (
    PostgresShopLinkRepository,
)
from restaurant_hub.features.pos.application.facade import (
    PosDeliveryOrderFacade,
    PosOrderFacade,
    PosProductFacade,
    SalesReadFacade,
)
from restaurant_hub.features.pos.application.ports.out.access_guard import AccessGuard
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
from restaurant_hub.features.pos.application.use_cases.read_sales_month import ReadSalesMonthUseCase
from restaurant_hub.features.pos.application.use_cases.save_pos_credentials import (
    SavePosCredentialsUseCase,
)
from restaurant_hub.features.pos.application.use_cases.sync_recent_sales import (
    SyncRecentSalesUseCase,
)
from restaurant_hub.features.pos.application.use_cases.sync_sales import SyncSalesUseCase
from restaurant_hub.features.pos.application.use_cases.unlink_unit_shop import UnlinkUnitShopUseCase

__all__ = [
    "PosDependencies",
    "PosModule",
    "SalesSyncJob",
    "wire_pos",
    "wire_pos_command",
    "wire_pos_http",
]


@dataclass
class PosDependencies:
    """Os use cases de pos e o guard das rotas."""

    import_sales_file: ImportSalesFileUseCase
    read_sales_day: ReadSalesDayUseCase
    read_sales_month: ReadSalesMonthUseCase
    delete_pos_credentials: DeletePosCredentialsUseCase
    link_unit_shop: LinkUnitShopUseCase
    list_pos_shops: ListPosShopsUseCase
    read_pos_connection: ReadPosConnectionUseCase
    save_pos_credentials: SavePosCredentialsUseCase
    sync_sales: SyncSalesUseCase
    unlink_unit_shop: UnlinkUnitShopUseCase
    # Stage 10.4: sem rota; quem os usa é o comando agendado (`CommandDependencies`).
    list_linked_units: ListLinkedUnitsUseCase
    sync_recent_sales: SyncRecentSalesUseCase
    # Anotado com o port, como o guard dos outros módulos: é o consumido pela borda.
    access_guard: AccessGuard


@dataclass(frozen=True)
class PosModule:
    """O contêiner das rotas e o que os outros módulos leem, uma fachada por assunto."""

    container: PosDependencies
    products: PosProductFacade
    orders: PosOrderFacade
    delivery_orders: PosDeliveryOrderFacade
    sales: SalesReadFacade


def wire_pos(common: Common, identity: IdentityFacades) -> PosModule:
    """Monta pos e as fachadas dele, todas sobre as mesmas chaves e ligações das rotas."""
    cfg = common.settings
    sales = PostgresSalesDayRepository(common.engine)
    # A cifra lê as chaves do servidor aqui, e a malformada derruba o boot; sem nenhuma, só a
    # ligação com o PDV fica de fora (ADR 10.3.0001).
    credentials = PostgresPosCredentialRepository(
        common.engine, CredentialCipher(cfg.pos_credential_keys.get_secret_value())
    )
    shop_links = PostgresShopLinkRepository(common.engine)
    feed = EyemobileSalesFeed(EyemobileClient(base_url=cfg.eyemobile_base_url))
    timezones = LocalUnitTimezoneReader(identity.units)
    authors = LocalAuthorNames(identity.account_names)
    access_guard = LocalAccessGuard(
        access=identity.access, authenticate_request=identity.authenticate_request
    )
    container = PosDependencies(
        import_sales_file=ImportSalesFileUseCase(
            sales=sales, clock=common.clock, guard=access_guard
        ),
        read_sales_day=ReadSalesDayUseCase(sales=sales, authors=authors, guard=access_guard),
        read_sales_month=ReadSalesMonthUseCase(sales=sales, guard=access_guard),
        delete_pos_credentials=DeletePosCredentialsUseCase(
            credentials=credentials, guard=access_guard
        ),
        link_unit_shop=LinkUnitShopUseCase(
            credentials=credentials,
            links=shop_links,
            feed=feed,
            clock=common.clock,
            guard=access_guard,
        ),
        list_pos_shops=ListPosShopsUseCase(credentials=credentials, feed=feed, guard=access_guard),
        read_pos_connection=ReadPosConnectionUseCase(
            credentials=credentials, links=shop_links, guard=access_guard
        ),
        save_pos_credentials=SavePosCredentialsUseCase(
            credentials=credentials, clock=common.clock, guard=access_guard
        ),
        sync_sales=SyncSalesUseCase(
            credentials=credentials,
            links=shop_links,
            timezones=timezones,
            feed=feed,
            sales=sales,
            clock=common.clock,
            guard=access_guard,
        ),
        list_linked_units=ListLinkedUnitsUseCase(links=shop_links),
        sync_recent_sales=SyncRecentSalesUseCase(
            credentials=credentials,
            links=shop_links,
            timezones=timezones,
            feed=feed,
            sales=sales,
            clock=common.clock,
            guard=access_guard,
        ),
        unlink_unit_shop=UnlinkUnitShopUseCase(links=shop_links, guard=access_guard),
        access_guard=access_guard,
    )
    return PosModule(
        container=container,
        products=PosProductFacade(credentials=credentials, feed=feed),
        orders=PosOrderFacade(
            credentials=credentials,
            links=shop_links,
            intake=EyemobileOrderIntake(
                EyemobileClient(base_url=cfg.eyemobile_base_url), common.clock
            ),
            enabled=cfg.pos_order_sending_enabled,
        ),
        delivery_orders=PosDeliveryOrderFacade(
            credentials=credentials,
            links=shop_links,
            feed=EyemobileDeliveryOrders(EyemobileClient(base_url=cfg.eyemobile_base_url)),
        ),
        sales=SalesReadFacade(sales=sales),
    )


def wire_pos_http(deps: PosDependencies) -> ModuleHttp:
    """As rotas de pos."""
    return ModuleHttp(
        routers=(router.router,),
        dependency_overrides={
            dependencies.get_access_guard: lambda: deps.access_guard,
            router._get_import_sales_file: lambda: deps.import_sales_file,
            router._get_read_sales_day: lambda: deps.read_sales_day,
            router._get_read_sales_month: lambda: deps.read_sales_month,
            router._get_delete_pos_credentials: lambda: deps.delete_pos_credentials,
            router._get_link_unit_shop: lambda: deps.link_unit_shop,
            router._get_list_pos_shops: lambda: deps.list_pos_shops,
            router._get_read_pos_connection: lambda: deps.read_pos_connection,
            router._get_save_pos_credentials: lambda: deps.save_pos_credentials,
            router._get_sync_sales: lambda: deps.sync_sales,
            router._get_unlink_unit_shop: lambda: deps.unlink_unit_shop,
        },
        register_error_handlers=(error_handlers.register_pos_error_handlers,),
    )


def wire_pos_command(
    deps: PosDependencies, issue_actor: Callable[[str], AccessPrincipal]
) -> SalesSyncJob:
    """O trabalho do comando `sync-sales`, com a emissão só da finalidade dele."""
    return SalesSyncJob(
        list_units=deps.list_linked_units,
        sync_sales=deps.sync_recent_sales,
        issue_actor=issue_actor,
    )
