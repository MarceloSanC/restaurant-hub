"""`ScheduleReadFacade` — o que scheduling mostra ao ponto (Stage 7.4, ADR 7.4.0002)."""

import dataclasses
import inspect
from datetime import date, time, timedelta

import pytest

from restaurant_hub.features.scheduling.application.facade import (
    PlannedAssignment,
    PlannedDays,
    ScheduleReadFacade,
    StaffedAssignment,
    StaffedDays,
    StaffedDemand,
)
from restaurant_hub.features.scheduling.application.ports.out.schedule_config_repository import (
    SchedulingSettings,
)
from restaurant_hub.features.scheduling.domain.entities.schedule import Schedule
from restaurant_hub.features.scheduling.domain.value_objects.demand_quantity import (
    DemandQuantity,
)
from restaurant_hub.features.scheduling.domain.value_objects.identifiers import (
    AssignmentId,
    EmployeeId,
    ShiftBandId,
    ShiftDemandId,
)
from restaurant_hub.features.scheduling.domain.value_objects.operational_calendar import (
    DayCutoff,
    OperationalCalendar,
    Weekday,
)
from restaurant_hub.features.scheduling.domain.value_objects.time_range import TimeRange
from restaurant_hub.features.scheduling.domain.value_objects.validation_config import (
    ValidationConfig,
)
from tests.fakes.features.scheduling.in_memory_schedule_repository import (
    InMemoryScheduleRepository,
)
from tests.unit.features.scheduling.application.conftest import (
    COOK,
    MONDAY,
    ONE_DAY,
    T1,
    U1,
    U2,
    World,
    at,
    blank_change,
    schedule,
)

pytestmark = pytest.mark.unit

_TUESDAY = MONDAY + ONE_DAY


def _facade(world: World) -> ScheduleReadFacade:
    return ScheduleReadFacade(world.schedules, world.config)


def _with_shift(base: Schedule, day: date, key: str, **override: int) -> Schedule:
    """Uma faixa 16:00–00:00 com 60 min de intervalo e a Ana alocada."""
    band, demand, assignment = ShiftBandId(f"b{key}"), ShiftDemandId(f"d{key}"), AssignmentId(key)
    planned = (
        base.enable_band(band, TimeRange(at(day, 16), at(day + ONE_DAY, 0), break_minutes=60))
        .declare_demand(demand, band, COOK, DemandQuantity(2))
        .assign(assignment, demand, EmployeeId("ana"))
    )
    if "break_minutes" in override:
        planned = planned.declare_allocation_break(assignment, override["break_minutes"])
    return planned


def test_so_os_turnos_do_intervalo_com_as_horas_prontas(world: World) -> None:
    planned = _with_shift(schedule(), MONDAY, "a1")
    planned = _with_shift(planned, _TUESDAY, "a2", break_minutes=30)
    planned = _with_shift(planned, _TUESDAY + ONE_DAY, "a3")
    world.schedules.add(planned, blank_change())

    days = _facade(world).list_planned_days(T1, U1, MONDAY, _TUESDAY)

    assert days.assignments == (
        PlannedAssignment("a1", "ana", COOK, MONDAY, at(MONDAY, 16), at(_TUESDAY, 0), 60, 420),
        PlannedAssignment(
            "a2", "ana", COOK, _TUESDAY, at(_TUESDAY, 16), at(_TUESDAY + ONE_DAY, 0), 30, 450
        ),
    )


def test_o_corte_sai_por_dia_com_escala_e_o_atual_a_parte(world: World) -> None:
    """O dia sem escala usa o corte de hoje; o dia com escala, o fotografado nela."""
    world.schedules.add(schedule(), blank_change())
    world.config.set_settings(
        T1,
        SchedulingSettings(
            OperationalCalendar(Weekday.MONDAY, DayCutoff(time(3))), ValidationConfig.default()
        ),
    )

    days = _facade(world).list_planned_days(T1, U1, MONDAY - ONE_DAY, MONDAY + ONE_DAY)

    assert days.cutoff_by_day == {MONDAY: time(5), _TUESDAY: time(5)}
    assert days.current_cutoff == time(3)


