"""Invariantes de marcação, vínculo, turno previsto, tolerância e corte."""

import dataclasses
from datetime import UTC, date, datetime, time, timedelta, timezone

import pytest

from restaurant_hub.features.timeclock.domain.entities.clock_person_link import ClockPersonLink
from restaurant_hub.features.timeclock.domain.entities.time_record import TimeRecord
from restaurant_hub.features.timeclock.domain.exceptions.errors import (
    InvalidDayCutoffError,
    InvalidIdentifierError,
    InvalidPlannedShiftError,
    InvalidTimeRecordError,
    InvalidToleranceConfigError,
)
from restaurant_hub.features.timeclock.domain.value_objects.day_cutoffs import DayCutoffs
from restaurant_hub.features.timeclock.domain.value_objects.identifiers import (
    AssignmentId,
    ClockSourceId,
    EmployeeId,
    JobFunctionId,
    PersonRef,
    TenantId,
    UnitId,
)
from restaurant_hub.features.timeclock.domain.value_objects.planned_shift import PlannedShift
from restaurant_hub.features.timeclock.domain.value_objects.tolerance_config import (
    ToleranceConfig,
)

pytestmark = pytest.mark.unit

_NOON = datetime(2026, 12, 7, 12, 0)

_RECORD = TimeRecord(
    tenant_id=TenantId("t1"),
    source_id=ClockSourceId("s1"),
    sequence=1,
    punched_at=_NOON.replace(tzinfo=UTC),
    person_ref=PersonRef("ref"),
)
_LINK = ClockPersonLink(
    tenant_id=TenantId("t1"),
    unit_id=UnitId("u1"),
    person_ref=PersonRef("ref"),
    employee_id=EmployeeId("e1"),
)
_SHIFT = PlannedShift(
    assignment_id=AssignmentId("a1"),
    employee_id=EmployeeId("e1"),
    job_function_id=JobFunctionId("f1"),
    operational_day=date(2026, 12, 7),
    start=_NOON,
    end=_NOON + timedelta(hours=4),
    break_minutes=0,
    planned_minutes=240,
)


@pytest.mark.parametrize("field", ["tenant_id", "source_id", "person_ref"])
def test_marcacao_recusa_identificador_vazio(field: str) -> None:
    with pytest.raises(InvalidIdentifierError):
        dataclasses.replace(_RECORD, **{field: "  "})  # type: ignore[arg-type]


@pytest.mark.parametrize("field", ["tenant_id", "unit_id", "person_ref", "employee_id"])
def test_vinculo_recusa_identificador_vazio(field: str) -> None:
    with pytest.raises(InvalidIdentifierError):
        dataclasses.replace(_LINK, **{field: "  "})  # type: ignore[arg-type]


@pytest.mark.parametrize("field", ["assignment_id", "employee_id", "job_function_id"])
def test_turno_previsto_recusa_identificador_vazio(field: str) -> None:
    with pytest.raises(InvalidIdentifierError):
        dataclasses.replace(_SHIFT, **{field: "  "})  # type: ignore[arg-type]


def test_marcacao_recusa_documento_em_claro_sem_repetir_o_valor() -> None:
    document = "12345678909"

    with pytest.raises(InvalidTimeRecordError) as excinfo:
        dataclasses.replace(_RECORD, person_ref=PersonRef(document))

    assert document not in str(excinfo.value)


@pytest.mark.parametrize("sequence", [0, -1])
def test_marcacao_recusa_nsr_nao_positivo(sequence: int) -> None:
    with pytest.raises(InvalidTimeRecordError):
        dataclasses.replace(_RECORD, sequence=sequence)


@pytest.mark.parametrize(
    "punched_at",
    [
        pytest.param(_NOON, id="sem-fuso"),
        pytest.param(_NOON.replace(second=1, tzinfo=UTC), id="com-segundo"),
        pytest.param(_NOON.replace(microsecond=1, tzinfo=UTC), id="com-microssegundo"),
    ],
)
def test_marcacao_recusa_instante_malformado(punched_at: datetime) -> None:
    with pytest.raises(InvalidTimeRecordError):
        dataclasses.replace(_RECORD, punched_at=punched_at)


