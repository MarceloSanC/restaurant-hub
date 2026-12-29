"""O caminho inteiro da Stage 7.4, com o wiring de produção e o servidor falso do RHiD.

Do arquivo do relógio ao relatório: configuração do servidor, HTTP, Postgres, a escala gravada
por scheduling e o cadastro gravado por staff. Só o endereço do RHiD é trocado.
"""

import json
import logging
from collections.abc import Iterator
from datetime import date, datetime

import pytest
from sqlalchemy import Engine, text

from restaurant_hub.composition_root import ApplicationDependencies, wire_dependencies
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
from restaurant_hub.features.identity.application.facade import AccessPrincipal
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
from restaurant_hub.features.identity.domain.value_objects.unit_membership import UnitMembership
from restaurant_hub.features.scheduling.adapters.out.postgres.schedule_repository import (
    PostgresScheduleRepository,
)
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
from restaurant_hub.features.staff.domain.value_objects.workload_profile import OnDemand
from restaurant_hub.features.timeclock.adapters.out.controlid.rhid_client import RhidClient
from restaurant_hub.features.timeclock.adapters.out.postgres.tables import timeclock_metadata
from restaurant_hub.features.timeclock.application.dtos.commands import (
    LinkClockPersonCommand,
    SyncTimeRecordsCommand,
)
from restaurant_hub.features.timeclock.application.dtos.queries import (
    GetAttendanceQuery,
    ListClockPeopleQuery,
)
from restaurant_hub.features.timeclock.application.dtos.results import (
    AttendanceResult,
    UnidentifiedResult,
)
from restaurant_hub.features.timeclock.domain.value_objects.identifiers import (
    ClockSourceId,
    EmployeeId,
    PersonRef,
    TenantId,
    UnitId,
)
from restaurant_hub.shared.infrastructure.config.settings import Settings
from tests.fakes.features.timeclock import afd_builder as afd
from tests.fakes.features.timeclock.rhid_server import (
    EMAIL,
    EQUIPMENT_ID,
    PASSWORD,
    TOKEN,
    RhidState,
    rhid_server,
)
from tests.unit.features.scheduling.application.conftest import blank_change, schedule

pytestmark = pytest.mark.integration

T1, U1 = TenantId("t1"), UnitId("u1")
CLOCK = ClockSourceId("clock-1")
MONDAY = date(2026, 11, 2)
MANAGER = AccessPrincipal(user_id="gerente", tenant_id="t1")


def _state() -> RhidState:
    """Ana trabalhou o turno todo; Bruno marcou fora da escala; a linha 3 veio estragada."""
    broken = afd.punch3(3, "2026-11-02T20:00", afd.CPF_ANA)
    return RhidState(
        lines=[
            afd.employee5(1),
            afd.punch3(2, "2026-11-02T15:58", afd.CPF_ANA),
            broken[:-1] + ("0" if broken[-1] != "0" else "1"),
            afd.punch3(4, "2026-11-03T00:02", afd.CPF_ANA),
            afd.punch3(5, "2026-11-02T10:00", afd.CPF_BRUNO),
        ],
        people=[
            {"id": 1, "cpf": int(afd.CPF_ANA), "name": "Ana no Relógio", "registration": "0001"},
            {"id": 2, "cpf": int(afd.CPF_BRUNO), "name": "Bruno", "registration": "0002"},
        ],
        devices=[{"id": EQUIPMENT_ID, "lastSyncDate": "2026-11-04T12:00:00-03:00"}],
    )


@pytest.fixture
def rhid() -> Iterator[RhidState]:
    with rhid_server(_state()) as state:
        yield state


@pytest.fixture
def deps(
    banco_limpo: Engine, database_url: str, rhid: RhidState, monkeypatch: pytest.MonkeyPatch
) -> ApplicationDependencies:
    source = {
        "tenant_id": T1,
        "unit_id": U1,
        "source_id": CLOCK,
        "name": "Entrada",
        "email": EMAIL,
        "password": PASSWORD,
        "equipment_id": EQUIPMENT_ID,
    }
    monkeypatch.setenv("DATABASE_URL", database_url)
    monkeypatch.setenv("TIMECLOCK_SOURCES", json.dumps([source]))
    monkeypatch.setenv("TIMECLOCK_PERSON_KEY", "k" * 32)
    wired = wire_dependencies(Settings(_env_file=None))  # type: ignore[call-arg]
    wired.timeclock_sync_time_records._source._client = RhidClient(  # type: ignore[attr-defined]
        base_url=rhid.base_url, sleep=lambda _: None
    )
    _seed(banco_limpo)
    return wired


