"""A montagem do hub: os painéis da operação. Não tem banco; só lê os vizinhos (ADR 8.1.0001)."""

from dataclasses import dataclass

from restaurant_hub.composition.common import IdentityFacades, ModuleHttp
from restaurant_hub.features.hub.adapters.inbound.http import dependencies, error_handlers, router
from restaurant_hub.features.hub.adapters.out.identity.local_access_guard import LocalAccessGuard
from restaurant_hub.features.hub.adapters.out.identity.local_unit_directory import (
    LocalUnitDirectory,
)
from restaurant_hub.features.hub.adapters.out.scheduling.local_schedule_read_adapter import (
    LocalScheduleReadAdapter,
)
from restaurant_hub.features.hub.adapters.out.staff.local_staff_read_adapter import (
    LocalStaffReadAdapter,
)
from restaurant_hub.features.hub.adapters.out.timeclock.local_attendance_read_adapter import (
    LocalAttendanceReadAdapter,
)
from restaurant_hub.features.hub.application.ports.out.access_guard import AccessGuard
from restaurant_hub.features.hub.application.use_cases.get_hub_overview import GetHubOverviewUseCase
from restaurant_hub.features.scheduling.application.facade import ScheduleReadFacade
from restaurant_hub.features.staff.application.facade import StaffReadFacade
from restaurant_hub.features.timeclock.application.facade import AttendanceReadFacade


@dataclass
class HubDependencies:
    """O use case do hub e o guard das rotas."""

    get_hub_overview: GetHubOverviewUseCase
    # Anotado com o port, como o guard dos outros módulos.
    access_guard: AccessGuard


def wire_hub(
    identity: IdentityFacades,
    *,
    staff: StaffReadFacade,
    schedule: ScheduleReadFacade,
    attendance: AttendanceReadFacade,
) -> HubDependencies:
    """Monta o hub sobre as fachadas dos quatro vizinhos."""
    access_guard = LocalAccessGuard(
        access=identity.access, authenticate_request=identity.authenticate_request
    )
    return HubDependencies(
        get_hub_overview=GetHubOverviewUseCase(
            schedule=LocalScheduleReadAdapter(schedule),
            staff=LocalStaffReadAdapter(staff),
            attendance=LocalAttendanceReadAdapter(attendance),
            units=LocalUnitDirectory(identity.visible_units),
            guard=access_guard,
        ),
        access_guard=access_guard,
    )


def wire_hub_http(deps: HubDependencies) -> ModuleHttp:
    """As rotas do hub."""
    return ModuleHttp(
        routers=(router.router,),
        dependency_overrides={
            dependencies.get_access_guard: lambda: deps.access_guard,
            router._get_get_hub_overview: lambda: deps.get_hub_overview,
        },
        register_error_handlers=(error_handlers.register_hub_error_handlers,),
    )
