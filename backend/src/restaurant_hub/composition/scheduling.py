"""A montagem de scheduling: a escala de funcionários."""

from dataclasses import dataclass

from restaurant_hub.composition.common import Common, IdentityFacades, ModuleHttp
from restaurant_hub.features.scheduling.adapters.inbound.http import (
    dependencies,
    error_handlers,
    router,
)
from restaurant_hub.features.scheduling.adapters.out.identity.local_access_guard import (
    LocalAccessGuard,
)
from restaurant_hub.features.scheduling.adapters.out.identity.local_login_email_directory import (
    LocalLoginEmailDirectory,
)
from restaurant_hub.features.scheduling.adapters.out.postgres.schedule_config_repository import (
    PostgresScheduleConfigRepository,
)
from restaurant_hub.features.scheduling.adapters.out.postgres.schedule_repository import (
    PostgresScheduleRepository,
)
from restaurant_hub.features.scheduling.adapters.out.staff.local_staff_read_adapter import (
    LocalStaffReadAdapter,
)
from restaurant_hub.features.scheduling.application.facade import (
    ScheduleReadFacade,
    ScheduleUsageFacade,
)
from restaurant_hub.features.scheduling.application.ports.out.access_guard import AccessGuard
from restaurant_hub.features.scheduling.application.use_cases.create_schedule import (
    CreateScheduleUseCase,
)
from restaurant_hub.features.scheduling.application.use_cases.evaluate_schedule import (
    EvaluateScheduleUseCase,
)
from restaurant_hub.features.scheduling.application.use_cases.get_calendar import GetCalendarUseCase
from restaurant_hub.features.scheduling.application.use_cases.get_my_schedule import (
    GetMyScheduleUseCase,
)
from restaurant_hub.features.scheduling.application.use_cases.get_schedule import GetScheduleUseCase
from restaurant_hub.features.scheduling.application.use_cases.get_scheduling_settings import (
    GetSchedulingSettingsUseCase,
)
from restaurant_hub.features.scheduling.application.use_cases.list_past_schedules import (
    ListPastSchedulesUseCase,
)
from restaurant_hub.features.scheduling.application.use_cases.preview_autofill import (
    PreviewAutofillUseCase,
)
from restaurant_hub.features.scheduling.application.use_cases.publish_schedule import (
    PublishScheduleUseCase,
)
from restaurant_hub.features.scheduling.application.use_cases.update_scheduling_settings import (
    UpdateSchedulingSettingsUseCase,
)
from restaurant_hub.features.scheduling.domain.services.autofill.greedy_fairness_strategy import (
    GreedyFairnessStrategy,
)
from restaurant_hub.features.staff.application.facade import StaffReadFacade


@dataclass
class SchedulingDependencies:
    """Os use cases de scheduling e o guard das rotas. Nenhum port de dados entra aqui."""

    create_schedule: CreateScheduleUseCase
    get_schedule: GetScheduleUseCase
    evaluate_schedule: EvaluateScheduleUseCase
    publish_schedule: PublishScheduleUseCase
    get_calendar: GetCalendarUseCase
    list_past_schedules: ListPastSchedulesUseCase
    get_my_schedule: GetMyScheduleUseCase
    # Stage 4.8: a configuração de escala do restaurante (ADR 4.8.0001).
    get_scheduling_settings: GetSchedulingSettingsUseCase
    update_scheduling_settings: UpdateSchedulingSettingsUseCase
    # Stage 5.2: a prévia do auto-preenchimento.
    preview_autofill: PreviewAutofillUseCase
    # Anotado com o **port**, como o de staff: é o consumido pela borda.
    access_guard: AccessGuard


@dataclass(frozen=True)
class SchedulingModule:
    """O contêiner das rotas e o que os outros módulos leem."""

    container: SchedulingDependencies
    read: ScheduleReadFacade