def test_a_chave_da_marcacao_e_a_fonte_e_o_nsr_e_nada_mais() -> None:
    other = dataclasses.replace(
        _RECORD,
        punched_at=_NOON.replace(tzinfo=timezone(timedelta(hours=-3))),
        person_ref=PersonRef("outra"),
    )

    assert _RECORD.key == other.key == ("s1", 1)
    assert dataclasses.replace(_RECORD, sequence=2).key != _RECORD.key
    assert dataclasses.replace(_RECORD, source_id=ClockSourceId("s2")).key != _RECORD.key


@pytest.mark.parametrize(
    ("start", "end"),
    [
        pytest.param(_NOON.replace(tzinfo=UTC), _NOON + timedelta(hours=1), id="inicio-com-fuso"),
        pytest.param(_NOON, (_NOON + timedelta(hours=1)).replace(tzinfo=UTC), id="fim-com-fuso"),
        pytest.param(_NOON.replace(second=1), _NOON + timedelta(hours=1), id="inicio-com-segundo"),
        pytest.param(_NOON, _NOON + timedelta(hours=1, microseconds=1), id="fim-com-micro"),
        pytest.param(_NOON, _NOON, id="vazio"),
        pytest.param(_NOON, _NOON - timedelta(hours=1), id="invertido"),
    ],
)
def test_turno_previsto_recusa_horario_malformado(start: datetime, end: datetime) -> None:
    with pytest.raises(InvalidPlannedShiftError):
        dataclasses.replace(_SHIFT, start=start, end=end)


@pytest.mark.parametrize("field", ["break_minutes", "planned_minutes"])
def test_turno_previsto_recusa_minutos_negativos(field: str) -> None:
    with pytest.raises(InvalidPlannedShiftError):
        dataclasses.replace(_SHIFT, **{field: -1})  # type: ignore[arg-type]


def test_a_tolerancia_padrao_e_cinco_e_cinco() -> None:
    assert ToleranceConfig.default() == ToleranceConfig(late_minutes=5, early_leave_minutes=5)


@pytest.mark.parametrize("value", [0, 120])
def test_a_tolerancia_aceita_os_dois_extremos(value: int) -> None:
    config = ToleranceConfig(late_minutes=value, early_leave_minutes=value)

    assert (config.late_minutes, config.early_leave_minutes) == (value, value)


@pytest.mark.parametrize("value", [-1, 121, True, 5.0])
def test_a_tolerancia_recusa_o_que_nao_e_minuto_de_0_a_120(value: int) -> None:
    with pytest.raises(InvalidToleranceConfigError):
        ToleranceConfig(late_minutes=value, early_leave_minutes=5)
    with pytest.raises(InvalidToleranceConfigError):
        ToleranceConfig(late_minutes=5, early_leave_minutes=value)


def test_o_corte_do_dia_e_o_fotografado_e_sem_escala_o_atual() -> None:
    cutoffs = DayCutoffs(current=time(5), by_day={date(2026, 12, 7): time(4)})

    assert cutoffs.opening(date(2026, 12, 7)) == time(4)
    assert cutoffs.opening(date(2026, 12, 8)) == time(5)


@pytest.mark.parametrize("bad", [time(5, tzinfo=UTC), time(5, 0, 1), time(5, 0, 0, 1)])
def test_o_corte_recusa_fuso_e_segundos_nos_dois_lugares(bad: time) -> None:
    with pytest.raises(InvalidDayCutoffError):
        DayCutoffs(current=bad)
    with pytest.raises(InvalidDayCutoffError):
        DayCutoffs(current=time(5), by_day={date(2026, 12, 7): bad})
