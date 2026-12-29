"""Os três gateways de leitura sobre a fachada real do vizinho, com os fakes dele por baixo."""

from datetime import date, datetime, time, timedelta

import pytest

from restaurant_hub.features.identity.application.facade import IdentityUnitFacade
from restaurant_hub.features.identity.application.use_cases.get_unit_timezone import (
    GetUnitTimezoneUseCase,
)
from restaurant_hub.features.identity.domain.entities.unit import Unit
from restaurant_hub.features.identity.domain.value_objects.identifiers import (
    RestaurantId,
)
from restaurant_hub.features.identity.domain.value_objects.identifiers import (
    UnitId as IdentityUnitId,
)
from restaurant_hub.features.scheduling.application.facade import (
    PlannedAssignment,
    PlannedDays,
)
from restaurant_hub.features.timeclock.adapters.out.identity.local_unit_timezone import (
    LocalUnitTimezone,
)
from restaurant_hub.features.timeclock.adapters.out.scheduling.local_schedule_read_adapter import (
    LocalScheduleReadAdapter,
)
from restaurant_hub.features.timeclock.adapters.out.staff.local_staff_read_adapter import (
    LocalStaffReadAdapter,
)
from restaurant_hub.features.timeclock.application.ports.out.schedule_read_port import (
    PlannedPeriod,
)
from restaurant_hub.features.timeclock.application.ports.out.staff_read_port import StaffMember
from restaurant_hub.features.timeclock.domain.value_objects.day_cutoffs import DayCutoffs
from restaurant_hub.features.timeclock.domain.value_objects.identifiers import (
    AssignmentId,
    EmployeeId,
    JobFunctionId,
    TenantId,
    UnitId,
)
from restaurant_hub.features.timeclock.domain.value_objects.planned_shift import PlannedShift
from tests.fakes.features.identity.in_memory_unit_repository import InMemoryUnitRepository

pytestmark = pytest.mark.unit

T1, T2, U1 = TenantId("t1"), TenantId("t2"), UnitId("u1")
MONDAY = date(2026, 12, 21)


def test_o_fuso_e_o_da_unidade_e_nao_cruza_restaurante() -> None:
    units = InMemoryUnitRepository()
    units.add(
        Unit(
            id=IdentityUnitId("u1"),
            restaurant_id=RestaurantId("t1"),
            name="Centro",
            timezone="America/Manaus",
        )
    )
    adapter = LocalUnitTimezone(IdentityUnitFacade(GetUnitTimezoneUseCase(units)))

    assert adapter.find_timezone(T1, U1) == "America/Manaus"
    assert adapter.find_timezone(T2, U1) is None
    assert adapter.find_timezone(T1, UnitId("u9")) is None


class _StaffFacade:
    """`StaffReadFacade.list_records` com os campos que o adapter lê."""

    def __init__(self) -> None:
        self.asked: list[tuple[object, ...]] = []

    def list_records(self, tenant_id: str, unit_id: str, ids: frozenset[str]) -> tuple[object, ...]:
        self.asked.append((tenant_id, unit_id, ids))

        class _Record:
            employee_id, name, active = "ana", "Ana", False

        return (_Record(),)


def test_do_registro_so_passa_o_nome_e_se_esta_ativo() -> None:
    facade = _StaffFacade()
    adapter = LocalStaffReadAdapter(facade)  # type: ignore[arg-type]

    found = adapter.list_members(T1, U1, frozenset({EmployeeId("ana")}))

    assert found == (StaffMember(EmployeeId("ana"), "Ana", active=False),)
    assert facade.asked == [("t1", "u1", frozenset({"ana"}))]


class _ScheduleFacade:
    def __init__(self, days: PlannedDays) -> None:
        self.days = days
        self.asked: list[tuple[object, ...]] = []

    def list_planned_days(self, *address: object) -> PlannedDays:
        self.asked.append(address)
        return self.days


def test_o_previsto_chega_com_as_horas_e_os_cortes_da_escala() -> None:
    start, end = datetime(2026, 12, 21, 16), datetime(2026, 12, 22)
    facade = _ScheduleFacade(
        PlannedDays(
            (PlannedAssignment("a1", "ana", "cook", MONDAY, start, end, 60, 420),),
            {MONDAY: time(4)},
            time(5),
        )
    )
    adapter = LocalScheduleReadAdapter(facade)  # type: ignore[arg-type]
    last = MONDAY + timedelta(days=1)

    assert adapter.list_planned(T1, U1, MONDAY, last) == PlannedPeriod(
        (
            PlannedShift(
                AssignmentId("a1"),
                EmployeeId("ana"),
                JobFunctionId("cook"),
                MONDAY,
                start,
                end,
                60,
                420,
            ),
        ),
        DayCutoffs(time(5), {MONDAY: time(4)}),
    )
    assert facade.asked == [("t1", "u1", MONDAY, last)]
