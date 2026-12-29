"""A montagem de ordering: a mesa, o pedido e o envio ao caixa."""

from collections.abc import Callable
from dataclasses import dataclass

from restaurant_hub.composition.common import Common, IdentityFacades, ModuleHttp
from restaurant_hub.features.billing.application.facade import BillingWriteAccessFacade
from restaurant_hub.features.catalog.application.facade import CatalogReadFacade
from restaurant_hub.features.identity.application.facade import AccessPrincipal
from restaurant_hub.features.ordering.adapters.inbound.cli.send_orders_job import SendTableOrdersJob
from restaurant_hub.features.ordering.adapters.inbound.http import (
    dependencies,
    error_handlers,
    public_router,
    router,
    till_router,
)
from restaurant_hub.features.ordering.adapters.out.billing.local_write_permit import (
    LocalWritePermit,
)
from restaurant_hub.features.ordering.adapters.out.catalog.local_menu import LocalMenu
from restaurant_hub.features.ordering.adapters.out.catalog.local_product_codes import (
    LocalProductCodes,
)
from restaurant_hub.features.ordering.adapters.out.identity.local_access_guard import (
    LocalAccessGuard,
)
from restaurant_hub.features.ordering.adapters.out.identity.local_author_names import (
    LocalAuthorNames,
)
from restaurant_hub.features.ordering.adapters.out.identity.local_module_switch import (
    LocalModuleSwitch,
)
from restaurant_hub.features.ordering.adapters.out.pos.local_till import LocalTill
from restaurant_hub.features.ordering.adapters.out.postgres.dining_table_repository import (
    PostgresDiningTableRepository,
)
from restaurant_hub.features.ordering.adapters.out.postgres.order_repository import (
    PostgresOrderRepository,
)
from restaurant_hub.features.ordering.adapters.out.postgres.table_service_repository import (
    PostgresTableServiceRepository,
)
from restaurant_hub.features.ordering.adapters.out.postgres.till_submission_repository import (
    PostgresTillSubmissionRepository,
)
from restaurant_hub.features.ordering.adapters.out.security.random_table_code_generator import (
    RandomTableCodeGenerator,
)
from restaurant_hub.features.ordering.application.ports.out.access_guard import AccessGuard
from restaurant_hub.features.ordering.application.use_cases._table_access import (
    PublicLimits,
    TableAccess,
)
from restaurant_hub.features.ordering.application.use_cases.change_order_status import (
    ChangeOrderStatusUseCase,
)
from restaurant_hub.features.ordering.application.use_cases.close_table_service import (
    CloseTableServiceUseCase,
)
from restaurant_hub.features.ordering.application.use_cases.create_table import CreateTableUseCase
from restaurant_hub.features.ordering.application.use_cases.get_customer_menu import (
    GetCustomerMenuUseCase,
)
from restaurant_hub.features.ordering.application.use_cases.get_customer_orders import (
    GetCustomerOrdersUseCase,
)
from restaurant_hub.features.ordering.application.use_cases.get_table_service import (
    GetTableServiceUseCase,
)
from restaurant_hub.features.ordering.application.use_cases.get_till_sending import (
    GetTillSendingUseCase,
)
from restaurant_hub.features.ordering.application.use_cases.hold_till_order import (
    HoldTillOrderUseCase,
)
from restaurant_hub.features.ordering.application.use_cases.list_due_till_units import (
    ListDueTillUnitsUseCase,
)
from restaurant_hub.features.ordering.application.use_cases.list_kitchen_queue import (
    ListKitchenQueueUseCase,
)
from restaurant_hub.features.ordering.application.use_cases.list_tables import ListTablesUseCase
from restaurant_hub.features.ordering.application.use_cases.list_till_orders import (
    ListTillOrdersUseCase,
)
from restaurant_hub.features.ordering.application.use_cases.open_table_service import (
    OpenTableServiceUseCase,
)
from restaurant_hub.features.ordering.application.use_cases.place_customer_order import (
    PlaceCustomerOrderUseCase,
)
from restaurant_hub.features.ordering.application.use_cases.place_order import PlaceOrderUseCase
from restaurant_hub.features.ordering.application.use_cases.resend_till_order import (
    ResendTillOrderUseCase,
)
from restaurant_hub.features.ordering.application.use_cases.rotate_table_code import (
    RotateTableCodeUseCase,
)
from restaurant_hub.features.ordering.application.use_cases.send_due_orders import (
    SendDueOrdersUseCase,
)
from restaurant_hub.features.ordering.application.use_cases.settle_till_order import (
    SettleTillOrderUseCase,
)
from restaurant_hub.features.ordering.application.use_cases.update_table import UpdateTableUseCase
from restaurant_hub.features.pos.application.facade import PosOrderFacade
from restaurant_hub.shared.infrastructure.limits.in_memory_request_limiter import (
    InMemoryRequestLimiter,
)

