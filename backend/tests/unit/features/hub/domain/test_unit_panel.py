"""A conta do painel de uma unidade (`docs/domain/hub/panels.md`)."""

from datetime import date, timedelta
from decimal import Decimal

import pytest

from restaurant_hub.features.hub.domain.services.unit_panel import build_unit_panel
from restaurant_hub.features.hub.domain.value_objects.facts import (
    AttendanceFact,
    DemandedSlots,
    ShiftStatus,
    SlotAssignment,
    TeamMember,
    UnitStaffing,
)
from restaurant_hub.features.hub.domain.value_objects.identifiers import EmployeeId
from restaurant_hub.features.hub.domain.value_objects.period import HubPeriod
from restaurant_hub.features.hub.domain.value_objects.unit_panel import (
    AttendanceCount,
    CoverageDay,
    EmployeeHours,
    UnitPanel,
    UsageDay,
)

pytestmark = pytest.mark.unit

D1 = date(2026, 12, 21)
D2, D3 = D1 + timedelta(1), D1 + timedelta(2)
ANA, BIA, EVA = EmployeeId("ana"), EmployeeId("bia"), EmployeeId("eva")
GONE = EmployeeId("desligada")
TEAM = (
    TeamMember(BIA, "bia", Decimal("44")),
    TeamMember(ANA, "Ana", Decimal("40")),
    TeamMember(EVA, "Eva", None),
)


def _slots(day: date, quantity: int, *who: tuple[EmployeeId, int, bool]) -> DemandedSlots:
    return DemandedSlots(day, quantity, tuple(SlotAssignment(*one) for one in who))


def _staffing(*demands: DemandedSlots, days: tuple[date, ...] = (D1, D2)) -> UnitStaffing:
    return UnitStaffing(frozenset(days), demands)


def _panel(
    staffing: UnitStaffing,
    *facts: AttendanceFact,
    team: tuple[TeamMember, ...] = TEAM,
    last: date = D2,
) -> UnitPanel:
    return build_unit_panel(HubPeriod(D1, last), staffing, team, facts)


def _hours(panel: UnitPanel, who: EmployeeId) -> EmployeeHours:
    return next(row for row in panel.hours if row.employee_id == who)


def _fact(
    who: EmployeeId, status: ShiftStatus, planned: int | None, worked: int | None, day: date = D1
) -> AttendanceFact:
    return AttendanceFact(who, day, status, planned, worked)


# --- cobertura -------------------------------------------------------------------------------


def test_gente_a_mais_numa_vaga_nao_cobre_a_falta_em_outra() -> None:
    panel = _panel(
        _staffing(
            _slots(D1, 1, (ANA, 480, True), (BIA, 480, True)),
            _slots(D1, 2, (EVA, 300, True)),
        )
    )

    assert panel.coverage[0] == CoverageDay(D1, demanded_slots=3, filled_slots=2)


def test_a_vaga_de_quem_foi_desligado_esta_descoberta_e_as_horas_dele_somem() -> None:
    panel = _panel(
        _staffing(_slots(D1, 2, (GONE, 480, True), (ANA, 420, True))),
        _fact(GONE, ShiftStatus.ABSENT, 480, 0),
    )

    assert panel.coverage[0] == CoverageDay(D1, 2, 1)
    assert panel.usage[0] == UsageDay(D1, 420, 0, 0)
    assert GONE not in {row.employee_id for row in panel.hours}
    assert panel.attendance == ()


def test_dia_sem_escala_e_desconhecido_e_dia_com_escala_vazia_e_zero() -> None:
    panel = _panel(_staffing(days=(D2,)), last=D3)

    assert panel.days_without_schedule == 2  # noqa: PLR2004
    assert panel.coverage == (
        CoverageDay(D1, None, None),
        CoverageDay(D2, 0, 0),
        CoverageDay(D3, None, None),
    )
    assert panel.usage == (
        UsageDay(D1, None, None, None),
        UsageDay(D2, 0, 0, 0),
        UsageDay(D3, None, None, None),
    )


# --- uso de extras ---------------------------------------------------------------------------


def test_as_horas_do_dia_saem_em_tres_partes_que_nao_se_repetem() -> None:
    """Sob demanda é sob demanda, conte ou não para a carga: carga ele não tem."""
    panel = _panel(
        _staffing(
            _slots(D1, 3, (ANA, 420, True), (BIA, 240, False), (EVA, 300, True)),
            _slots(D1, 1, (EVA, 60, False)),
        )
    )

    assert panel.usage[0] == UsageDay(
        D1, fixed_minutes=420, extra_period_minutes=240, on_demand_minutes=360
    )


