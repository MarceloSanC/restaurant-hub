"""O que os exemplos do doc não travam: cobertura, janelas, fuso, repetidas e insumo inválido."""

import dataclasses
import random
from datetime import UTC, date, datetime, time, timedelta, timezone
from itertools import combinations

import pytest

from restaurant_hub.features.timeclock.domain.exceptions.errors import (
    InvalidReconciliationInputError,
)
from restaurant_hub.features.timeclock.domain.services.instants import ShiftSpan
from restaurant_hub.features.timeclock.domain.services.reconciliation import (
    ReconciliationInput,
    reconcile,
)
from restaurant_hub.features.timeclock.domain.value_objects.attendance import AttendanceStatus
from restaurant_hub.features.timeclock.domain.value_objects.day_cutoffs import DayCutoffs
from restaurant_hub.features.timeclock.domain.value_objects.identifiers import EmployeeId
from restaurant_hub.features.timeclock.domain.value_objects.planned_shift import PlannedShift
from restaurant_hub.features.timeclock.domain.value_objects.tolerance_config import (
    ToleranceConfig,
)
from tests.unit.features.timeclock.domain.services.builders import (
    CUTOFFS,
    DAY,
    EMPLOYEE,
    NEXT_DAY,
    SAO_PAULO,
    at,
    report,
    shift,
    wall,
)

pytestmark = pytest.mark.unit

_PENDING = AttendanceStatus.PENDING
_ABSENT = AttendanceStatus.ABSENT
_INCOMPLETE = AttendanceStatus.INCOMPLETE
_ON_TIME = AttendanceStatus.ON_TIME
_DAY_BEFORE = DAY - timedelta(days=1)


def _statuses(
    shifts: tuple[PlannedShift, ...], punches: str, covered_until: str
) -> list[AttendanceStatus]:
    rows = report(shifts, [at(p) for p in punches.split()], covered_until=at(covered_until)).shifts
    return [row.status for row in rows]


# --- cobertura: falta e incompleto exigem que as marcações já tenham chegado ---


@pytest.mark.parametrize(("covered_until", "expected"), [("22:59", _PENDING), ("23:00", _ABSENT)])
def test_falta_so_depois_do_fim_do_turno_coberto(
    covered_until: str, expected: AttendanceStatus
) -> None:
    assert _statuses((shift("16:00", "23:00"),), "", covered_until) == [expected]


@pytest.mark.parametrize(
    ("covered_until", "expected"), [("+04:59", _PENDING), ("+05:00", _INCOMPLETE)]
)
def test_marcacao_impar_so_e_incompleta_depois_da_janela_do_dia(
    covered_until: str, expected: AttendanceStatus
) -> None:
    assert _statuses((shift("16:00", "23:00"),), "16:00", covered_until) == [expected]


def test_unidade_nunca_sincronizada_nao_tem_falta() -> None:
    (row,) = report((shift("16:00", "23:00"),), [], never_synced=True).shifts

    assert (row.status, row.worked_minutes) == (_PENDING, None)


def test_turno_partido_fecha_o_almoco_com_o_jantar_ainda_pendente() -> None:
    split = (shift("11:00", "15:00"), shift("18:00", "23:00"))

    assert _statuses(split, "11:00 15:00 18:00", "20:00") == [_ON_TIME, _PENDING]


def test_turno_pendente_com_marcacao_par_mostra_a_entrada_e_nao_a_saida() -> None:
    (row,) = report(
        (shift("16:00", "23:00"),), [at("16:10"), at("20:00")], covered_until=at("20:30")
    ).shifts

    assert row.actual_in is not None
    assert row.actual_in.at == wall("16:10")
    assert (row.status, row.actual_out, row.worked_minutes) == (_PENDING, None, None)
    assert (row.late_minutes, row.early_leave_minutes) == (None, None)


def test_turno_pendente_com_marcacao_impar_nao_diz_que_a_ultima_e_saida() -> None:
    (row,) = report(
        (shift("16:00", "23:00"),),
        [at("16:00"), at("19:00"), at("20:00")],
        covered_until=at("20:30"),
    ).shifts

    assert row.actual_in is not None
    assert row.actual_in.at == wall("16:00")
    assert row.actual_out is None


