"""O ambiente dos use cases de delivery sobre os fakes."""

from dataclasses import dataclass, field
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any
from zoneinfo import ZoneInfo

from restaurant_hub.features.delivery.application.dtos.commands import DeliveryDetails
from restaurant_hub.features.delivery.application.ports.out.access_guard import (
    PERMISSION_MANAGE_DELIVERIES,
)
from restaurant_hub.features.delivery.application.use_cases._courier_access import (
    CourierAccess,
    CourierLimits,
)
from restaurant_hub.features.delivery.application.use_cases.cancel_run import (
    CancelRunUseCase,
)
from restaurant_hub.features.delivery.application.use_cases.complete_delivery import (
    CompleteDeliveryUseCase,
)
from restaurant_hub.features.delivery.application.use_cases.create_courier import (
    CreateCourierUseCase,
)
from restaurant_hub.features.delivery.application.use_cases.create_delivery import (
    CreateDeliveryUseCase,
)
from restaurant_hub.features.delivery.application.use_cases.create_run import (
    CreateRunUseCase,
)
from restaurant_hub.features.delivery.application.use_cases.depart_run import (
    DepartRunUseCase,
)
from restaurant_hub.features.delivery.application.use_cases.dispatch_delivery import (
    DispatchDeliveryUseCase,
)
from restaurant_hub.features.delivery.application.use_cases.fail_delivery import (
    FailDeliveryUseCase,
)
from restaurant_hub.features.delivery.application.use_cases.get_courier_link import (
    GetCourierLinkUseCase,
)
from restaurant_hub.features.delivery.application.use_cases.get_courier_run import (
    GetCourierRunUseCase,
)
from restaurant_hub.features.delivery.application.use_cases.get_run import (
    GetRunUseCase,
)
from restaurant_hub.features.delivery.application.use_cases.import_pos_orders import (
    ImportPosOrdersUseCase,
)
from restaurant_hub.features.delivery.application.use_cases.issue_courier_link import (
    IssueCourierLinkUseCase,
)
from restaurant_hub.features.delivery.application.use_cases.list_couriers import (
    ListCouriersUseCase,
)
from restaurant_hub.features.delivery.application.use_cases.list_deliveries import (
    ListDeliveriesUseCase,
)
from restaurant_hub.features.delivery.application.use_cases.list_runs import (
    ListRunsUseCase,
)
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
from restaurant_hub.features.delivery.application.use_cases.update_run import (
    UpdateRunUseCase,
)
from tests.fakes.features.delivery.fake_courier_link_issuer import FakeCourierLinkIssuer
from tests.fakes.features.delivery.in_memory_access_guard import InMemoryAccessGuard
from tests.fakes.features.delivery.in_memory_courier_link_repository import (
    InMemoryCourierLinkRepository,
)
from tests.fakes.features.delivery.in_memory_courier_repository import InMemoryCourierRepository
from tests.fakes.features.delivery.in_memory_delivery_repository import (
    InMemoryDeliveryRepository,
)
from tests.fakes.features.delivery.in_memory_delivery_run_repository import (
    InMemoryDeliveryRunRepository,
)
from tests.fakes.features.delivery.in_memory_pos_order_repository import (
    InMemoryPosOrderRepository,
)
from tests.fakes.features.delivery.in_memory_pos_orders import InMemoryPosOrders
from tests.fakes.features.delivery.in_memory_unit_timezones import InMemoryUnitTimezones
from tests.fakes.shared.fake_clock import FakeClock
from tests.fakes.shared.fake_id_generator import FakeIdGenerator
from tests.fakes.shared.fake_request_limiter import FakeRequestLimiter
from tests.unit.features.delivery.domain.support import T1, U1, courier, delivery, run

NOW = datetime(2026, 12, 28, 22, tzinfo=UTC)
DETAILS = DeliveryDetails("Ana", "Rua B, 2", "11 90000-0000", Decimal("12.5"), "Sem cebola")

LIMITS = CourierLimits(per_origin=40, refused_per_origin=15, per_run=20)