__all__ = [
    "OrderingDependencies",
    "SendTableOrdersJob",
    "wire_ordering",
    "wire_ordering_command",
    "wire_ordering_http",
]


@dataclass
class OrderingDependencies:
    """Os use cases de ordering e o guard das rotas."""

    change_order_status: ChangeOrderStatusUseCase
    close_table_service: CloseTableServiceUseCase
    create_table: CreateTableUseCase
    get_table_service: GetTableServiceUseCase
    list_kitchen_queue: ListKitchenQueueUseCase
    list_tables: ListTablesUseCase
    open_table_service: OpenTableServiceUseCase
    place_order: PlaceOrderUseCase
    rotate_table_code: RotateTableCodeUseCase
    update_table: UpdateTableUseCase
    # Anotado com o port, como o guard dos outros módulos: é o consumido pela borda.
    access_guard: AccessGuard
    # Stage 11.4 — sem login: pelo código da mesa, e não pelo guard.
    get_customer_menu: GetCustomerMenuUseCase
    get_customer_orders: GetCustomerOrdersUseCase
    place_customer_order: PlaceCustomerOrderUseCase
    # Stage 11.5 — o envio ao caixa: quatro rotas, e dois que só o comando agendado usa.
    # Issue #453 — e a rota que diz se a unidade envia.
    get_till_sending: GetTillSendingUseCase
    hold_till_order: HoldTillOrderUseCase
    list_till_orders: ListTillOrdersUseCase
    resend_till_order: ResendTillOrderUseCase
    settle_till_order: SettleTillOrderUseCase
    list_due_till_units: ListDueTillUnitsUseCase
    send_due_orders: SendDueOrdersUseCase


def wire_ordering(
    common: Common,
    identity: IdentityFacades,
    *,
    catalog: CatalogReadFacade,
    pos_orders: PosOrderFacade,
    write_access: BillingWriteAccessFacade,
) -> OrderingDependencies:
    """Monta ordering.

    O cardápio e o código do produto vêm da fachada de catalog, o caixa da de pos, e a de billing
    diz se o restaurante da mesa pode gravar.
    """
    cfg = common.settings
    tables = PostgresDiningTableRepository(common.engine)
    services = PostgresTableServiceRepository(common.engine)
    orders = PostgresOrderRepository(common.engine)
    submissions = PostgresTillSubmissionRepository(common.engine)
    codes = RandomTableCodeGenerator()
    menu = LocalMenu(catalog)
    product_codes = LocalProductCodes(catalog)
    till = LocalTill(pos_orders)
    authors = LocalAuthorNames(identity.account_names)
    access_guard = LocalAccessGuard(
        access=identity.access, authenticate_request=identity.authenticate_request
    )
    # O cliente na mesa entra pelo código dela, sem token (Stage 11.4). Um limitador só para as
    # três rotas: é ele que guarda a contagem.
    table_access = TableAccess(
        tables=tables,
        modules=LocalModuleSwitch(identity.modules),
        permit=LocalWritePermit(write_access),
        limiter=InMemoryRequestLimiter(),
        limits=PublicLimits(
            per_origin=cfg.table_ordering_origin_limit,
            refused_per_origin=cfg.table_ordering_refused_limit,
            per_table=cfg.table_ordering_table_limit,
            orders_per_table=cfg.table_ordering_order_limit,
        ),
    )
    return OrderingDependencies(
        change_order_status=ChangeOrderStatusUseCase(
            orders=orders,
            clock=common.clock,
            guard=access_guard,
        ),
        close_table_service=CloseTableServiceUseCase(
            services=services,
            clock=common.clock,
            guard=access_guard,
        ),
        create_table=CreateTableUseCase(
            tables=tables,
            codes=codes,
            ids=common.id_generator,
            guard=access_guard,
        ),
        get_table_service=GetTableServiceUseCase(
            services=services,
            tables=tables,
            orders=orders,
            authors=authors,
            guard=access_guard,
        ),
        list_kitchen_queue=ListKitchenQueueUseCase(
            orders=orders,
            tables=tables,
            authors=authors,
            guard=access_guard,
        ),
        list_tables=ListTablesUseCase(
            tables=tables,
            services=services,
            guard=access_guard,
        ),
        open_table_service=OpenTableServiceUseCase(
            services=services,
            ids=common.id_generator,
            clock=common.clock,
            guard=access_guard,
        ),
        place_order=PlaceOrderUseCase(
            orders=orders,
            menu=menu,
            ids=common.id_generator,
            clock=common.clock,
            till=till,
            guard=access_guard,
        ),
        rotate_table_code=RotateTableCodeUseCase(
            tables=tables,
            codes=codes,
            guard=access_guard,
        ),
        update_table=UpdateTableUseCase(
            tables=tables,
            guard=access_guard,
        ),
        access_guard=access_guard,
        get_customer_menu=GetCustomerMenuUseCase(
            access=table_access,
            services=services,
            menu=menu,
        ),
        get_customer_orders=GetCustomerOrdersUseCase(
            access=table_access,
            services=services,
            orders=orders,
        ),
        place_customer_order=PlaceCustomerOrderUseCase(
            access=table_access,
            services=services,
            orders=orders,
            menu=menu,
            ids=common.id_generator,
            clock=common.clock,
            till=till,
        ),
        get_till_sending=GetTillSendingUseCase(till=till, guard=access_guard),
        hold_till_order=HoldTillOrderUseCase(
            submissions=submissions,
            orders=orders,
            guard=access_guard,
        ),
        list_till_orders=ListTillOrdersUseCase(
            submissions=submissions,
            orders=orders,
            tables=tables,
            product_codes=product_codes,
            clock=common.clock,
            guard=access_guard,
        ),
        resend_till_order=ResendTillOrderUseCase(
            submissions=submissions,
            orders=orders,
            clock=common.clock,
            guard=access_guard,
        ),
        settle_till_order=SettleTillOrderUseCase(
            submissions=submissions,
            orders=orders,
            clock=common.clock,
            guard=access_guard,
        ),
        list_due_till_units=ListDueTillUnitsUseCase(submissions=submissions, clock=common.clock),
        send_due_orders=SendDueOrdersUseCase(
            submissions=submissions,
            orders=orders,
            tables=tables,
            product_codes=product_codes,
            till=till,
            clock=common.clock,
            guard=access_guard,
        ),
    )