def _seed(engine: Engine) -> None:
    """O restaurante, a gerente, a cozinheira e a escala, pelos repositórios de cada BC."""
    tenant, unit = RestaurantId("t1"), IdentityUnitId("u1")
    manager = UserId("gerente")
    PostgresRestaurantRepository(engine).add(Restaurant(id=tenant, name="Casa"))
    PostgresUnitRepository(engine).add(Unit(id=unit, restaurant_id=tenant, name="Centro"))
    PostgresUserRepository(engine).add(
        User(id=manager, email=Email("g@x.com"), role=Role.MANAGER, tenant_id=tenant),
        PasswordHash("hashed::x"),
        [UnitMembership(user_id=manager, unit_id=unit)],
    )
    cook = staff_ids.JobFunctionId("cook")
    PostgresJobFunctionRepository(engine).add(
        JobFunction(cook, staff_ids.TenantId("t1"), "Cozinheira")
    )
    PostgresEmployeeRepository(engine).add(
        Employee(
            id=staff_ids.EmployeeId("ana"),
            tenant_id=staff_ids.TenantId("t1"),
            unit_id=staff_ids.UnitId("u1"),
            name="Ana",
            workload_profile=OnDemand(),
            shift_preference=None,
            job_function_ids=frozenset({cook}),
        )
    )
    band, demand = ShiftBandId("b1"), ShiftDemandId("d1")
    PostgresScheduleRepository(engine).add(
        schedule()
        .enable_band(
            band,
            TimeRange(datetime(2026, 11, 2, 16), datetime(2026, 11, 3), break_minutes=60),
        )
        .declare_demand(demand, band, ScheduledFunctionId("cook"), DemandQuantity(1))
        .assign(AssignmentId("a1"), demand, ScheduledEmployeeId("ana")),
        blank_change(),
    )


def _report(deps: ApplicationDependencies) -> AttendanceResult:
    return deps.timeclock_get_attendance.execute(
        GetAttendanceQuery(MANAGER, T1, U1, MONDAY, MONDAY)
    )


def test_do_arquivo_do_relogio_ao_relatorio(
    deps: ApplicationDependencies, engine: Engine, caplog: pytest.LogCaptureFixture
) -> None:
    sync = SyncTimeRecordsCommand(MANAGER, T1, U1, CLOCK)
    with caplog.at_level(logging.DEBUG):
        first = deps.timeclock_sync_time_records.execute(sync)
        again = deps.timeclock_sync_time_records.execute(sync)
        people = deps.timeclock_list_clock_people.execute(
            ListClockPeopleQuery(MANAGER, T1, U1)
        ).people
        before = _report(deps)
        ana = next(person for person in people if person.name == "Ana no Relógio")
        deps.timeclock_link_clock_person.execute(
            LinkClockPersonCommand(MANAGER, T1, U1, EmployeeId("ana"), PersonRef(ana.person_ref))
        )
        after = _report(deps)

    # Reler não duplica, e a linha estragada é relatada sem derrubar o lote.
    assert (first.imported, again.imported, again.conflicts) == (3, 0, 0)
    assert [(issue.reason, issue.sequence) for issue in first.issues] == [("checksum_mismatch", 3)]
    assert first.covered_until == datetime.fromisoformat("2026-11-04T12:00:00-03:00")
    # Sem vínculo não é falta; com ele, o turno inteiro, com o intervalo declarado descontado.
    assert [(row.status, row.linked) for row in before.rows] == [("pending", False)]
    assert before.unidentified == UnidentifiedResult(people=2, punches=3)
    (row,) = after.rows
    assert (row.display_name, row.status, row.worked_minutes) == ("Ana", "on_time", 424)
    assert after.unidentified == UnidentifiedResult(people=1, punches=1)

    with engine.connect() as connection:
        stored = "\n".join(
            str(value)
            for table in timeclock_metadata.sorted_tables
            for value in connection.execute(text(f"SELECT t::text FROM {table.name} t")).scalars()
        )
    assert ana.person_ref in stored
    numbers = {cpf.lstrip("0") for cpf in (afd.CPF_ANA, afd.CPF_BRUNO)}
    for secret in (*numbers, EMAIL, PASSWORD, TOKEN, "Ana no Relógio"):
        assert secret not in stored
        assert secret not in caplog.text
    assert not any(person.person_ref in caplog.text for person in people)