# --- horas por pessoa ------------------------------------------------------------------------


def test_a_linha_inteira_de_quem_foi_escalado_e_trabalhou() -> None:
    panel = _panel(
        _staffing(_slots(D1, 1, (ANA, 420, True)), _slots(D2, 1, (ANA, 240, False))),
        _fact(ANA, ShiftStatus.LATE, 420, 400),
        _fact(ANA, ShiftStatus.PENDING, 240, None, D2),
        _fact(ANA, ShiftStatus.UNSCHEDULED, None, 90),
        _fact(ANA, ShiftStatus.UNSCHEDULED, None, None, D2),
    )

    assert _hours(panel, ANA) == EmployeeHours(
        employee_id=ANA,
        display_name="Ana",
        on_demand=False,
        contracted_minutes=686,  # 2 dos 7 dias de 40 h
        scheduled_minutes=660,
        extra_period_minutes=240,
        worked_minutes=400,
        compared_minutes=420,
        unknown_shifts=1,
        unscheduled_minutes=90,
    )


def test_falta_e_zero_conhecido_e_turno_sem_horas_e_desconhecido() -> None:
    staffing = _staffing(_slots(D1, 2, (ANA, 420, True), (BIA, 420, True)))
    panel = _panel(
        staffing,
        _fact(ANA, ShiftStatus.ABSENT, 420, 0),
        _fact(BIA, ShiftStatus.INCOMPLETE, 420, None),
    )

    ana, bia = _hours(panel, ANA), _hours(panel, BIA)
    assert (ana.worked_minutes, ana.compared_minutes, ana.unknown_shifts) == (0, 420, 0)
    assert (bia.worked_minutes, bia.compared_minutes, bia.unknown_shifts) == (None, 0, 1)
    assert ana.unscheduled_minutes is None


def test_sem_escala_nenhuma_o_escalado_e_a_carga_sao_desconhecidos() -> None:
    row = _hours(_panel(_staffing(days=())), ANA)

    assert (row.contracted_minutes, row.scheduled_minutes, row.extra_period_minutes) == (None,) * 3


def test_a_carga_conta_so_os_dias_com_escala_e_arredonda_o_meio_para_cima() -> None:
    week = tuple(D1 + timedelta(n) for n in range(7))
    full = build_unit_panel(HubPeriod(D1, week[-1]), _staffing(days=week), TEAM, ())
    half = _panel(
        _staffing(days=(D1,)), team=(TeamMember(ANA, "Ana", Decimal("40.075")),)
    )  # 343,5 min

    assert _hours(full, ANA).contracted_minutes == 40 * 60
    assert _hours(half, ANA).contracted_minutes == 344  # noqa: PLR2004


def test_quem_e_sob_demanda_so_aparece_se_foi_escalado_ou_bateu_ponto() -> None:
    idle = _panel(_staffing())
    planned = _panel(_staffing(_slots(D1, 1, (EVA, 300, True))))
    punched = _panel(_staffing(), _fact(EVA, ShiftStatus.UNSCHEDULED, None, 120))

    assert [row.employee_id for row in idle.hours] == [ANA, BIA]
    for panel in (planned, punched):
        row = _hours(panel, EVA)
        assert (row.on_demand, row.contracted_minutes) == (True, None)
    assert _hours(planned, EVA).scheduled_minutes == 300  # noqa: PLR2004


def test_as_pessoas_vem_por_nome_sem_caixa_e_o_empate_pelo_id() -> None:
    team = (
        TeamMember(EmployeeId("z"), "ana", Decimal(1)),
        TeamMember(EmployeeId("b"), "Bia", Decimal(1)),
        TeamMember(EmployeeId("a"), "Ana", Decimal(1)),
    )

    assert [row.employee_id for row in _panel(_staffing(), team=team).hours] == ["a", "z", "b"]


# --- ponto -----------------------------------------------------------------------------------


def test_o_ponto_e_contado_por_dia_e_situacao() -> None:
    panel = _panel(
        _staffing(),
        _fact(ANA, ShiftStatus.ON_TIME, 420, 420, D2),
        _fact(ANA, ShiftStatus.LATE, 420, 400),
        _fact(BIA, ShiftStatus.LATE, 420, 410),
        _fact(BIA, ShiftStatus.ABSENT, 420, 0),
    )

    assert panel.attendance == (
        AttendanceCount(D1, ShiftStatus.ABSENT, 1),
        AttendanceCount(D1, ShiftStatus.LATE, 2),
        AttendanceCount(D2, ShiftStatus.ON_TIME, 1),
    )
