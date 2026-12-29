"""A montagem de timeclock: o ponto, lido do relógio RHiD."""

from collections.abc import Callable
from dataclasses import dataclass

from restaurant_hub.composition.common import Common, IdentityFacades, ModuleHttp
from restaurant_hub.features.identity.application.facade import AccessPrincipal
from restaurant_hub.features.scheduling.application.facade import ScheduleReadFacade
from restaurant_hub.features.staff.application.facade import StaffReadFacade
from restaurant_hub.features.timeclock.adapters.inbound.cli.time_record_sync_job import (
    ClockAddress,
    TimeRecordSyncJob,
)
from restaurant_hub.features.timeclock.adapters.inbound.http import (
    dependencies,
    error_handlers,
    router,
)
from restaurant_hub.features.timeclock.adapters.out.controlid.configured_sources import (
    ConfiguredSources,
)
from restaurant_hub.features.timeclock.adapters.out.controlid.rhid_client import RhidClient
from restaurant_hub.features.timeclock.adapters.out.controlid.rhid_time_record_source import (
    RhidTimeRecordSource,
)
from restaurant_hub.features.timeclock.adapters.out.identity.local_access_guard import (
    LocalAccessGuard,
)
from restaurant_hub.features.timeclock.adapters.out.identity.local_unit_timezone import (
    LocalUnitTimezone,
)
from restaurant_hub.features.timeclock.adapters.out.postgres.clock_person_link_repository import (
    PostgresClockPersonLinkRepository,
)
from restaurant_hub.features.timeclock.adapters.out.postgres.time_record_repository import (
    PostgresTimeRecordRepository,
)
from restaurant_hub.features.timeclock.adapters.out.postgres.tolerance_config_repository import (
    PostgresToleranceConfigRepository,
)
from restaurant_hub.features.timeclock.adapters.out.scheduling.local_schedule_read_adapter import (
    LocalScheduleReadAdapter,
)
from restaurant_hub.features.timeclock.adapters.out.staff.local_staff_read_adapter import (
    LocalStaffReadAdapter,
)
from restaurant_hub.features.timeclock.application.facade import (
    AttendanceReadFacade,
    ClockLinkUsageFacade,
)
from restaurant_hub.features.timeclock.application.ports.out.access_guard import AccessGuard
from restaurant_hub.features.timeclock.application.use_cases.get_attendance import (
    GetAttendanceUseCase,
)
from restaurant_hub.features.timeclock.application.use_cases.get_tolerances import (
    GetTolerancesUseCase,
)
from restaurant_hub.features.timeclock.application.use_cases.link_clock_person import (
    LinkClockPersonUseCase,
)
from restaurant_hub.features.timeclock.application.use_cases.list_clock_people import (
    ListClockPeopleUseCase,
)
from restaurant_hub.features.timeclock.application.use_cases.sync_time_records import (
    SyncTimeRecordsUseCase,
)
from restaurant_hub.features.timeclock.application.use_cases.unlink_clock_person import (
    UnlinkClockPersonUseCase,
)
from restaurant_hub.features.timeclock.application.use_cases.update_tolerances import (
    UpdateTolerancesUseCase,
)
from restaurant_hub.shared.infrastructure.config.settings import Settings

__all__ = [
    "TimeRecordSyncJob",
    "TimeclockDependencies",
    "TimeclockModule",
    "wire_timeclock",
    "wire_timeclock_command",
    "wire_timeclock_http",
    "wire_timeclock_usage",
]

# O RHiD é lido dentro de uma requisição (ADR 7.5.0001): fora do ar, a resposta sai em até 41 s.
# A página menor que o teto do RHiD é o que cabe nesse tempo; quem chama repete com `has_more`.
_RHID_TIMEOUT_SECONDS = 20.0
_RHID_ATTEMPTS = 2
_RHID_PAGE_LIMIT = 10_000


@dataclass
class TimeclockDependencies:
    """Os use cases de timeclock e o guard das rotas."""

    get_attendance: GetAttendanceUseCase
    get_tolerances: GetTolerancesUseCase
    link_clock_person: LinkClockPersonUseCase
    list_clock_people: ListClockPeopleUseCase
    sync_time_records: SyncTimeRecordsUseCase
    unlink_clock_person: UnlinkClockPersonUseCase
    update_tolerances: UpdateTolerancesUseCase
    # Anotado com o port, como o guard dos outros módulos: é o consumido pela borda.
    access_guard: AccessGuard


