"""A montagem de delivery: as entregas próprias, o entregador e o link dele."""

from dataclasses import dataclass

from restaurant_hub.composition.common import Common, IdentityFacades, ModuleHttp
from restaurant_hub.features.delivery.adapters.inbound.http import (
    courier_router,
    dependencies,
    error_handlers,
    pos_import_router,
    router,
)
from restaurant_hub.features.delivery.adapters.out.identity.local_access_guard import (
    LocalAccessGuard,
)
from restaurant_hub.features.delivery.adapters.out.identity.local_unit_timezone_reader import (
    LocalUnitTimezoneReader,
)
from restaurant_hub.features.delivery.adapters.out.pos.local_pos_order_reader import (
    LocalPosOrderReader,
)
from restaurant_hub.features.delivery.adapters.out.postgres.courier_link_repository import (
    PostgresCourierLinkRepository,
)
from restaurant_hub.features.delivery.adapters.out.postgres.courier_repository import (
    PostgresCourierRepository,
)
from restaurant_hub.features.delivery.adapters.out.postgres.delivery_repository import (
    PostgresDeliveryRepository,
)
from restaurant_hub.features.delivery.adapters.out.postgres.delivery_run_repository import (
    PostgresDeliveryRunRepository,
)
from restaurant_hub.features.delivery.adapters.out.postgres.pos_order_repository import (
    PostgresPosOrderRepository,
)
from restaurant_hub.features.delivery.adapters.out.security.courier_link_issuer import (
    Sha256CourierLinkIssuer,
)
from restaurant_hub.features.delivery.application.ports.out.access_guard import AccessGuard
from restaurant_hub.features.delivery.application.use_cases._courier_access import (
    CourierAccess,
    CourierLimits,
)
from restaurant_hub.features.delivery.application.use_cases.cancel_run import CancelRunUseCase
from restaurant_hub.features.delivery.application.use_cases.complete_delivery import (
    CompleteDeliveryUseCase,
)
from restaurant_hub.features.delivery.application.use_cases.create_courier import (
    CreateCourierUseCase,
)
from restaurant_hub.features.delivery.application.use_cases.create_delivery import (
    CreateDeliveryUseCase,
)
from restaurant_hub.features.delivery.application.use_cases.create_run import CreateRunUseCase
from restaurant_hub.features.delivery.application.use_cases.depart_run import DepartRunUseCase
from restaurant_hub.features.delivery.application.use_cases.dispatch_delivery import (
    DispatchDeliveryUseCase,
)
from restaurant_hub.features.delivery.application.use_cases.erase_customer_data import (
    EraseCustomerDataUseCase,
)
from restaurant_hub.features.delivery.application.use_cases.fail_delivery import FailDeliveryUseCase
from restaurant_hub.features.delivery.application.use_cases.get_courier_link import (
    GetCourierLinkUseCase,
)
from restaurant_hub.features.delivery.application.use_cases.get_courier_run import (
    GetCourierRunUseCase,
)
from restaurant_hub.features.delivery.application.use_cases.get_run import GetRunUseCase
from restaurant_hub.features.delivery.application.use_cases.import_pos_orders import (
    ImportPosOrdersUseCase,
)
from restaurant_hub.features.delivery.application.use_cases.issue_courier_link import (
    IssueCourierLinkUseCase,
)
from restaurant_hub.features.delivery.application.use_cases.list_couriers import ListCouriersUseCase
from restaurant_hub.features.delivery.application.use_cases.list_deliveries import (
    ListDeliveriesUseCase,
)
from restaurant_hub.features.delivery.application.use_cases.list_runs import ListRunsUseCase
from restaurant_hub.features.delivery.application.use_cases.record_courier_outcome import (
    RecordCourierOutcomeUseCase,
)
from restaurant_hub.features.delivery.application.use_cases.record_stop_outcome import (
    RecordStopOutcomeUseCase,
)
from restaurant_hub.features.delivery.application.use_cases.revoke_courier_link import (
    RevokeCourierLinkUseCase,
)
from restaurant_hub.features.delivery.application.use_cases.update_courier import (
    UpdateCourierUseCase,
)
from restaurant_hub.features.delivery.application.use_cases.update_delivery import (
    UpdateDeliveryUseCase,
)
from restaurant_hub.features.delivery.application.use_cases.update_run import UpdateRunUseCase
from restaurant_hub.features.pos.application.facade import PosDeliveryOrderFacade
from restaurant_hub.shared.infrastructure.limits.in_memory_request_limiter import (
    InMemoryRequestLimiter,
)