def wire_ordering_http(deps: OrderingDependencies) -> ModuleHttp:
    """As rotas de ordering: a equipe, o cliente na mesa e a lista do caixa."""
    return ModuleHttp(
        # A do meio é sem login (ADR 11.4.0001).
        routers=(router.router, public_router.router, till_router.router),
        dependency_overrides={
            dependencies.get_access_guard: lambda: deps.access_guard,
            router._get_change_order_status: lambda: deps.change_order_status,
            router._get_close_table_service: lambda: deps.close_table_service,
            router._get_create_table: lambda: deps.create_table,
            router._get_get_table_service: lambda: deps.get_table_service,
            router._get_list_kitchen_queue: lambda: deps.list_kitchen_queue,
            router._get_list_tables: lambda: deps.list_tables,
            router._get_open_table_service: lambda: deps.open_table_service,
            router._get_place_order: lambda: deps.place_order,
            router._get_rotate_table_code: lambda: deps.rotate_table_code,
            router._get_update_table: lambda: deps.update_table,
            public_router._get_get_customer_menu: lambda: deps.get_customer_menu,
            public_router._get_get_customer_orders: lambda: deps.get_customer_orders,
            public_router._get_place_customer_order: lambda: deps.place_customer_order,
            till_router._get_get_till_sending: lambda: deps.get_till_sending,
            till_router._get_hold_till_order: lambda: deps.hold_till_order,
            till_router._get_list_till_orders: lambda: deps.list_till_orders,
            till_router._get_resend_till_order: lambda: deps.resend_till_order,
            till_router._get_settle_till_order: lambda: deps.settle_till_order,
        },
        register_error_handlers=(error_handlers.register_ordering_error_handlers,),
    )


def wire_ordering_command(
    deps: OrderingDependencies, issue_actor: Callable[[str], AccessPrincipal]
) -> SendTableOrdersJob:
    """O trabalho do comando `send-table-orders`, com a emissão só da finalidade dele."""
    return SendTableOrdersJob(
        list_units=deps.list_due_till_units,
        send_orders=deps.send_due_orders,
        issue_actor=issue_actor,
    )
