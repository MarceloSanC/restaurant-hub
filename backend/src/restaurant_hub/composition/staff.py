"""A montagem de staff: o cadastro de funcionários e funções."""

from dataclasses import dataclass

from restaurant_hub.composition.common import Common, IdentityFacades, ModuleHttp
from restaurant_hub.features.scheduling.application.facade import ScheduleUsageFacade
from restaurant_hub.features.staff.adapters.inbound.http import dependencies, error_handlers, router
from restaurant_hub.features.staff.adapters.out.identity.local_access_guard import LocalAccessGuard
from restaurant_hub.features.staff.adapters.out.identity.local_identity_gateway import (
    LocalIdentityGateway,
)
from restaurant_hub.features.staff.adapters.out.postgres.employee_repository import (
    PostgresEmployeeRepository,
)
from restaurant_hub.features.staff.adapters.out.postgres.job_function_repository import (
    PostgresJobFunctionRepository,
)
from restaurant_hub.features.staff.adapters.out.scheduling.local_schedule_references import (
    LocalScheduleReferences,
)
from restaurant_hub.features.staff.adapters.out.timeclock.local_clock_link_references import (
    LocalClockLinkReferences,
)
from restaurant_hub.features.staff.application.facade import StaffReadFacade
from restaurant_hub.features.staff.application.ports.out.access_guard import AccessGuard
from restaurant_hub.features.staff.application.ports.out.identity_gateway import IdentityGateway
from restaurant_hub.features.staff.application.use_cases.assign_job_functions import (
    AssignJobFunctionsUseCase,
)
from restaurant_hub.features.staff.application.use_cases.change_workload_profile import (
    ChangeWorkloadProfileUseCase,
)
from restaurant_hub.features.staff.application.use_cases.copy_employee_to_unit import (
    CopyEmployeeToUnitUseCase,
)
from restaurant_hub.features.staff.application.use_cases.create_employee import (
    CreateEmployeeUseCase,
)
from restaurant_hub.features.staff.application.use_cases.create_job_function import (
    CreateJobFunctionUseCase,
)
from restaurant_hub.features.staff.application.use_cases.create_login_for_employee import (
    CreateLoginForEmployeeUseCase,
)
from restaurant_hub.features.staff.application.use_cases.deactivate_employee import (
    DeactivateEmployeeUseCase,
)
from restaurant_hub.features.staff.application.use_cases.declare_shift_preference import (
    DeclareShiftPreferenceUseCase,
)
from restaurant_hub.features.staff.application.use_cases.delete_employee import (
    DeleteEmployeeUseCase,
)
from restaurant_hub.features.staff.application.use_cases.delete_job_function import (
    DeleteJobFunctionUseCase,
)
from restaurant_hub.features.staff.application.use_cases.link_existing_login import (
    LinkExistingLoginUseCase,
)
from restaurant_hub.features.staff.application.use_cases.list_employees import ListEmployeesUseCase
from restaurant_hub.features.staff.application.use_cases.list_job_functions import (
    ListJobFunctionsUseCase,
)
from restaurant_hub.features.staff.application.use_cases.reactivate_employee import (
    ReactivateEmployeeUseCase,
)
from restaurant_hub.features.staff.application.use_cases.register_unavailability import (
    RegisterUnavailabilityUseCase,
)
from restaurant_hub.features.staff.application.use_cases.relink_login import RelinkLoginUseCase
from restaurant_hub.features.staff.application.use_cases.remove_unavailability import (
    RemoveUnavailabilityUseCase,
)
from restaurant_hub.features.staff.application.use_cases.rename_employee import (
    RenameEmployeeUseCase,
)
from restaurant_hub.features.staff.application.use_cases.rename_job_function import (
    RenameJobFunctionUseCase,
)
from restaurant_hub.features.staff.application.use_cases.set_job_function_units import (
    SetJobFunctionUnitsUseCase,
)
from restaurant_hub.features.staff.application.use_cases.unlink_login import UnlinkLoginUseCase
from restaurant_hub.features.timeclock.application.facade import ClockLinkUsageFacade


@dataclass
class StaffDependencies:
    """Os use cases de staff, o guard das rotas e o gateway para identity."""

    create_job_function: CreateJobFunctionUseCase
    rename_job_function: RenameJobFunctionUseCase
    delete_job_function: DeleteJobFunctionUseCase
    list_job_functions: ListJobFunctionsUseCase
    set_job_function_units: SetJobFunctionUnitsUseCase
    create_employee: CreateEmployeeUseCase
    rename_employee: RenameEmployeeUseCase
    list_employees: ListEmployeesUseCase
    delete_employee: DeleteEmployeeUseCase
    assign_job_functions: AssignJobFunctionsUseCase
    change_workload_profile: ChangeWorkloadProfileUseCase
    declare_shift_preference: DeclareShiftPreferenceUseCase
    register_unavailability: RegisterUnavailabilityUseCase
    remove_unavailability: RemoveUnavailabilityUseCase
    deactivate_employee: DeactivateEmployeeUseCase
    reactivate_employee: ReactivateEmployeeUseCase
    copy_employee_to_unit: CopyEmployeeToUnitUseCase
    create_login_for_employee: CreateLoginForEmployeeUseCase
    relink_login: RelinkLoginUseCase
    unlink_login: UnlinkLoginUseCase
    link_existing_login: LinkExistingLoginUseCase
    # Os dois anotados com o **port**: são o consumido, e não um use case.
    access_guard: AccessGuard
    identity_gateway: IdentityGateway


@dataclass(frozen=True)
class StaffModule:
    """O contêiner das rotas e o que os outros módulos leem."""

    container: StaffDependencies
    read: StaffReadFacade