def test_bloco_incompleto_mostra_a_entrada_no_primeiro_turno_e_a_saida_no_ultimo() -> None:
    adjacent = (shift("11:00", "15:00"), shift("15:00", "19:00"))

    first, last = report(adjacent, [at("11:00"), at("13:00"), at("19:00")]).shifts

    assert (first.status, last.status) == (_INCOMPLETE, _INCOMPLETE)
    assert first.actual_in is not None
    assert last.actual_out is not None
    assert (first.actual_in.at, first.actual_out) == (wall("11:00"), None)
    assert (last.actual_in, last.actual_out.at) == (None, wall("19:00"))


# --- tolerância e intervalo ---


@pytest.mark.parametrize(
    ("entry", "leaving", "expected"),
    [
        ("16:05", "22:55", AttendanceStatus.ON_TIME),
        ("16:06", "23:00", AttendanceStatus.LATE),
        ("16:00", "22:54", AttendanceStatus.EARLY_LEAVE),
    ],
)
def test_alem_da_tolerancia_e_estritamente_maior(
    entry: str, leaving: str, expected: AttendanceStatus
) -> None:
    (row,) = report((shift("16:00", "23:00"),), [at(entry), at(leaving)]).shifts

    assert row.status == expected


def test_cada_tolerancia_governa_o_seu_lado() -> None:
    tolerances = ToleranceConfig(late_minutes=30, early_leave_minutes=0)

    (late,) = report(
        (shift("16:00", "23:00"),), [at("16:30"), at("23:00")], tolerances=tolerances
    ).shifts
    (early,) = report(
        (shift("16:00", "23:00"),), [at("16:00"), at("22:59")], tolerances=tolerances
    ).shifts

    assert (late.status, early.status) == (_ON_TIME, AttendanceStatus.EARLY_LEAVE)


def test_o_intervalo_declarado_nao_deixa_as_horas_negativas() -> None:
    (row,) = report((shift("16:00", "23:00", break_minutes=60),), [at("16:00"), at("16:30")]).shifts

    assert row.worked_minutes == 0
    assert row.status == AttendanceStatus.EARLY_LEAVE


def test_quem_so_veio_no_segundo_turno_encostado_atrasa_nele() -> None:
    adjacent = (shift("11:00", "15:00"), shift("15:00", "19:00"))

    first, second = report(adjacent, [at("15:20"), at("19:00")]).shifts

    assert (first.status, second.status) == (_ABSENT, AttendanceStatus.LATE)
    assert second.late_minutes == timedelta(minutes=20) // timedelta(minutes=1)


# --- janela do dia ---


def test_turno_que_cruza_a_meia_noite_e_o_corte_fica_no_dia_dele() -> None:
    """Fecha às 04:00 e sai 05:30, depois do corte das 05:00: ainda é o dia de ontem."""
    result = report(
        (shift("20:00", "+04:00"),), [at("20:00"), at("+05:30")], first_day=DAY, last_day=NEXT_DAY
    )

    (row,) = result.shifts
    assert (row.shift.operational_day, row.status) == (DAY, _ON_TIME)
    assert row.actual_out is not None
    assert row.actual_out.at == wall("+05:30")
    assert result.unscheduled == ()


def test_o_corte_de_cada_dia_separa_quem_esta_sem_turno() -> None:
    """A marcação na fronteira é do dia seguinte, e o corte é o fotografado nele."""
    punches = [at("+03:00"), at("+04:00"), at("+05:00")]
    cutoffs = DayCutoffs(current=time(5), by_day={NEXT_DAY: time(4)})

    result = report((), punches, last_day=NEXT_DAY, cutoffs=cutoffs)

    assert [(row.operational_day, row.first_in, row.last_out) for row in result.unscheduled] == [
        (DAY, wall("+03:00"), None),
        (NEXT_DAY, wall("+04:00"), wall("+05:00")),
    ]


def test_o_turno_do_dia_vizinho_decide_a_ponta_mas_nao_aparece() -> None:
    """O de ontem acabou às 06:00: a saída dele às 06:10 não é trabalho fora de escala hoje."""
    yesterday = shift("22:00", "+06:00", day=_DAY_BEFORE)
    punches = [at("22:00", day=_DAY_BEFORE), at("06:10")]

    assert report((yesterday,), punches).unscheduled == ()
    assert report((yesterday,), punches).shifts == ()
    assert len(report((), punches).unscheduled) == 1


