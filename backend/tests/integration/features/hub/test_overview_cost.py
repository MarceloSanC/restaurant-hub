"""O custo do painel do hub no banco não cresce com a equipe (issue #453, ADR 8.1.0001).

Sem relógio: conta os comandos e os parâmetros que o pedido manda ao Postgres, com o wiring de
produção. O que é calculado em memória é travado nos testes de `Schedule` e de `get_attendance`.
"""

import json
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal

import pytest
from sqlalchemy import Engine, event

from restaurant_hub.composition_root import ApplicationDependencies, wire_dependencies
from restaurant_hub.features.hub.application.dtos.queries import GetHubOverviewQuery
from restaurant_hub.features.hub.application.dtos.results import HubOverviewResult
from restaurant_hub.features.identity.adapters.out.postgres.restaurant_repository import (
    PostgresRestaurantRepository,
)
from restaurant_hub.features.identity.adapters.out.postgres.unit_repository import (
    PostgresUnitRepository,
)
from restaurant_hub.features.identity.adapters.out.postgres.user_repository import (
    PostgresUserRepository,
)
from restaurant_hub.features.identity.application.dtos.identifiers import PasswordHash
from restaurant_hub.features.identity.domain.entities.restaurant import Restaurant
from restaurant_hub.features.identity.domain.entities.unit import Unit
from restaurant_hub.features.identity.domain.entities.user import User
from restaurant_hub.features.identity.domain.value_objects.email import Email
from restaurant_hub.features.identity.domain.value_objects.identifiers import (
    RestaurantId,
    UserId,
)
from restaurant_hub.features.identity.domain.value_objects.identifiers import (
    UnitId as IdentityUnitId,
)
from restaurant_hub.features.identity.domain.value_objects.role import Role
from restaurant_hub.features.scheduling.adapters.out.postgres.schedule_repository import (
    PostgresScheduleRepository,
)
from restaurant_hub.features.scheduling.domain.entities.schedule import Schedule
from restaurant_hub.features.scheduling.domain.value_objects.demand_quantity import (
    DemandQuantity,
)
from restaurant_hub.features.scheduling.domain.value_objects.identifiers import (
    AssignmentId,
    ShiftBandId,
    ShiftDemandId,
)
from restaurant_hub.features.scheduling.domain.value_objects.identifiers import (
    EmployeeId as ScheduledEmployeeId,
)
from restaurant_hub.features.scheduling.domain.value_objects.identifiers import (
    JobFunctionId as ScheduledFunctionId,
)
from restaurant_hub.features.scheduling.domain.value_objects.time_range import TimeRange
from restaurant_hub.features.staff.adapters.out.postgres.employee_repository import (
    PostgresEmployeeRepository,
)
from restaurant_hub.features.staff.adapters.out.postgres.job_function_repository import (
    PostgresJobFunctionRepository,
)
from restaurant_hub.features.staff.domain.entities.employee import Employee
from restaurant_hub.features.staff.domain.entities.job_function import JobFunction
from restaurant_hub.features.staff.domain.value_objects import identifiers as staff_ids
from restaurant_hub.features.staff.domain.value_objects.workload_profile import FixedSchedule
from restaurant_hub.features.timeclock.adapters.out.postgres.clock_person_link_repository import (
    PostgresClockPersonLinkRepository,
)
from restaurant_hub.features.timeclock.adapters.out.postgres.time_record_repository import (
    PostgresTimeRecordRepository,
)
from restaurant_hub.features.timeclock.application.ports.out.time_record_repository import (
    StoredClockSource,
    TimeRecordImport,
)
from restaurant_hub.features.timeclock.domain.entities.clock_person_link import ClockPersonLink
from restaurant_hub.features.timeclock.domain.entities.time_record import TimeRecord
from restaurant_hub.features.timeclock.domain.value_objects.identifiers import (
    ClockSourceId,
    EmployeeId,
    PersonRef,
    TenantId,
    UnitId,
)
from restaurant_hub.shared.infrastructure.config.settings import Settings
from tests.contract.features.scheduling.support import save_as_read
from tests.fakes.features.identity.access_principals import user_principal
from tests.unit.features.scheduling.application.conftest import blank_change, schedule

pytestmark = pytest.mark.integration

T1, U1, CLOCK = TenantId("t1"), UnitId("u1"), ClockSourceId("clock-1")
MONDAY = date(2026, 11, 2)
OWNER = user_principal("dono", "t1")
COOK = staff_ids.JobFunctionId("cook")
BAND, DEMAND = ShiftBandId("b1"), ShiftDemandId("d1")
ADDRESS = (schedule().tenant_id, schedule().unit_id)
FEW, MANY = 2, 12