def wire_staff(
    common: Common,
    identity: IdentityFacades,
    *,
    schedule_usage: ScheduleUsageFacade,
    clock_usage: ClockLinkUsageFacade,
) -> StaffModule:
    """Monta staff sobre a fachada de identity e as duas que dizem o que está em uso."""
    job_functions = PostgresJobFunctionRepository(common.engine)
    employees = PostgresEmployeeRepository(common.engine)
    access_guard = LocalAccessGuard(
        access=identity.access, authenticate_request=identity.authenticate_request
    )
    # A mesma instância nos que criam, ligam e revogam o login (ADR 3.5.0001).
    identity_gateway = LocalIdentityGateway(identity.accounts)
    # Módulo novo que guarde o id de um funcionário entra na tupla do `delete_employee`.
    schedule_references = LocalScheduleReferences(schedule_usage)
    container = StaffDependencies(
        create_job_function=CreateJobFunctionUseCase(
            job_functions=job_functions, id_generator=common.id_generator, guard=access_guard
        ),
        rename_job_function=RenameJobFunctionUseCase(
            job_functions=job_functions, guard=access_guard
        ),
        delete_job_function=DeleteJobFunctionUseCase(
            job_functions=job_functions,
            employees=employees,
            schedule_references=schedule_references,
            guard=access_guard,
        ),
        list_job_functions=ListJobFunctionsUseCase(job_functions=job_functions, guard=access_guard),
        set_job_function_units=SetJobFunctionUnitsUseCase(
            job_functions=job_functions, employees=employees, guard=access_guard
        ),
        create_employee=CreateEmployeeUseCase(
            employees=employees,
            job_functions=job_functions,
            id_generator=common.id_generator,
            guard=access_guard,
        ),
        rename_employee=RenameEmployeeUseCase(employees=employees, guard=access_guard),
        list_employees=ListEmployeesUseCase(employees=employees, guard=access_guard),
        delete_employee=DeleteEmployeeUseCase(
            employees=employees,
            references=(schedule_references, LocalClockLinkReferences(clock_usage)),
            guard=access_guard,
        ),
        assign_job_functions=AssignJobFunctionsUseCase(
            employees=employees, job_functions=job_functions, guard=access_guard
        ),
        change_workload_profile=ChangeWorkloadProfileUseCase(
            employees=employees, guard=access_guard
        ),
        declare_shift_preference=DeclareShiftPreferenceUseCase(
            employees=employees, guard=access_guard
        ),
        register_unavailability=RegisterUnavailabilityUseCase(
            employees=employees, guard=access_guard
        ),
        remove_unavailability=RemoveUnavailabilityUseCase(employees=employees, guard=access_guard),
        deactivate_employee=DeactivateEmployeeUseCase(
            employees=employees, gateway=identity_gateway, guard=access_guard
        ),
        reactivate_employee=ReactivateEmployeeUseCase(employees=employees, guard=access_guard),
        copy_employee_to_unit=CopyEmployeeToUnitUseCase(
            employees=employees,
            job_functions=job_functions,
            id_generator=common.id_generator,
            guard=access_guard,
        ),
        create_login_for_employee=CreateLoginForEmployeeUseCase(
            employees=employees, gateway=identity_gateway, guard=access_guard
        ),
        relink_login=RelinkLoginUseCase(
            employees=employees, gateway=identity_gateway, guard=access_guard
        ),
        unlink_login=UnlinkLoginUseCase(
            employees=employees, gateway=identity_gateway, guard=access_guard
        ),
        link_existing_login=LinkExistingLoginUseCase(
            employees=employees, gateway=identity_gateway, guard=access_guard
        ),
        access_guard=access_guard,
        identity_gateway=identity_gateway,
    )
    return StaffModule(
        container=container,
        read=StaffReadFacade(employees=employees, job_functions=job_functions),
    )


def wire_staff_http(deps: StaffDependencies) -> ModuleHttp:
    """As rotas de staff."""
    return ModuleHttp(
        routers=(router.router,),
        dependency_overrides={
            dependencies.get_access_guard: lambda: deps.access_guard,
            router._get_create_job_function: lambda: deps.create_job_function,
            router._get_link_existing_login: lambda: deps.link_existing_login,
            router._get_relink_login: lambda: deps.relink_login,
            router._get_unlink_login: lambda: deps.unlink_login,
            router._get_list_job_functions: lambda: deps.list_job_functions,
            router._get_set_job_function_units: lambda: deps.set_job_function_units,
            router._get_rename_job_function: lambda: deps.rename_job_function,
            router._get_delete_job_function: lambda: deps.delete_job_function,
            router._get_create_employee: lambda: deps.create_employee,
            router._get_list_employees: lambda: deps.list_employees,
            router._get_rename_employee: lambda: deps.rename_employee,
            router._get_delete_employee: lambda: deps.delete_employee,
            router._get_assign_job_functions: lambda: deps.assign_job_functions,
            router._get_change_workload_profile: lambda: deps.change_workload_profile,
            router._get_declare_shift_preference: lambda: deps.declare_shift_preference,
            router._get_register_unavailability: lambda: deps.register_unavailability,
            router._get_remove_unavailability: lambda: deps.remove_unavailability,
            router._get_deactivate_employee: lambda: deps.deactivate_employee,
            router._get_reactivate_employee: lambda: deps.reactivate_employee,
            router._get_create_login_for_employee: lambda: deps.create_login_for_employee,
            router._get_copy_employee_to_unit: lambda: deps.copy_employee_to_unit,
        },
        register_error_handlers=(error_handlers.register_staff_error_handlers,),
    )
