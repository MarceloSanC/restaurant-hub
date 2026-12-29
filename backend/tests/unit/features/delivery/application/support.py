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
from restaurant_hub.features.delivery.application.use_cases.complete_delivery import (
    CompleteDeliveryUseCase,
)
from restaurant_hub.features.delivery.application.use_cases.create_courier import (
    CreateCourierUseCase,
)
from restaurant_hub.features.delivery.application.use_cases.create_delivery import (
    CreateDeliveryUseCase,
)
from restaurant_hub.features.delivery.application.use_cases.dispatch_delivery import (
    DispatchDeliveryUseCase,
)
from restaurant_hub.features.delivery.application.use_cases.fail_delivery import (
    FailDeliveryUseCase,
)
from restaurant_hub.features.delivery.application.use_cases.list_couriers import (
    ListCouriersUseCase,
)
from restaurant_hub.features.delivery.application.use_cases.list_deliveries import (
    ListDeliveriesUseCase,
)
from restaurant_hub.features.delivery.application.use_cases.update_courier import (
    UpdateCourierUseCase,
)
from restaurant_hub.features.delivery.application.use_cases.update_delivery import (
    UpdateDeliveryUseCase,
)
from tests.fakes.features.delivery.in_memory_access_guard import InMemoryAccessGuard
from tests.fakes.features.delivery.in_memory_courier_repository import InMemoryCourierRepository
from tests.fakes.features.delivery.in_memory_delivery_repository import (
    InMemoryDeliveryRepository,
)
from tests.fakes.features.delivery.in_memory_unit_timezones import InMemoryUnitTimezones
from tests.fakes.shared.fake_clock import FakeClock
from tests.fakes.shared.fake_id_generator import FakeIdGenerator
from tests.unit.features.delivery.domain.support import T1, U1, courier, delivery

NOW = datetime(2026, 12, 28, 22, tzinfo=UTC)
DETAILS = DeliveryDetails("Ana", "Rua B, 2", "11 90000-0000", Decimal("12.5"), "Sem cebola")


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
    actor: Any = None

    def __post_init__(self) -> None:
        self.actor = self.guard.issue("ana", T1)
        self.guard.grant(PERMISSION_MANAGE_DELIVERIES, tenant_id=T1, unit_id=U1)
        self.couriers.add(courier())
        self.deliveries.add(delivery())

    def use_cases(self) -> dict[str, Any]:
        """Os use cases que agem em nome de alguém, pelo nome do módulo."""
        cou, dlv, clock, guard = self.couriers, self.deliveries, self.clock, self.guard
        return {
            "create_courier": CreateCourierUseCase(cou, self.ids, guard),
            "update_courier": UpdateCourierUseCase(cou, guard),
            "list_couriers": ListCouriersUseCase(cou, guard),
            "create_delivery": CreateDeliveryUseCase(dlv, self.ids, clock, guard),
            "update_delivery": UpdateDeliveryUseCase(dlv, guard),
            "dispatch_delivery": DispatchDeliveryUseCase(dlv, cou, clock, guard),
            "complete_delivery": CompleteDeliveryUseCase(dlv, clock, guard),
            "fail_delivery": FailDeliveryUseCase(dlv, clock, guard),
            "list_deliveries": ListDeliveriesUseCase(dlv, self.timezones, clock, guard),
        }