@pytest.fixture
def deps(
    banco_limpo: Engine, database_url: str, monkeypatch: pytest.MonkeyPatch
) -> ApplicationDependencies:
    source = {
        "tenant_id": T1,
        "unit_id": U1,
        "source_id": CLOCK,
        "name": "Entrada",
        "email": "relogio@x.com",
        "password": "x",
        "equipment_id": 1,
    }
    monkeypatch.setenv("DATABASE_URL", database_url)
    monkeypatch.setenv("TIMECLOCK_SOURCES", json.dumps([source]))
    monkeypatch.setenv("TIMECLOCK_PERSON_KEY", "k" * 32)
    tenant = RestaurantId("t1")
    PostgresRestaurantRepository(banco_limpo).add(Restaurant(id=tenant, name="Casa"))
    PostgresUnitRepository(banco_limpo).add(
        Unit(id=IdentityUnitId("u1"), restaurant_id=tenant, name="Centro")
    )
    PostgresUserRepository(banco_limpo).add(
        User(id=UserId("dono"), email=Email("d@x.com"), role=Role.OWNER, tenant_id=tenant),
        PasswordHash("hashed::x"),
        [],
    )
    PostgresJobFunctionRepository(banco_limpo).add(
        JobFunction(COOK, staff_ids.TenantId("t1"), "Cozinheira")
    )
    PostgresScheduleRepository(banco_limpo).add(
        schedule()
        .enable_band(BAND, TimeRange(datetime(2026, 11, 2, 16), datetime(2026, 11, 2, 20)))
        .declare_demand(DEMAND, BAND, ScheduledFunctionId("cook"), DemandQuantity(MANY)),
        blank_change(),
    )
    return wire_dependencies(Settings(_env_file=None))  # type: ignore[call-arg]


def _hire(engine: Engine, numbers: Sequence[int]) -> None:
    """Cada pessoa com cadastro, vínculo com o relógio, turno na segunda e as duas batidas."""
    entrance = datetime(2026, 11, 2, 19, tzinfo=UTC)
    schedules = PostgresScheduleRepository(engine)
    (current,) = schedules.list_in_range(*ADDRESS, MONDAY, MONDAY)
    planned: Schedule = current
    records = []
    for number in numbers:
        employee, ref = f"e{number}", PersonRef(f"ref-{number}")
        PostgresEmployeeRepository(engine).add(
            Employee(
                id=staff_ids.EmployeeId(employee),
                tenant_id=staff_ids.TenantId("t1"),
                unit_id=staff_ids.UnitId("u1"),
                name=employee,
                workload_profile=FixedSchedule(Decimal(44)),
                shift_preference=None,
                job_function_ids=frozenset({COOK}),
            )
        )
        PostgresClockPersonLinkRepository(engine).add(
            ClockPersonLink(T1, U1, ref, EmployeeId(employee))
        )
        planned = planned.assign(AssignmentId(f"a{number}"), DEMAND, ScheduledEmployeeId(employee))
        records += [
            TimeRecord(T1, CLOCK, 2 * number + 1, entrance, ref),
            TimeRecord(T1, CLOCK, 2 * number + 2, entrance + timedelta(hours=4), ref),
        ]
    save_as_read(schedules, planned, current.version, blank_change(current.version))
    until = entrance + timedelta(days=2)
    PostgresTimeRecordRepository(engine).import_records(
        TimeRecordImport(
            StoredClockSource(T1, U1, CLOCK, records[-1].sequence, until, until), tuple(records)
        )
    )


@contextmanager
def _sent() -> Iterator[list[tuple[str, int]]]:
    """Cada comando mandado ao banco, com quantos parâmetros levou."""
    seen: list[tuple[str, int]] = []

    def record(*args: object) -> None:
        statement, parameters = args[2], args[3]
        assert isinstance(statement, str)
        assert isinstance(parameters, dict)
        seen.append((statement, len(parameters)))

    event.listen(Engine, "before_cursor_execute", record)
    try:
        yield seen
    finally:
        event.remove(Engine, "before_cursor_execute", record)


_TREE = ("schedules", "schedule_bands", "schedule_demands", "schedule_assignments")


def _reads(sent: Sequence[tuple[str, int]], table: str) -> int:
    """Quantos comandos trazem linhas da tabela; a que só recorta outra (subconsulta) não conta."""
    return sum(statement.startswith(f"SELECT {table}.") for statement, _ in sent)


def test_o_painel_manda_os_mesmos_comandos_com_poucas_ou_muitas_pessoas(
    deps: ApplicationDependencies, engine: Engine
) -> None:
    def overview() -> HubOverviewResult:
        return deps.hub.get_hub_overview.execute(
            GetHubOverviewQuery(
                actor=OWNER, unit_id=None, first_day=MONDAY, last_day=MONDAY + timedelta(days=6)
            )
        )

    _hire(engine, range(FEW))
    with _sent() as with_few:
        few = overview()
    _hire(engine, range(FEW, MANY))
    with _sent() as with_many:
        many = overview()

    # Todos entraram na conta, com as horas batidas: o custo comparado é o do painel cheio.
    for result, people in ((few, FEW), (many, MANY)):
        hours = result.units[0].panel.hours
        assert [row.worked_minutes for row in hours] == [240] * people
    assert with_few
    assert with_many == with_few
    # E a escala sai do banco uma vez, embora o hub e o ponto a peçam, cada um pela sua fachada.
    assert [table for table in _TREE if _reads(with_few, table) != 1] == []
