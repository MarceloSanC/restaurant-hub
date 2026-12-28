"""Fixtures das suítes de lei dos ports de scheduling, por implementação.

A ramificação por implementação mora **aqui**, não nos módulos de teste (precedente de
staff, `tests/contract/features/staff/conftest.py`): a 4.4 acrescenta o adapter real ao
`params` e a sua semeadura, e as leis não mudam.

**Uma tupla de implementações por fixture** (Stage 4.4). Constantes nomeadas, e não
literais em `params`, porque é sobre elas que `test_no_implementation_branching.py` assere:
retirar `"postgres"` de uma delas faria a suíte voltar a exercitar uma implementação só,
com tudo verde. Cada fixture é promovida pela Task que entrega o seu adapter.

O ramo `postgres` trunca **no setup** (convenção do projeto, conftest de staff) e falha
alto sem banco: a fixture `engine` não tem caminho de skip (ADR 2.3.0001).
"""

from collections.abc import Callable, Iterator
from datetime import UTC, datetime, time, timedelta
from decimal import Decimal

import pytest
from sqlalchemy import Engine

from restaurant_hub.features.identity.application.facade import IdentityFacade
from restaurant_hub.features.identity.application.use_cases.find_account_by_email import (
    FindAccountByEmailUseCase,
)
from restaurant_hub.features.identity.application.use_cases.get_account_role import (
    GetAccountRoleUseCase,
)
from restaurant_hub.features.identity.application.use_cases.get_login_emails import (
    GetLoginEmailsUseCase,
)
from restaurant_hub.features.identity.application.use_cases.provision_account import (
    ProvisionAccountUseCase,
)
from restaurant_hub.features.identity.application.use_cases.revoke_all_sessions import (
    RevokeAllSessionsUseCase,
)
from restaurant_hub.features.identity.application.use_cases.send_invitation import (
    SendInvitationUseCase,
)
from restaurant_hub.features.identity.domain.entities.user import User
from restaurant_hub.features.identity.domain.value_objects.email import Email
from restaurant_hub.features.identity.domain.value_objects.identifiers import (
    RestaurantId,
    UserId,
)
from restaurant_hub.features.identity.domain.value_objects.role import Role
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
from restaurant_hub.features.scheduling.application.ports.out.login_email_directory import (
    LoginEmailDirectory,
)
from restaurant_hub.features.scheduling.application.ports.out.schedule_config_repository import (
    ScheduleConfigRepository,
    SchedulingSettings,
)
from restaurant_hub.features.scheduling.application.ports.out.schedule_repository import (
    ScheduleChange,
    ScheduleRepository,
)
from restaurant_hub.features.scheduling.application.ports.out.staff_read_port import (
    JobFunctionEntry,
    StaffMember,
    StaffReadPort,
)
from restaurant_hub.features.scheduling.domain.value_objects.day_part import DayPart
from restaurant_hub.features.scheduling.domain.value_objects.identifiers import (
    EmployeeId,
    JobFunctionId,
    TenantId,
    UnitId,
)
from restaurant_hub.features.scheduling.domain.value_objects.operational_calendar import (
    DayCutoff,
    OperationalCalendar,
    Weekday,
)
from restaurant_hub.features.scheduling.domain.value_objects.validation_config import (
    ValidationConfig,
)
from restaurant_hub.features.staff.adapters.out.postgres.employee_repository import (
    PostgresEmployeeRepository,
)
from restaurant_hub.features.staff.adapters.out.postgres.job_function_repository import (
    PostgresJobFunctionRepository,
)
from restaurant_hub.features.staff.application.facade import StaffReadFacade
from restaurant_hub.features.staff.domain.entities.employee import Employee
from restaurant_hub.features.staff.domain.entities.job_function import JobFunction
from restaurant_hub.features.staff.domain.value_objects.identifiers import (
    EmployeeId as StaffEmployeeId,
)
from restaurant_hub.features.staff.domain.value_objects.identifiers import (
    JobFunctionId as StaffJobFunctionId,
)
from restaurant_hub.features.staff.domain.value_objects.identifiers import (
    TenantId as StaffTenantId,
)
from restaurant_hub.features.staff.domain.value_objects.identifiers import (
    UnitId as StaffUnitId,
)
from restaurant_hub.features.staff.domain.value_objects.identifiers import (
    UserId as StaffUserId,
)
from restaurant_hub.features.staff.domain.value_objects.shift_preference import (
    DayPeriod,
    ShiftPreference,
)
from restaurant_hub.features.staff.domain.value_objects.unit_enablement import UnitEnablement
from restaurant_hub.features.staff.domain.value_objects.workload_profile import FixedSchedule
from tests.conftest import truncar_tudo
from tests.contract.features.scheduling.support import read_trail, seed_settings
from tests.fakes.features.identity.fake_password_hasher import FakePasswordHasher
from tests.fakes.features.identity.fake_setup_token_issuer import FakeSetupTokenIssuer
from tests.fakes.features.identity.in_memory_password_setup_token_repository import (
    InMemoryPasswordSetupTokenRepository,
)
from tests.fakes.features.identity.in_memory_restaurant_repository import (
    InMemoryRestaurantRepository,
)
from tests.fakes.features.identity.in_memory_session_repository import (
    InMemorySessionRepository,
)
from tests.fakes.features.identity.in_memory_unit_of_work import InMemoryUnitOfWork
from tests.fakes.features.identity.in_memory_unit_repository import InMemoryUnitRepository
from tests.fakes.features.identity.in_memory_user_repository import InMemoryUserRepository
from tests.fakes.features.scheduling.in_memory_login_email_directory import (
    InMemoryLoginEmailDirectory,
)
from tests.fakes.features.scheduling.in_memory_schedule_config_repository import (
    InMemoryScheduleConfigRepository,
)
from tests.fakes.features.scheduling.in_memory_schedule_repository import (
    InMemoryScheduleRepository,
)
from tests.fakes.features.scheduling.in_memory_staff_read import InMemoryStaffRead
from tests.fakes.shared.fake_clock import FakeClock
from tests.fakes.shared.fake_id_generator import FakeIdGenerator
from tests.fakes.shared.recording_email_sender import RecordingEmailSender

