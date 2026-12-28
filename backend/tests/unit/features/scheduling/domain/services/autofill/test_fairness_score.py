"""Pontos de turno ruim e taxa por semana trabalhada (ADR 5.1.0001 §4)."""

from datetime import datetime
from fractions import Fraction

import pytest

from restaurant_hub.features.scheduling.domain.entities.schedule import Schedule
from restaurant_hub.features.scheduling.domain.services.autofill.fairness_score import (
    HISTORY_WEEKS,
    BurdenLedger,
    burden_points,
)
from restaurant_hub.features.scheduling.domain.value_objects.day_part import DayPartMap
from restaurant_hub.features.scheduling.domain.value_objects.identifiers import EmployeeId
from restaurant_hub.features.scheduling.domain.value_objects.operational_calendar import (
    OperationalCalendar,
)
from restaurant_hub.features.scheduling.domain.value_objects.time_range import TimeRange
from tests.unit.features.scheduling.domain.services.validation.scenario import Turno, em, escala

pytestmark = pytest.mark.unit

_PERIODOS = DayPartMap.default()
_ANA = EmployeeId("ana")
_SEXTA, _SABADO, _DOMINGO = 4, 5, 6


def _semana(semanas: int, *dias: int, quem: str = "ana") -> Schedule:
    base = -7 * semanas
    return escala(
        [Turno(quem, em(base + dia, 10), em(base + dia, 16)) for dia in dias],
        schedule_id=f"h{semanas}-{quem}",
        first_day=em(base, 0).date(),
    )


@pytest.mark.parametrize(
    ("start", "end", "pontos"),
    [
        (em(_SEXTA, 10), em(_SEXTA, 16), 0),
        (em(_SEXTA, 18), em(_SABADO, 0), 0),
        (em(_SEXTA, 18), em(_SABADO, 2), 1),
        (em(_SABADO, 10), em(_SABADO, 16), 1),
        (em(_DOMINGO, 10), em(_DOMINGO, 16), 1),
        (em(_SABADO, 18), em(_DOMINGO, 2), 2),
        (em(7, 10), em(7, 16), 0),
        # Começa no sábado civil antes do corte: o dia operacional ainda é sexta.
        (em(_SABADO, 1), em(_SABADO, 4), 1),
    ],
)
def test_pontos_do_turno(start: datetime, end: datetime, pontos: int) -> None:
    dia = OperationalCalendar.default().operational_day_of(start)

    assert burden_points(dia, TimeRange(start, end), _PERIODOS) == pontos


def test_taxa_e_por_semana_trabalhada_contando_a_em_curso() -> None:
    historico = (_semana(1, _SABADO, _DOMINGO), _semana(2, 1), _semana(3, 1, quem="bia"))

    livro = BurdenLedger(_semana(0, 1), historico, _PERIODOS)

    assert livro.rate(_ANA) == Fraction(2, 3)
    assert livro.rate(EmployeeId("bia")) == 0
    assert livro.rate(EmployeeId("nova")) == 0


def test_a_semana_em_curso_soma_pontos_sem_somar_divisor() -> None:
    livro = BurdenLedger(_semana(0, _SABADO), (_semana(1, 1),), _PERIODOS)
    livro.add(_ANA, 2)

    assert livro.rate(_ANA) == Fraction(3, 2)


@pytest.mark.parametrize(
    ("semanas", "taxa"), [(HISTORY_WEEKS, Fraction(1, 2)), (HISTORY_WEEKS + 1, Fraction(0))]
)
def test_so_a_janela_conta(semanas: int, taxa: Fraction) -> None:
    livro = BurdenLedger(_semana(0), (_semana(semanas, _SABADO),), _PERIODOS)

    assert livro.rate(_ANA) == taxa