@dataclass
class DeliveryDependencies:
    """Os use cases de delivery e o guard das rotas."""

    create_courier: CreateCourierUseCase
    update_courier: UpdateCourierUseCase
    list_couriers: ListCouriersUseCase
    create_delivery: CreateDeliveryUseCase
    update_delivery: UpdateDeliveryUseCase
    dispatch_delivery: DispatchDeliveryUseCase
    complete_delivery: CompleteDeliveryUseCase
    fail_delivery: FailDeliveryUseCase
    list_deliveries: ListDeliveriesUseCase
    # Sem rota: roda pelo comando `scripts/erase_delivery_customer_data.py` (ADR 12.1.0002).
    erase_customer_data: EraseCustomerDataUseCase
    # Stage 12.3 — a saída.
    cancel_run: CancelRunUseCase
    create_run: CreateRunUseCase
    depart_run: DepartRunUseCase
    get_run: GetRunUseCase
    list_runs: ListRunsUseCase
    record_stop_outcome: RecordStopOutcomeUseCase
    update_run: UpdateRunUseCase
    # Stage 12.4 — o link do entregador: três da equipe e dois sem login.
    get_courier_link: GetCourierLinkUseCase
    issue_courier_link: IssueCourierLinkUseCase
    revoke_courier_link: RevokeCourierLinkUseCase
    get_courier_run: GetCourierRunUseCase
    record_courier_outcome: RecordCourierOutcomeUseCase
    # Stage 12.5: os pedidos trazidos do PDV.
    import_pos_orders: ImportPosOrdersUseCase
    # Anotado com o port, como o guard dos outros módulos.
    access_guard: AccessGuard


def wire_delivery(
    common: Common, identity: IdentityFacades, *, pos_deliveries: PosDeliveryOrderFacade
) -> DeliveryDependencies:
    """Monta delivery, que importa os pedidos do PDV pela fachada de pos."""
    cfg = common.settings
    couriers = PostgresCourierRepository(common.engine)
    deliveries = PostgresDeliveryRepository(common.engine)
    runs = PostgresDeliveryRunRepository(common.engine)
    links = PostgresCourierLinkRepository(common.engine)
    link_issuer = Sha256CourierLinkIssuer()
    timezones = LocalUnitTimezoneReader(identity.units)
    access_guard = LocalAccessGuard(
        access=identity.access, authenticate_request=identity.authenticate_request
    )
    # O link do entregador tem contagem própria: a de ordering tem as chaves dela.
    courier_access = CourierAccess(
        links=links,
        runs=runs,
        issuer=link_issuer,
        limiter=InMemoryRequestLimiter(),
        limits=CourierLimits(
            per_origin=cfg.courier_link_origin_limit,
            refused_per_origin=cfg.courier_link_refused_limit,
            per_run=cfg.courier_link_run_limit,
        ),
    )
    return DeliveryDependencies(
        create_courier=CreateCourierUseCase(
            couriers=couriers,
            ids=common.id_generator,
            guard=access_guard,
        ),
        update_courier=UpdateCourierUseCase(
            couriers=couriers,
            guard=access_guard,
        ),
        list_couriers=ListCouriersUseCase(
            couriers=couriers,
            guard=access_guard,
        ),
        create_delivery=CreateDeliveryUseCase(
            deliveries=deliveries,
            ids=common.id_generator,
            clock=common.clock,
            guard=access_guard,
        ),
        update_delivery=UpdateDeliveryUseCase(
            deliveries=deliveries,
            guard=access_guard,
        ),
        dispatch_delivery=DispatchDeliveryUseCase(
            deliveries=deliveries,
            couriers=couriers,
            runs=runs,
            ids=common.id_generator,
            clock=common.clock,
            guard=access_guard,
        ),
        complete_delivery=CompleteDeliveryUseCase(
            deliveries=deliveries,
            runs=runs,
            clock=common.clock,
            guard=access_guard,
        ),
        fail_delivery=FailDeliveryUseCase(
            deliveries=deliveries,
            runs=runs,
            clock=common.clock,
            guard=access_guard,
        ),
        list_deliveries=ListDeliveriesUseCase(
            deliveries=deliveries,
            timezones=timezones,
            clock=common.clock,
            guard=access_guard,
        ),
        erase_customer_data=EraseCustomerDataUseCase(
            deliveries=deliveries,
            clock=common.clock,
        ),
        cancel_run=CancelRunUseCase(
            runs=runs,
            deliveries=deliveries,
            clock=common.clock,
            guard=access_guard,
        ),
        create_run=CreateRunUseCase(
            runs=runs,
            deliveries=deliveries,
            couriers=couriers,
            ids=common.id_generator,
            clock=common.clock,
            guard=access_guard,
        ),
        depart_run=DepartRunUseCase(
            runs=runs,
            deliveries=deliveries,
            couriers=couriers,
            clock=common.clock,
            guard=access_guard,
        ),
        get_run=GetRunUseCase(
            runs=runs,
            deliveries=deliveries,
            guard=access_guard,
        ),
        list_runs=ListRunsUseCase(
            runs=runs,
            deliveries=deliveries,
            timezones=timezones,
            clock=common.clock,
            guard=access_guard,
        ),
        record_stop_outcome=RecordStopOutcomeUseCase(
            runs=runs,
            deliveries=deliveries,
            clock=common.clock,
            guard=access_guard,
        ),
        update_run=UpdateRunUseCase(
            runs=runs,
            deliveries=deliveries,
            couriers=couriers,
            guard=access_guard,
        ),
        get_courier_link=GetCourierLinkUseCase(runs=runs, links=links, guard=access_guard),
        issue_courier_link=IssueCourierLinkUseCase(
            runs=runs,
            links=links,
            issuer=link_issuer,
            clock=common.clock,
            guard=access_guard,
        ),
        revoke_courier_link=RevokeCourierLinkUseCase(runs=runs, links=links, guard=access_guard),
        get_courier_run=GetCourierRunUseCase(access=courier_access, deliveries=deliveries),
        record_courier_outcome=RecordCourierOutcomeUseCase(
            access=courier_access,
            runs=runs,
            deliveries=deliveries,
            clock=common.clock,
        ),
        import_pos_orders=ImportPosOrdersUseCase(
            pos=LocalPosOrderReader(pos_deliveries),
            orders=PostgresPosOrderRepository(common.engine),
            timezones=timezones,
            ids=common.id_generator,
            clock=common.clock,
            guard=access_guard,
        ),
        access_guard=access_guard,
    )