@pytest.mark.parametrize("asked", [DAY, NEXT_DAY])
def test_pedir_um_so_dos_dias_encostados_da_a_mesma_linha(asked: date) -> None:
    touching = (shift("22:00", "+06:00"), shift("06:00", "14:00", day=NEXT_DAY))
    punches = [at("22:00"), at("+14:00")]
    both = report(touching, punches, last_day=NEXT_DAY)

    alone = report(touching, punches, first_day=asked, last_day=asked)

    assert alone.shifts == tuple(row for row in both.shifts if row.shift.operational_day == asked)


def test_trabalho_fora_do_bloco_de_dias_encostados_vai_para_o_dia_mais_perto() -> None:
    touching = (shift("22:00", "+06:00"), shift("06:00", "14:00", day=NEXT_DAY))
    punches = [at("18:00"), at("19:00"), at("22:00"), at("+14:00"), at("+16:00"), at("+18:00")]

    extras = report(touching, punches, last_day=NEXT_DAY).unscheduled

    assert [(row.operational_day, row.worked_minutes) for row in extras] == [
        (DAY, 60),
        (NEXT_DAY, 120),
    ]


def test_turno_que_invade_o_dia_seguinte_inteiro_nao_conta_a_marcacao_duas_vezes() -> None:
    """Turno de 24 h até o corte de depois de amanhã: as janelas não se sobrepõem."""
    after_next = NEXT_DAY + timedelta(days=1)
    long_shift = dataclasses.replace(
        shift("04:00", "+04:00", day=NEXT_DAY), operational_day=DAY, end=wall("+04:00", NEXT_DAY)
    )
    punches = [at("04:00", NEXT_DAY), at("06:00", after_next)]

    result = report((long_shift,), punches, last_day=after_next)

    assert [row.status for row in result.shifts] == [_ON_TIME]
    assert result.unscheduled == ()


# --- marcações repetidas ---


def test_a_repeticao_de_uma_saida_nao_vira_o_dia_seguinte() -> None:
    result = report((), [at("+03:00"), at("+04:58"), at("+05:01")], last_day=NEXT_DAY)

    (row,) = result.unscheduled
    assert (row.operational_day, row.last_out) == (DAY, wall("+04:58"))


@pytest.mark.parametrize(("second", "kept"), [("20:04", False), ("20:05", True)])
def test_repetida_e_a_menos_de_cinco_minutos_da_ultima_mantida(second: str, kept: bool) -> None:
    (row,) = report((), [at("18:00"), at("20:00"), at(second)]).unscheduled

    assert (row.last_out == wall(second)) is kept


def test_na_troca_de_turno_ficam_so_duas_marcacoes() -> None:
    adjacent = (shift("11:00", "15:00"), shift("15:00", "19:00"))
    punches = [at(p) for p in ("11:00", "14:57", "15:00", "15:00", "15:02", "19:00")]

    first, second = report(adjacent, punches).shifts

    assert first.actual_out is not None
    assert second.actual_in is not None
    assert (first.actual_out.at, second.actual_in.at) == (wall("14:57"), wall("15:00"))


def test_entre_turnos_sobrepostos_nao_ha_troca() -> None:
    overlapping = (shift("11:00", "15:00"), shift("14:00", "19:00"))

    rows = report(overlapping, [at(p) for p in ("11:00", "13:58", "14:01", "19:00")]).shifts

    assert [row.status for row in rows] == [_INCOMPLETE, _INCOMPLETE]


def test_a_mesma_batida_duas_vezes_na_troca_e_uma_so() -> None:
    adjacent = (shift("11:00", "15:00"), shift("15:00", "19:00"))

    rows = report(adjacent, [at("11:00"), at("15:00"), at("15:00")]).shifts

    assert [row.status for row in rows] == [_ON_TIME, _ABSENT]


# --- fronteiras do pareamento ---

_SPLIT = (shift("11:00", "15:00"), shift("18:00", "23:00"))
_ADJACENT = (shift("11:00", "15:00"), shift("15:00", "19:00"))


