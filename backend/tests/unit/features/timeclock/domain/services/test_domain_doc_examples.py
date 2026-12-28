"""Os exemplos de `attendance.md` §4.1 e §5.5, na numeração do doc: são o oráculo da conciliação."""

from dataclasses import dataclass
from datetime import datetime

import pytest

from restaurant_hub.features.timeclock.domain.services.day_windows import windows
from restaurant_hub.features.timeclock.domain.services.instants import ShiftSpan
from restaurant_hub.features.timeclock.domain.value_objects.attendance import ShiftAttendance
from restaurant_hub.features.timeclock.domain.value_objects.planned_shift import PlannedShift
from tests.unit.features.timeclock.domain.services.builders import (
    CUTOFFS,
    DAY,
    NEXT_DAY,
    SAO_PAULO,
    at,
    report,
    shift,
    wall,
)

pytestmark = pytest.mark.unit


@dataclass(frozen=True)
class Row:
    """Uma linha esperada. `~` marca a borda inferida."""

    status: str
    minutes: int | None
    entry: str | None = None
    leaving: str | None = None
    late: int | None = None
    early: int | None = None


def _seen(row: ShiftAttendance) -> Row:
    def clock(edge_at: datetime, inferred: bool) -> str:
        nextday = "+" if edge_at.date() > DAY else ""
        return f"{'~' if inferred else ''}{nextday}{edge_at:%H:%M}"

    return Row(
        status=row.status.value,
        minutes=row.worked_minutes,
        entry=clock(row.actual_in.at, row.actual_in.inferred) if row.actual_in else None,
        leaving=clock(row.actual_out.at, row.actual_out.inferred) if row.actual_out else None,
        late=row.late_minutes,
        early=row.early_leave_minutes,
    )


def _minutes(hours: float) -> int:
    return int(hours * 60)


_EVENING = (shift("16:00", "+00:00", break_minutes=60),)
_SPLIT = (shift("11:00", "15:00"), shift("18:00", "23:00"))
_ADJACENT = (shift("11:00", "15:00"), shift("15:00", "19:00"))
_ABSENT = Row("absent", 0)


@pytest.mark.parametrize(
    ("shifts", "punches", "expected"),
    [
        pytest.param(
            _EVENING,
            "15:56 20:00 21:00 +00:03",
            [Row("on_time", 427, "15:56", "+00:03", 0, 0)],
            id="1",
        ),
        pytest.param(
            _EVENING, "16:04 +00:00", [Row("on_time", 416, "16:04", "+00:00", 4, 0)], id="2"
        ),
        pytest.param(_EVENING, "16:20 23:30", [Row("late", 370, "16:20", "23:30", 20, 30)], id="3"),
        pytest.param(_EVENING, "15:58", [Row("incomplete", None, "15:58")], id="4"),
        pytest.param(_EVENING, "+00:02", [Row("incomplete", None, None, "+00:02")], id="5"),
        pytest.param(
            _EVENING, "15:58 20:00 +00:02", [Row("incomplete", None, "15:58", "+00:02")], id="6"
        ),
        pytest.param(
            _EVENING,
            "15:58 16:00 +00:02",
            [Row("on_time", 424, "15:58", "+00:02", 0, 0)],
            id="7",
        ),
        pytest.param(_EVENING, "", [_ABSENT], id="8"),
        pytest.param(_EVENING, "10:00 14:00", [_ABSENT], id="10"),
        pytest.param(
            _SPLIT,
            "11:00 15:02 17:58 23:00",
            [
                Row("on_time", 242, "11:00", "15:02", 0, 0),
                Row("on_time", 302, "17:58", "23:00", 0, 0),
            ],
            id="11",
        ),
        pytest.param(
            _SPLIT,
            "11:00 17:58 23:00",
            [Row("incomplete", None, "11:00"), Row("on_time", 302, "17:58", "23:00", 0, 0)],
            id="12",
        ),
        pytest.param(
            _SPLIT,
            "11:00 23:00",
            [
                Row("on_time", 330, "11:00", "~16:30", 0, 0),
                Row("on_time", 390, "~16:30", "23:00", 0, 0),
            ],
            id="13",
        ),
        pytest.param(
            _SPLIT, "11:00 15:00", [Row("on_time", 240, "11:00", "15:00", 0, 0), _ABSENT], id="14"
        ),
        pytest.param(
            _SPLIT,
            "11:00 18:00",
            [Row("incomplete", None, "11:00"), Row("incomplete", None, "18:00")],
            id="15",
        ),
        pytest.param(
            _ADJACENT,
            "11:03 19:00",
            [
                Row("on_time", 237, "11:03", "~15:00", 3, 0),
                Row("on_time", 240, "~15:00", "19:00", 0, 0),
            ],
            id="16",
        ),
        pytest.param(
            _ADJACENT,
            "11:00 14:00",
            [Row("early_leave", 180, "11:00", "14:00", 0, 60), _ABSENT],
            id="17",
        ),
        pytest.param(
            _ADJACENT,
            "11:00 14:50 15:20 19:00",
            [
                Row("on_time", 230, "11:00", "14:50", 0, 0),
                Row("on_time", 220, "15:20", "19:00", 0, 0),
            ],
            id="18",
        ),
        pytest.param(
            _ADJACENT,
            "11:00 14:58 15:01 19:00",
            [
                Row("on_time", 238, "11:00", "14:58", 0, 0),
                Row("on_time", 239, "15:01", "19:00", 0, 0),
            ],
            id="19",
        ),
        pytest.param(
            _ADJACENT,
            "11:00 15:03",
            [Row("on_time", 243, "11:00", "15:03", 0, 0), _ABSENT],
            id="22",
        ),
        pytest.param(
            _ADJACENT,
            "14:57 19:00",
            [_ABSENT, Row("on_time", 243, "14:57", "19:00", 0, 0)],
            id="23",
        ),
    ],
)
def test_exemplos_de_um_dia(
    shifts: tuple[PlannedShift, ...], punches: str, expected: list[Row]
) -> None:
    result = report(shifts, [at(punch) for punch in punches.split()])

    assert [_seen(row) for row in result.shifts] == expected