@dataclass
class World:
    """Os fakes, com o entregador `c1` e a entrega pendente `d1` na unidade `u1`."""

    guard: InMemoryAccessGuard = field(default_factory=InMemoryAccessGuard)
    couriers: InMemoryCourierRepository = field(default_factory=InMemoryCourierRepository)
    deliveries: InMemoryDeliveryRepository = field(default_factory=InMemoryDeliveryRepository)
    timezones: InMemoryUnitTimezones = field(
        default_factory=lambda: InMemoryUnitTimezones({(T1, U1): ZoneInfo("America/Sao_Paulo")})
    )
    clock: FakeClock = field(default_factory=lambda: FakeClock(NOW))
    ids: FakeIdGenerator = field(default_factory=FakeIdGenerator)
    links: InMemoryCourierLinkRepository = field(default_factory=InMemoryCourierLinkRepository)
    issuer: FakeCourierLinkIssuer = field(default_factory=FakeCourierLinkIssuer)
    limiter: FakeRequestLimiter = field(default_factory=FakeRequestLimiter)
    actor: Any = None
    pos: InMemoryPosOrders = field(default_factory=InMemoryPosOrders)
    runs: InMemoryDeliveryRunRepository = field(init=False)
    pos_orders: InMemoryPosOrderRepository = field(init=False)

    def __post_init__(self) -> None:
        self.runs = InMemoryDeliveryRunRepository(self.deliveries)
        self.pos_orders = InMemoryPosOrderRepository(self.deliveries, self.runs)
        self.actor = self.guard.issue("ana", T1)
        self.guard.grant(PERMISSION_MANAGE_DELIVERIES, tenant_id=T1, unit_id=U1)
        self.couriers.add(courier())
        self.deliveries.add(delivery())

    def use_cases(self) -> dict[str, Any]:
        """Os use cases com rota, pelo nome do módulo."""
        cou, dlv, clock, guard = self.couriers, self.deliveries, self.clock, self.guard
        runs, ids, zones = self.runs, self.ids, self.timezones
        links, issuer = self.links, self.issuer
        access = CourierAccess(links, runs, issuer, self.limiter, LIMITS)
        return {
            "create_courier": CreateCourierUseCase(cou, self.ids, guard),
            "update_courier": UpdateCourierUseCase(cou, guard),
            "list_couriers": ListCouriersUseCase(cou, guard),
            "create_delivery": CreateDeliveryUseCase(dlv, self.ids, clock, guard),
            "update_delivery": UpdateDeliveryUseCase(dlv, guard),
            "dispatch_delivery": DispatchDeliveryUseCase(dlv, cou, runs, ids, clock, guard),
            "complete_delivery": CompleteDeliveryUseCase(dlv, runs, clock, guard),
            "fail_delivery": FailDeliveryUseCase(dlv, runs, clock, guard),
            "list_deliveries": ListDeliveriesUseCase(dlv, self.timezones, clock, guard),
            "create_run": CreateRunUseCase(runs, dlv, cou, ids, clock, guard),
            "update_run": UpdateRunUseCase(runs, dlv, cou, guard),
            "depart_run": DepartRunUseCase(runs, dlv, cou, clock, guard),
            "cancel_run": CancelRunUseCase(runs, dlv, clock, guard),
            "record_stop_outcome": RecordStopOutcomeUseCase(runs, dlv, clock, guard),
            "get_run": GetRunUseCase(runs, dlv, guard),
            "list_runs": ListRunsUseCase(runs, dlv, zones, clock, guard),
            "issue_courier_link": IssueCourierLinkUseCase(runs, links, issuer, clock, guard),
            "get_courier_link": GetCourierLinkUseCase(runs, links, guard),
            "revoke_courier_link": RevokeCourierLinkUseCase(runs, links, guard),
            "get_courier_run": GetCourierRunUseCase(access, dlv),
            "record_courier_outcome": RecordCourierOutcomeUseCase(access, runs, dlv, clock),
            "import_pos_orders": ImportPosOrdersUseCase(
                self.pos, self.pos_orders, zones, ids, clock, guard
            ),
        }

    def plan_run(self, *, departed: bool = False) -> None:
        """Põe a entrega `d1` na saída `r1`, em montagem (versão 1) ou em rota (versão 2)."""
        planned = run("d1")
        self.runs.add(planned, [delivery().include_in_run()])
        if departed:
            left = planned.depart(courier(), NOW)
            self.runs.update(left, [delivery().include_in_run().dispatch(courier(), NOW)])