T1, T2 = TenantId("t1"), TenantId("t2")

CONFIG_IMPLEMENTATIONS = ("fake", "postgres")
SCHEDULE_IMPLEMENTATIONS = ("fake", "postgres")
STAFF_READ_IMPLEMENTATIONS = ("fake", "postgres")
U1, U2 = UnitId("u1"), UnitId("u2")


def staff_member(
    eid: str,
    unidade: UnitId,
    *,
    ativo: bool = True,
    funcao: str = "cozinheiro",
    preferencia: frozenset[DayPart] | None = None,
) -> StaffMember:
    return StaffMember(
        employee_id=EmployeeId(eid),
        unit_id=unidade,
        display_name=f"Nome {eid}",
        active=ativo,
        job_function_ids=frozenset({JobFunctionId(funcao)}),
        contracted_weekly_hours=Decimal("40"),
        unavailabilities=(),
        shift_preference=preferencia,
    )


# As preferências de turno do mundo (L-ST8, Stage 5.2).
_NOITE_E_MADRUGADA = frozenset({DayPart.NIGHT, DayPart.OVERNIGHT})
_MANHA = frozenset({DayPart.MORNING})


# O mundo semeado, como dados: o MESMO para as duas implementações. Registro com login
# vinculado leva o `user_id`.
#
# Um login por unidade (issue #241, ADR 0.0.0025): o desligado `caio` tem login próprio —
# o mesmo de `ana` na unidade dela é estado que staff recusa (índice da unidade).
#
# `dani` detém uma função do catálogo do PRÓPRIO tenant: registro de `t2` com função de `t1`
# é estado que staff não representa (lei L-E4 de staff; id de função global), e o mundo tem
# de ser semeável nas duas implementações (Stage 4.4).
_REGISTROS: tuple[tuple[TenantId, StaffMember, str | None], ...] = (
    (T1, staff_member("ana", U1), "user-ana"),
    (T1, staff_member("bia", U1, preferencia=_NOITE_E_MADRUGADA), None),
    (T1, staff_member("caio", U1, ativo=False, preferencia=_MANHA), "user-caio"),
    (T1, staff_member("ana-u2", U2), "user-ana"),
    (T2, staff_member("dani", U1, funcao="garcom"), "user-ana"),
)
# Habilitação por unidade (Stage 3.11; L-ST6, issue #209): `None` = todas as unidades.
# `atendente` vale só em u2 — nenhum registro a detém, como staff exige (ADR 3.11.0002);
# `barman`, de t2, nomeia o mesmo id `u2` e não pode vazar para t1.
_CATALOGO: tuple[tuple[TenantId, JobFunctionEntry, frozenset[UnitId] | None], ...] = (
    (T1, JobFunctionEntry(JobFunctionId("cozinheiro"), "Cozinheiro"), None),
    (T1, JobFunctionEntry(JobFunctionId("atendente"), "Atendente"), frozenset({U2})),
    (T2, JobFunctionEntry(JobFunctionId("garcom"), "Garçom"), None),
    (T2, JobFunctionEntry(JobFunctionId("barman"), "Barman"), frozenset({U2})),
)