def test_a_madrugada_antes_do_corte_e_do_dia_anterior(world: World) -> None:
    band, demand = ShiftBandId("b"), ShiftDemandId("d")
    planned = (
        schedule()
        .enable_band(band, TimeRange(at(_TUESDAY, 1), at(_TUESDAY, 4)))
        .declare_demand(demand, band, COOK, DemandQuantity(1))
        .assign(AssignmentId("a"), demand, EmployeeId("ana"))
    )
    world.schedules.add(planned, blank_change())

    found = _facade(world).list_planned_days(T1, U1, MONDAY, MONDAY).assignments

    assert [a.operational_day for a in found] == [MONDAY]
    assert _facade(world).list_planned_days(T1, U1, _TUESDAY, _TUESDAY).assignments == ()


@pytest.mark.parametrize(("tenant", "unit"), [(T1, U2), ("t2", U1)])
def test_nao_cruza_unidade_nem_restaurante(world: World, tenant: str, unit: str) -> None:
    world.schedules.add(_with_shift(schedule(), MONDAY, "a1"), blank_change())

    days = _facade(world).list_planned_days(tenant, unit, MONDAY, MONDAY + timedelta(days=6))

    assert days == PlannedDays((), {}, time(5))


def test_a_fachada_so_expoe_primitivos_e_nao_recebe_ator() -> None:
    parameters = inspect.signature(ScheduleReadFacade.list_planned_days).parameters
    annotations = {field.type for field in dataclasses.fields(PlannedAssignment)}

    assert list(parameters) == ["self", "tenant_id", "unit_id", "first_day", "last_day"]
    assert {getattr(kind, "__module__", "builtins") for kind in annotations} <= {
        "builtins",
        "datetime",
    }


# --- as vagas, para o hub (Stage 8.1, ADR 8.1.0001) ------------------------------------------


def test_as_vagas_do_intervalo_saem_com_quem_as_ocupa(world: World) -> None:
    planned = _with_shift(schedule(), MONDAY, "a1", break_minutes=30)
    planned = planned.assign(AssignmentId("a1b"), ShiftDemandId("da1"), EmployeeId("bia"))
    planned = planned.declare_workload_counting(AssignmentId("a1b"), counts=False)
    planned = _with_shift(planned, _TUESDAY + ONE_DAY, "a3")
    world.schedules.add(planned, blank_change())

    days = _facade(world).list_staffed_days(T1, U1, MONDAY, _TUESDAY)

    assert days == StaffedDays(
        (MONDAY, _TUESDAY),
        (
            StaffedDemand(
                MONDAY,
                2,
                (StaffedAssignment("ana", 450, True), StaffedAssignment("bia", 420, False)),
            ),
        ),
    )


def test_vaga_sem_ninguem_aparece_e_dia_sem_escala_nao(world: World) -> None:
    """A vaga aberta é o que a cobertura mede; o dia sem escala não é dia sem vaga."""
    empty = (
        schedule()
        .enable_band(ShiftBandId("b"), TimeRange(at(MONDAY, 16), at(MONDAY, 20)))
        .declare_demand(ShiftDemandId("d"), ShiftBandId("b"), COOK, DemandQuantity(3))
    )
    world.schedules.add(empty, blank_change())

    days = _facade(world).list_staffed_days(T1, U1, MONDAY - ONE_DAY, MONDAY)

    assert days == StaffedDays((MONDAY,), (StaffedDemand(MONDAY, 3, ()),))


def test_a_vaga_da_madrugada_e_do_dia_anterior(world: World) -> None:
    planned = (
        schedule()
        .enable_band(ShiftBandId("b"), TimeRange(at(_TUESDAY, 1), at(_TUESDAY, 4)))
        .declare_demand(ShiftDemandId("d"), ShiftBandId("b"), COOK, DemandQuantity(1))
    )
    world.schedules.add(planned, blank_change())

    days = _facade(world).list_staffed_days(T1, U1, MONDAY, MONDAY)

    assert [demand.operational_day for demand in days.demands] == [MONDAY]


