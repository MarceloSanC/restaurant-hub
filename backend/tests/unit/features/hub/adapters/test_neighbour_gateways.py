"""Os três gateways de leitura do hub: o que passa da fachada do vizinho, e com que endereço."""

from datetime import UTC, date, datetime
from decimal import Decimal

import pytest

from restaurant_hub.features.hub.adapters.out.scheduling.local_schedule_read_adapter import (
    LocalScheduleReadAdapter,
)
from restaurant_hub.features.hub.adapters.out.staff.local_staff_read_adapter import (
    LocalStaffReadAdapter,
)
from restaurant_hub.features.hub.adapters.out.timeclock.local_attendance_read_adapter import (
    LocalAttendanceReadAdapter,
)
from restaurant_hub.features.hub.domain.value_objects.facts import (
    AttendanceFact,
    DemandedSlots,
    ShiftStatus,
    SlotAssignment,
    TeamMember,
    UnitAttendance,
    UnitStaffing,
)
from restaurant_hub.features.hub.domain.value_objects.identifiers import (
    EmployeeId,
    TenantId,
    UnitId,
)
from restaurant_hub.features.scheduling.application.facade import (
    StaffedAssignment,
    StaffedDays,
    StaffedDemand,
)
from restaurant_hub.features.timeclock.application.facade import (
    AttendanceEntry,
    AttendancePeriod,
)
from restaurant_hub.features.timeclock.domain.value_objects.attendance import AttendanceStatus

pytestmark = pytest.mark.unit

T1, U1 = TenantId("t1"), UnitId("u1")
D1, D2 = date(2026, 12, 21), date(2026, 12, 22)
ANA = EmployeeId("ana")


class _Facade:
    """Responde o mesmo a qualquer leitura, e guarda o endereço pedido."""

    def __init__(self, answer: object) -> None:
        self.asked: list[tuple[object, ...]] = []
        self._answer = answer

    def _read(self, *address: object) -> object:
        self.asked.append(address)
        return self._answer

    list_staffed_days = list_active_records = read_period = _read


def test_as_vagas_chegam_com_quem_as_ocupa_e_os_dias_com_escala() -> None:
    facade = _Facade(
        StaffedDays((D1, D2), (StaffedDemand(D1, 2, (StaffedAssignment("ana", 420, False),)),))
    )

    found = LocalScheduleReadAdapter(facade).read_staffing(T1, U1, D1, D2)  # type: ignore[arg-type]

    assert found == UnitStaffing(
        frozenset({D1, D2}), (DemandedSlots(D1, 2, (SlotAssignment(ANA, 420, False),)),)
    )
    assert facade.asked == [("t1", "u1", D1, D2)]


def test_do_registro_so_passam_o_nome_e_a_carga() -> None:
    class _Record:
        employee_id, name, weekly_hours = "ana", "Ana", Decimal("43.5")

    class _OnDemand:
        employee_id, name, weekly_hours = "eva", "Eva", None

    facade = _Facade((_Record(), _OnDemand()))

    assert LocalStaffReadAdapter(facade).list_team(T1, U1) == (  # type: ignore[arg-type]
        TeamMember(ANA, "Ana", Decimal("43.5")),
        TeamMember(EmployeeId("eva"), "Eva", None),
    )
    assert facade.asked == [("t1", "u1")]


def test_o_ponto_chega_conciliado_e_o_ator_vai_junto() -> None:
    actor, covered, synced = object(), datetime(2026, 12, 22, tzinfo=UTC), datetime.now(UTC)
    facade = _Facade(
        AttendancePeriod(
            (
                AttendanceEntry("ana", D1, "late", 420, 400),
                AttendanceEntry("ana", D2, "unscheduled", None, None),
            ),
            has_clock=True,
            covered_until=covered,
            last_synced_at=synced,
        )
    )

    found = LocalAttendanceReadAdapter(facade).read_attendance(actor, T1, U1, D1, D2)  # type: ignore[arg-type]

    assert found == UnitAttendance(
        (
            AttendanceFact(ANA, D1, ShiftStatus.LATE, 420, 400),
            AttendanceFact(ANA, D2, ShiftStatus.UNSCHEDULED, None, None),
        ),
        has_clock=True,
        covered_until=covered,
        last_synced_at=synced,
    )
    assert facade.asked == [(actor, "t1", "u1", D1, D2)]


def test_as_situacoes_sao_as_do_ponto() -> None:
    """Situação nova no ponto, sem par aqui, viraria erro 500 na leitura do hub."""
    assert {s.value for s in ShiftStatus} == {s.value for s in AttendanceStatus}