def wire_delivery_http(deps: DeliveryDependencies) -> tuple[ModuleHttp, ModuleHttp]:
    """As rotas de delivery, em dois blocos: a entrega com o link, e a importação do PDV.

    São blocos porque a ordem das rotas é a do OpenAPI publicado, e entre eles há rotas de outros
    módulos.
    """
    deliveries = ModuleHttp(
        # A segunda é sem login (ADR 12.4.0001).
        routers=(router.router, courier_router.router),
        dependency_overrides={
            dependencies.get_access_guard: lambda: deps.access_guard,
            router._get_create_courier: lambda: deps.create_courier,
            router._get_update_courier: lambda: deps.update_courier,
            router._get_list_couriers: lambda: deps.list_couriers,
            router._get_create_delivery: lambda: deps.create_delivery,
            router._get_update_delivery: lambda: deps.update_delivery,
            router._get_dispatch_delivery: lambda: deps.dispatch_delivery,
            router._get_complete_delivery: lambda: deps.complete_delivery,
            router._get_fail_delivery: lambda: deps.fail_delivery,
            router._get_list_deliveries: lambda: deps.list_deliveries,
            router._get_cancel_run: lambda: deps.cancel_run,
            router._get_create_run: lambda: deps.create_run,
            router._get_depart_run: lambda: deps.depart_run,
            router._get_get_run: lambda: deps.get_run,
            router._get_list_runs: lambda: deps.list_runs,
            router._get_record_stop_outcome: lambda: deps.record_stop_outcome,
            router._get_update_run: lambda: deps.update_run,
            router._get_get_courier_link: lambda: deps.get_courier_link,
            router._get_issue_courier_link: lambda: deps.issue_courier_link,
            router._get_revoke_courier_link: lambda: deps.revoke_courier_link,
            courier_router._get_get_courier_run: lambda: deps.get_courier_run,
            courier_router._get_record_courier_outcome: lambda: deps.record_courier_outcome,
        },
        register_error_handlers=(error_handlers.register_delivery_error_handlers,),
    )
    pos_import = ModuleHttp(
        routers=(pos_import_router.router,),
        dependency_overrides={
            pos_import_router._get_import_pos_orders: lambda: deps.import_pos_orders,
        },
    )
    return deliveries, pos_import