def _semear(fake: InMemoryStaffRead) -> None:
    for tenant, membro, user_id in _REGISTROS:
        fake.add_member(tenant, membro, user_id=user_id)
    for tenant, entrada, unidades in _CATALOGO:
        fake.add_job_function(
            tenant, entrada, units=None if unidades is None else frozenset(unidades)
        )


def _semear_staff_real(engine: Engine) -> StaffReadFacade:
    """O mesmo mundo, gravado pelos ports de staff sobre o Postgres; devolve a fachada.

    Ordem que staff exige: função → registro → vínculo de login → desligamento (staff recusa
    vincular registro desligado, e o registro exige função do próprio tenant).
    """
    funcoes = PostgresJobFunctionRepository(engine)
    registros = PostgresEmployeeRepository(engine)
    for tenant, entrada, unidades in _CATALOGO:
        funcoes.add(
            JobFunction(
                id=StaffJobFunctionId(entrada.job_function_id),
                tenant_id=StaffTenantId(tenant),
                name=entrada.name,
                unit_enablement=(
                    UnitEnablement.everywhere()
                    if unidades is None
                    else UnitEnablement.only(frozenset(StaffUnitId(u) for u in unidades))
                ),
            )
        )
    for tenant, membro, user_id in _REGISTROS:
        assert membro.contracted_weekly_hours is not None
        registro = Employee(
            id=StaffEmployeeId(membro.employee_id),
            tenant_id=StaffTenantId(tenant),
            unit_id=StaffUnitId(membro.unit_id),
            name=membro.display_name,
            workload_profile=FixedSchedule(membro.contracted_weekly_hours),
            shift_preference=(
                None
                if membro.shift_preference is None
                else ShiftPreference(frozenset(DayPeriod(p) for p in membro.shift_preference))
            ),
            job_function_ids=frozenset(StaffJobFunctionId(f) for f in membro.job_function_ids),
        )
        registros.add(registro)
        if user_id is not None:
            registros.link_login(
                registro.tenant_id, registro.unit_id, registro.id, StaffUserId(user_id)
            )
        if not membro.active:
            registros.deactivate(
                registro.tenant_id,
                registro.unit_id,
                registro.id,
                expected_user_id=None if user_id is None else StaffUserId(user_id),
                expected_active=True,
            )
    return StaffReadFacade(registros, funcoes)


@pytest.fixture(params=STAFF_READ_IMPLEMENTATIONS)
def mundo(request: pytest.FixtureRequest) -> Iterator[StaffReadPort]:
    if request.param == "fake":
        fake = InMemoryStaffRead()
        _semear(fake)
        yield fake
        return
    if request.param == "postgres":
        engine: Engine = request.getfixturevalue("engine")
        truncar_tudo(engine)
        yield LocalStaffReadAdapter(_semear_staff_real(engine))
        return
    raise AssertionError(f"implementação desconhecida: {request.param!r}")


@pytest.fixture(params=SCHEDULE_IMPLEMENTATIONS)
def schedule_repo(request: pytest.FixtureRequest) -> Iterator[ScheduleRepository]:
    if request.param == "fake":
        yield InMemoryScheduleRepository()
        return
    if request.param == "postgres":
        engine: Engine = request.getfixturevalue("engine")
        truncar_tudo(engine)
        yield PostgresScheduleRepository(engine)
        return
    raise AssertionError(f"implementação desconhecida: {request.param!r}")


@pytest.fixture
def trail_of(
    request: pytest.FixtureRequest, schedule_repo: ScheduleRepository
) -> Callable[[str], tuple[ScheduleChange, ...]]:
    """Leitor da trilha gravada (L-SC3), por implementação.

    O do real lê `schedule_changes` pelo codec do adapter (`support.read_trail`): o port
    não tem leitura da trilha (concept 4.4 §7 D-TRAILREAD).
    """
    if isinstance(schedule_repo, InMemoryScheduleRepository):
        return schedule_repo.changes_of
    if isinstance(schedule_repo, PostgresScheduleRepository):
        engine: Engine = request.getfixturevalue("engine")
        return lambda schedule_id: read_trail(engine, schedule_id)
    raise AssertionError(f"implementação sem leitor de trilha: {type(schedule_repo)!r}")