def wire_scheduling(
    common: Common, identity: IdentityFacades, *, staff: StaffReadFacade
) -> SchedulingModule:
    """Monta scheduling, que lê os funcionários pela fachada de staff."""
    schedules = PostgresScheduleRepository(common.engine)
    settings = PostgresScheduleConfigRepository(common.engine)
    staff_read = LocalStaffReadAdapter(staff)
    access_guard = LocalAccessGuard(
        access=identity.access, authenticate_request=identity.authenticate_request
    )
    container = SchedulingDependencies(
        create_schedule=CreateScheduleUseCase(
            schedules=schedules,
            config=settings,
            ids=common.id_generator,
            clock=common.clock,
            guard=access_guard,
        ),
        get_schedule=GetScheduleUseCase(
            schedules=schedules,
            config=settings,
            staff=staff_read,
            guard=access_guard,
        ),
        evaluate_schedule=EvaluateScheduleUseCase(
            schedules=schedules,
            config=settings,
            staff=staff_read,
            guard=access_guard,
        ),
        publish_schedule=PublishScheduleUseCase(
            schedules=schedules,
            config=settings,
            staff=staff_read,
            clock=common.clock,
            guard=access_guard,
            # O aviso da publicação sai pelo mesmo sender dos convites, aos e-mails de login
            # (ADR 4.6.0001), com o link na mesma base (ADR 4.7.0001).
            login_emails=LocalLoginEmailDirectory(identity.accounts),
            email_sender=common.email_sender,
            base_url=common.settings.app_base_url,
        ),
        get_calendar=GetCalendarUseCase(
            schedules=schedules,
            staff=staff_read,
            guard=access_guard,
        ),
        list_past_schedules=ListPastSchedulesUseCase(schedules=schedules, guard=access_guard),
        get_my_schedule=GetMyScheduleUseCase(
            schedules=schedules,
            staff=staff_read,
            guard=access_guard,
        ),
        get_scheduling_settings=GetSchedulingSettingsUseCase(config=settings, guard=access_guard),
        update_scheduling_settings=UpdateSchedulingSettingsUseCase(
            config=settings, guard=access_guard
        ),
        preview_autofill=PreviewAutofillUseCase(
            schedules=schedules,
            config=settings,
            staff=staff_read,
            ids=common.id_generator,
            # A heurística da v1 (ADR 5.1.0001); um solver entraria aqui.
            strategy=GreedyFairnessStrategy(),
            guard=access_guard,
        ),
        access_guard=access_guard,
    )
    return SchedulingModule(
        container=container, read=ScheduleReadFacade(schedules=schedules, config=settings)
    )


def wire_scheduling_usage(common: Common) -> ScheduleUsageFacade:
    """O que staff pergunta antes de apagar. Montada à parte e antes: scheduling já lê staff."""
    return ScheduleUsageFacade(PostgresScheduleRepository(common.engine))


def wire_scheduling_http(deps: SchedulingDependencies) -> ModuleHttp:
    """As rotas de scheduling."""
    return ModuleHttp(
        routers=(router.router,),
        dependency_overrides={
            dependencies.get_access_guard: lambda: deps.access_guard,
            router._get_create_schedule: lambda: deps.create_schedule,
            router._get_get_schedule: lambda: deps.get_schedule,
            router._get_evaluate_schedule: lambda: deps.evaluate_schedule,
            router._get_publish_schedule: lambda: deps.publish_schedule,
            router._get_calendar: lambda: deps.get_calendar,
            router._get_list_past_schedules: lambda: deps.list_past_schedules,
            router._get_my_schedule: lambda: deps.get_my_schedule,
            router._get_get_scheduling_settings: lambda: deps.get_scheduling_settings,
            router._get_update_scheduling_settings: lambda: deps.update_scheduling_settings,
            router._get_preview_autofill: lambda: deps.preview_autofill,
        },
        register_error_handlers=(error_handlers.register_scheduling_error_handlers,),
    )