def test_exemplo_9_turno_em_andamento_fica_pendente() -> None:
    result = report(_EVENING, [at("15:58")], covered_until=at("22:00"))

    assert [_seen(row) for row in result.shifts] == [Row("pending", None, "15:58")]


def test_exemplo_10_o_trabalho_antes_do_turno_e_fora_de_escala() -> None:
    (extra,) = report(_EVENING, [at("10:00"), at("14:00")]).unscheduled

    assert (extra.status, extra.operational_day) == ("unscheduled", DAY)
    assert (extra.first_in, extra.last_out) == (wall("10:00"), wall("14:00"))
    assert extra.worked_minutes == _minutes(4)


_NIGHT_THEN_MORNING = (shift("22:00", "+06:00"), shift("06:00", "14:00", day=NEXT_DAY))


@pytest.mark.parametrize(
    ("punches", "expected"),
    [
        pytest.param(
            "22:00 +14:00",
            [
                Row("on_time", 480, "22:00", "~+06:00", 0, 0),
                Row("on_time", 480, "~+06:00", "+14:00", 0, 0),
            ],
            id="20",
        ),
        pytest.param(
            "22:00 +06:00", [Row("on_time", 480, "22:00", "+06:00", 0, 0), _ABSENT], id="21"
        ),
    ],
)
def test_exemplos_de_dias_encostados(punches: str, expected: list[Row]) -> None:
    result = report(
        _NIGHT_THEN_MORNING, [at(punch) for punch in punches.split()], last_day=NEXT_DAY
    )

    assert [_seen(row) for row in result.shifts] == expected
    assert [row.shift.operational_day for row in result.shifts] == [DAY, NEXT_DAY]


def test_exemplo_sem_turno_e_uma_linha_so_com_a_soma() -> None:
    result = report((), [at("18:00"), at("20:00"), at("20:30"), at("23:00")])

    assert result.shifts == ()
    (extra,) = result.unscheduled
    assert (extra.first_in, extra.last_out) == (wall("18:00"), wall("23:00"))
    assert extra.worked_minutes == _minutes(4.5)


@pytest.mark.parametrize(
    ("last_end", "first_start", "expected"),
    [
        (None, None, "+05:00"),
        ("+02:00", "16:00", "+05:00"),
        ("+04:00", "16:00", "+07:00"),
        ("23:00", "06:00", "+03:00"),
        ("+02:00", "06:00", "+04:00"),
        ("+06:00", None, "+09:00"),
    ],
)
def test_fronteira_entre_dois_dias(
    last_end: str | None, first_start: str | None, expected: str
) -> None:
    spans = {}
    if last_end is not None:
        spans[DAY] = [ShiftSpan.of(shift("18:00", last_end), SAO_PAULO)]
    if first_start is not None:
        spans[NEXT_DAY] = [ShiftSpan.of(shift(first_start, "23:30", day=NEXT_DAY), SAO_PAULO)]

    first, second = windows(DAY, NEXT_DAY, spans, CUTOFFS, SAO_PAULO)

    assert first.end == second.start == at(expected)