@pytest.mark.parametrize(
    ("shifts", "punches", "expected"),
    [
        pytest.param(_SPLIT, "11:00", [_INCOMPLETE, _ABSENT], id="so-a-entrada-do-almoco"),
        pytest.param(_SPLIT, "15:00 23:00", [_INCOMPLETE, _INCOMPLETE], id="duas-saidas"),
        pytest.param(
            _SPLIT, "11:00 22:00 22:30 23:00", [_INCOMPLETE, _INCOMPLETE], id="uma-e-tres"
        ),
        pytest.param(
            _SPLIT,
            "11:00 15:00 16:30 23:00",
            [_ON_TIME, _ON_TIME],
            id="no-meio-do-vao-e-do-segundo",
        ),
        pytest.param(
            (shift("11:00", "15:00"), shift("15:01", "19:00")),
            "11:00 15:00 15:06 19:00",
            [_ON_TIME, _ON_TIME],
            id="vao-de-um-minuto",
        ),
        pytest.param(
            _ADJACENT,
            "11:00 15:05",
            [_ON_TIME, AttendanceStatus.EARLY_LEAVE],
            id="cinco-minutos-depois-da-troca-ja-e-presenca",
        ),
        pytest.param(
            _ADJACENT,
            "14:55 19:00",
            [AttendanceStatus.LATE, _ON_TIME],
            id="cinco-minutos-antes-da-troca-ja-e-presenca",
        ),
    ],
)
def test_fronteiras_do_pareamento(
    shifts: tuple[PlannedShift, ...], punches: str, expected: list[AttendanceStatus]
) -> None:
    rows = report(shifts, [at(punch) for punch in punches.split()]).shifts

    assert [row.status for row in rows] == expected


def test_marcacao_sozinha_no_meio_do_turno_e_entrada() -> None:
    (row,) = report((shift("16:00", "20:00"),), [at("18:00")]).shifts

    assert row.actual_in is not None
    assert (row.actual_in.at, row.actual_out) == (wall("18:00"), None)


@pytest.mark.parametrize("punches", ["10:00 11:00", "15:00 16:00"])
def test_periodo_que_so_encosta_no_turno_e_fora_de_escala(punches: str) -> None:
    result = report((shift("11:00", "15:00"),), [at(punch) for punch in punches.split()])

    assert [row.status for row in result.shifts] == [_ABSENT]
    assert [row.worked_minutes for row in result.unscheduled] == [60]


def test_o_bloco_vai_ate_o_fim_do_turno_que_contem_o_outro() -> None:
    nested = (shift("11:00", "19:00"), shift("12:00", "14:00"))

    assert report(nested, [at("15:00"), at("19:00")]).unscheduled == ()


# --- horário de verão: datas reais de São Paulo (Decreto 9.772/2019 encerrou depois delas) ---


def test_a_hora_que_se_repete_conta_as_duas_vezes_e_na_ordem_certa() -> None:
    """17→18/02/2018: à meia-noite o relógio voltou para 23:00.

    A pausa começa às 23:30 da primeira passagem e termina às 23:10 da segunda: pelo relógio,
    a volta viria antes da saída.
    """
    day = date(2018, 2, 17)
    summer, standard = timezone(timedelta(hours=-2)), timezone(timedelta(hours=-3))
    punches = [
        at("18:00", day, summer),
        at("23:30", day, summer),
        at("23:10", day, standard),
        at("+02:00", day, standard),
    ]

    (row,) = report(
        (shift("18:00", "+02:00", day=day),), punches, first_day=day, last_day=day
    ).shifts

    assert (row.status, row.late_minutes, row.early_leave_minutes) == (_ON_TIME, 0, 0)
    before_break, after_break = 330, 170
    assert row.worked_minutes == before_break + after_break


def test_o_fim_na_hora_que_nao_existiu_nao_vira_saida_antecipada() -> None:
    """03→04/11/2018: à meia-noite o relógio pulou para 01:00, e o turno acabava 00:00."""
    day = date(2018, 11, 3)
    punches = [at("16:00", day), datetime(2018, 11, 4, 3, 0, tzinfo=UTC)]

    (row,) = report(
        (shift("16:00", "+00:00", day=day),), punches, first_day=day, last_day=day
    ).shifts

    assert (row.status, row.worked_minutes, row.early_leave_minutes) == (_ON_TIME, 480, 0)
    assert row.actual_out is not None
    assert row.actual_out.at == wall("+01:00", day)