@pytest.fixture(params=CONFIG_IMPLEMENTATIONS)
def config_world(
    request: pytest.FixtureRequest,
) -> Iterator[tuple[ScheduleConfigRepository, SchedulingSettings]]:
    """O port e a configuração gravada para o tenant `t1` (o `t2` não tem nenhuma)."""
    gravada = SchedulingSettings(
        calendar=OperationalCalendar(week_start=Weekday.SUNDAY, day_cutoff=DayCutoff(at=time(4))),
        validation=ValidationConfig.default(),
    )
    if request.param == "fake":
        fake = InMemoryScheduleConfigRepository()
        fake.set_settings(T1, gravada)
        yield fake, gravada
        return
    if request.param == "postgres":
        engine: Engine = request.getfixturevalue("engine")
        truncar_tudo(engine)
        seed_settings(engine, T1, gravada)
        yield PostgresScheduleConfigRepository(engine), gravada
        return
    raise AssertionError(f"implementação desconhecida: {request.param!r}")


# --- LoginEmailDirectory (Stage 4.6, ADR 4.6.0001) -------------------------------------------

LOGIN_EMAIL_IMPLEMENTATIONS = ("fake", "real")
# (user_id, e-mail, tenant, papel): duas contas de t1, uma de t2 e um admin sem tenant.
_CONTAS: tuple[tuple[str, str, str | None, Role], ...] = (
    ("user-ana", "ana@example.com", "t1", Role.EMPLOYEE),
    ("user-ger", "gerente@example.com", "t1", Role.MANAGER),
    ("user-dani", "dani@example.com", "t2", Role.EMPLOYEE),
    ("user-adm", "adm@example.com", None, Role.PLATFORM_ADMIN),
)


def _diretorio_fake() -> LoginEmailDirectory:
    fake = InMemoryLoginEmailDirectory()
    for user_id, email, tenant, _ in _CONTAS:
        fake.add_account(user_id, email, tenant_id=tenant)
    return fake


def _fachada_de_identity(users: InMemoryUserRepository) -> IdentityFacade:
    """A `IdentityFacade` com os use cases reais, sobre fakes de identity (issue #322).

    Só `login_emails` é exercitada aqui; os outros use cases entram porque a fachada é
    uma só, montada como no `composition_root`.
    """
    tokens = InMemoryPasswordSetupTokenRepository()
    clock = FakeClock(datetime(2026, 12, 27, 12, 0, tzinfo=UTC))
    return IdentityFacade(
        provision_account=ProvisionAccountUseCase(
            users=users,
            restaurants=InMemoryRestaurantRepository(),
            units=InMemoryUnitRepository(),
            hasher=FakePasswordHasher(),
            tokens=tokens,
            token_issuer=FakeSetupTokenIssuer(),
            id_generator=FakeIdGenerator(),
            clock=clock,
            invitation_ttl=timedelta(hours=72),
            handover_ttl=timedelta(hours=168),
            base_url="https://contrato.exemplo",
            unit_of_work=InMemoryUnitOfWork(users, tokens),
        ),
        send_invitation=SendInvitationUseCase(RecordingEmailSender()),
        revoke_all_sessions=RevokeAllSessionsUseCase(InMemorySessionRepository(), clock),
        get_account_role=GetAccountRoleUseCase(users),
        find_account_by_email=FindAccountByEmailUseCase(users),
        get_login_emails=GetLoginEmailsUseCase(users),
    )


def _diretorio_real() -> LoginEmailDirectory:
    """O adapter ligado como no `composition_root`: sobre a fachada de identity real."""
    users = InMemoryUserRepository()
    for user_id, email, tenant, papel in _CONTAS:
        users.users[UserId(user_id)] = User(
            id=UserId(user_id),
            email=Email(email),
            role=papel,
            tenant_id=None if tenant is None else RestaurantId(tenant),
        )
    return LocalLoginEmailDirectory(_fachada_de_identity(users))


@pytest.fixture(params=LOGIN_EMAIL_IMPLEMENTATIONS)
def diretorio(request: pytest.FixtureRequest) -> LoginEmailDirectory:
    if request.param == "fake":
        return _diretorio_fake()
    if request.param == "real":
        return _diretorio_real()
    raise AssertionError(f"implementação desconhecida: {request.param!r}")