@pytest.mark.parametrize(("tenant", "unit"), [(T1, U2), ("t2", U1)])
def test_as_vagas_nao_cruzam_unidade_nem_restaurante(world: World, tenant: str, unit: str) -> None:
    world.schedules.add(_with_shift(schedule(), MONDAY, "a1"), blank_change())

    assert _facade(world).list_staffed_days(tenant, unit, MONDAY, _TUESDAY) == StaffedDays((), ())


# --- uma leitura para os dois métodos (issue #453, ADR 8.1.0001) ------------------------------


def _three_weeks(world: World) -> ScheduleReadFacade:
    """Três semanas seguidas, um turno por dia; o hub pede a do meio, e o ponto, um dia a mais."""
    for week in range(-1, 2):
        first = MONDAY + timedelta(days=7 * week)
        planned = schedule(f"s{week}", first)
        for day in range(7):
            planned = _with_shift(planned, first + timedelta(days=day), f"{week}.{day}")
        world.schedules.add(planned, blank_change())
    return _facade(world)


def test_o_pedido_menor_sai_do_que_ja_foi_lido_e_e_o_mesmo(world: World) -> None:
    facade, sunday = _three_weeks(world), MONDAY + timedelta(days=6)
    apart = facade.list_staffed_days(T1, U1, MONDAY, sunday)
    world.schedules.calls.clear()

    with facade.single_reading():
        facade.list_planned_days(T1, U1, MONDAY - ONE_DAY, sunday + ONE_DAY)
        together = _facade(world).list_staffed_days(T1, U1, MONDAY, sunday)

    assert world.schedules.calls == ["list_days"]
    assert together == apart
    assert len(together.scheduled_days) == 7  # noqa: PLR2004


@pytest.mark.parametrize(
    ("tenant", "unit", "before", "after"),
    [(T1, U2, 0, 0), ("t2", U1, 0, 0), (T1, U1, 1, 0), (T1, U1, 0, 1)],
)
def test_outra_unidade_ou_dia_nao_lido_vai_ao_banco(
    world: World, tenant: str, unit: str, before: int, after: int
) -> None:
    facade = _three_weeks(world)
    first, last = MONDAY - before * ONE_DAY, MONDAY + after * ONE_DAY
    apart = facade.list_staffed_days(tenant, unit, first, last)
    world.schedules.calls.clear()

    with facade.single_reading():
        facade.list_staffed_days(T1, U1, MONDAY, MONDAY)
        together = facade.list_staffed_days(tenant, unit, first, last)

    assert world.schedules.calls == ["list_days", "list_days"]
    assert together == apart


def test_a_leitura_guardada_acaba_com_o_trecho_mesmo_com_erro(world: World) -> None:
    """De um pedido para outro nada fica: a escala corrigida aparece na leitura seguinte."""
    facade = _facade(world)
    with pytest.raises(RuntimeError), facade.single_reading():
        assert facade.list_staffed_days(T1, U1, MONDAY, MONDAY) == StaffedDays((), ())
        raise RuntimeError
    world.schedules.add(_with_shift(schedule(), MONDAY, "a1"), blank_change())

    with facade.single_reading():
        assert facade.list_staffed_days(T1, U1, MONDAY, MONDAY).scheduled_days == (MONDAY,)


def test_fachada_sobre_outro_repositorio_nao_entra_na_leitura(world: World) -> None:
    elsewhere = InMemoryScheduleRepository()
    elsewhere.add(_with_shift(schedule(), MONDAY, "a1"), blank_change())
    other = ScheduleReadFacade(elsewhere, world.config)

    with _facade(world).single_reading():
        assert _facade(world).list_staffed_days(T1, U1, MONDAY, MONDAY) == StaffedDays((), ())
        assert other.list_staffed_days(T1, U1, MONDAY, MONDAY).scheduled_days == (MONDAY,)