@dataclass(frozen=True)
class TimeclockModule:
    """O contêiner das rotas e o que os outros módulos leem."""

    container: TimeclockDependencies
    attendance: AttendanceReadFacade


def wire_timeclock(
    common: Common,
    identity: IdentityFacades,
    *,
    staff_read: StaffReadFacade,
    schedule_read: ScheduleReadFacade,
) -> TimeclockModule:
    """Monta timeclock, um gateway por vizinho lido (ADR 7.4.0002)."""
    cfg = common.settings
    catalog = ConfiguredSources.from_declarations(cfg.timeclock_sources)
    source = RhidTimeRecordSource(
        client=RhidClient(timeout_seconds=_RHID_TIMEOUT_SECONDS, attempts=_RHID_ATTEMPTS),
        resolve_config=catalog.resolve,
        person_key=catalog.person_key(cfg.timeclock_person_key),
        page_limit=_RHID_PAGE_LIMIT,
    )
    records = PostgresTimeRecordRepository(common.engine)
    links = PostgresClockPersonLinkRepository(common.engine)
    config = PostgresToleranceConfigRepository(common.engine)
    timezones = LocalUnitTimezone(identity.units)
    staff = LocalStaffReadAdapter(staff_read)
    schedule = LocalScheduleReadAdapter(schedule_read)
    access_guard = LocalAccessGuard(
        access=identity.access, authenticate_request=identity.authenticate_request
    )
    # O mesmo use case serve a rota e a fachada que o hub lê (ADR 8.1.0001).
    get_attendance = GetAttendanceUseCase(
        schedule=schedule,
        staff=staff,
        records=records,
        links=links,
        catalog=catalog,
        config=config,
        timezones=timezones,
        guard=access_guard,
    )
    container = TimeclockDependencies(
        get_attendance=get_attendance,
        get_tolerances=GetTolerancesUseCase(config=config, guard=access_guard),
        link_clock_person=LinkClockPersonUseCase(
            source=source,
            catalog=catalog,
            records=records,
            links=links,
            staff=staff,
            timezones=timezones,
            guard=access_guard,
        ),
        list_clock_people=ListClockPeopleUseCase(
            source=source,
            catalog=catalog,
            records=records,
            links=links,
            timezones=timezones,
            guard=access_guard,
        ),
        sync_time_records=SyncTimeRecordsUseCase(
            source=source,
            catalog=catalog,
            records=records,
            timezones=timezones,
            clock=common.clock,
            guard=access_guard,
        ),
        unlink_clock_person=UnlinkClockPersonUseCase(links=links, guard=access_guard),
        update_tolerances=UpdateTolerancesUseCase(config=config, guard=access_guard),
        access_guard=access_guard,
    )
    return TimeclockModule(container=container, attendance=AttendanceReadFacade(get_attendance))


def wire_timeclock_usage(common: Common) -> ClockLinkUsageFacade:
    """O que staff pergunta antes de apagar. Montada à parte e antes: timeclock já lê staff."""
    return ClockLinkUsageFacade(PostgresClockPersonLinkRepository(common.engine))


def wire_timeclock_http(deps: TimeclockDependencies) -> ModuleHttp:
    """As rotas de timeclock."""
    return ModuleHttp(
        routers=(router.router,),
        dependency_overrides={
            dependencies.get_access_guard: lambda: deps.access_guard,
            router._get_get_attendance: lambda: deps.get_attendance,
            router._get_get_tolerances: lambda: deps.get_tolerances,
            router._get_link_clock_person: lambda: deps.link_clock_person,
            router._get_list_clock_people: lambda: deps.list_clock_people,
            router._get_sync_time_records: lambda: deps.sync_time_records,
            router._get_unlink_clock_person: lambda: deps.unlink_clock_person,
            router._get_update_tolerances: lambda: deps.update_tolerances,
        },
        register_error_handlers=(error_handlers.register_timeclock_error_handlers,),
    )


def wire_timeclock_command(
    deps: TimeclockDependencies,
    issue_actor: Callable[[str], AccessPrincipal],
    *,
    settings: Settings,
) -> TimeRecordSyncJob:
    """O trabalho do comando `sync-timeclock`, com a emissão só da finalidade dele."""
    return TimeRecordSyncJob(
        clocks=tuple(
            ClockAddress(source.tenant_id, source.unit_id, source.source_id)
            for source in settings.timeclock_sources
        ),
        sync_time_records=deps.sync_time_records,
        issue_actor=issue_actor,
    )