def test_turno_dentro_da_hora_pulada_nao_termina_antes_de_comecar() -> None:
    day = date(2018, 11, 3)
    vanished = shift("+00:30", "+01:10", day=day)

    span = ShiftSpan.of(vanished, SAO_PAULO)

    assert span.start == span.end
    (row,) = report((vanished,), [], first_day=day, last_day=day).shifts
    assert row.status == _ABSENT


def test_o_mesmo_instante_noutro_fuso_da_o_mesmo_relatorio() -> None:
    evening = (shift("16:00", "+00:00"),)
    local = [at("16:00"), at("+00:00")]

    assert report(evening, [punch.astimezone(UTC) for punch in local]) == report(evening, local)


# --- propriedades ---

_ROSTERS = {
    "um-turno": (shift("16:00", "23:00"),),
    "partido": (shift("11:00", "15:00"), shift("18:00", "23:00")),
    "encostado": (shift("11:00", "15:00"), shift("15:00", "19:00")),
    "sobreposto": (shift("11:00", "16:00"), shift("14:00", "19:00")),
    "sem-turno": (),
}
_GRID = ("08:00", "10:55", "13:00", "14:57", "15:03", "17:58", "20:00", "23:04", "+01:00")


@pytest.mark.parametrize("roster", _ROSTERS)
@pytest.mark.parametrize("count", [2, 4, 6])
def test_cada_minuto_pareado_conta_uma_vez_so(roster: str, count: int) -> None:
    """Horas conhecidas em todas as linhas somam exatamente os pares: nada some nem dobra."""
    checked = 0
    for chosen in combinations(_GRID, count):
        punches = [at(clock) for clock in chosen]
        result = report(_ROSTERS[roster], punches)
        minutes = [row.worked_minutes for row in result.shifts]
        minutes += [row.worked_minutes for row in result.unscheduled]
        if None in minutes:
            continue
        paired = sum(
            (end - start) // timedelta(minutes=1)
            for start, end in zip(punches[::2], punches[1::2], strict=True)
        )
        assert sum(m for m in minutes if m is not None) == paired, chosen
        checked += 1
    assert checked


def test_a_ordem_de_chegada_nao_muda_o_relatorio() -> None:
    """Marcação off-line entra com NSR novo e horário velho."""
    shifts = [shift("11:00", "15:00"), shift("15:00", "19:00"), shift("20:00", "+02:00")]
    punches = [at(p) for p in ("11:00", "14:58", "15:01", "19:00", "20:10", "+02:00")]
    expected = report(shifts, punches)
    shuffler = random.Random(7)

    for _ in range(20):
        shuffler.shuffle(shifts)
        shuffler.shuffle(punches)
        assert report(shifts, punches) == expected


# --- insumo ---

_VALID = ReconciliationInput(
    employee_id=EMPLOYEE,
    first_day=DAY,
    last_day=DAY,
    shifts=(shift("16:00", "23:00"),),
    punches=(at("16:00"),),
    cutoffs=CUTOFFS,
    zone=SAO_PAULO,
    tolerances=ToleranceConfig.default(),
    covered_until=None,
)


def test_insumo_recusa_dias_invertidos() -> None:
    with pytest.raises(InvalidReconciliationInputError):
        dataclasses.replace(_VALID, first_day=NEXT_DAY)


def test_insumo_recusa_turno_de_outro_funcionario() -> None:
    with pytest.raises(InvalidReconciliationInputError):
        dataclasses.replace(_VALID, employee_id=EmployeeId("e2"))


def test_insumo_recusa_turno_repetido() -> None:
    with pytest.raises(InvalidReconciliationInputError):
        dataclasses.replace(_VALID, shifts=_VALID.shifts * 2)


def test_insumo_recusa_marcacao_sem_fuso() -> None:
    with pytest.raises(InvalidReconciliationInputError):
        dataclasses.replace(_VALID, punches=(wall("16:00"),))


def test_insumo_recusa_cobertura_sem_fuso() -> None:
    with pytest.raises(InvalidReconciliationInputError):
        dataclasses.replace(_VALID, covered_until=wall("16:00"))


def test_o_insumo_valido_concilia() -> None:
    assert len(reconcile(_VALID).shifts) == 1
