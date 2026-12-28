"""Mapa período nomeado → horas (ADR 5.1.0001 §5; doc §3.2)."""

import dataclasses
from datetime import UTC, datetime, time

import pytest

from restaurant_hub.features.scheduling.domain.exceptions.errors import (
    InvalidEvaluationInputError,
)
from restaurant_hub.features.scheduling.domain.value_objects.day_part import (
    DayPart,
    DayPartMap,
)
from restaurant_hub.features.scheduling.domain.value_objects.time_range import TimeRange
from restaurant_hub.features.staff.domain.value_objects.shift_preference import (
    DayPeriod as StaffDayPeriod,
)

pytestmark = pytest.mark.unit

_MAPA = DayPartMap.default()


def _faixa(inicio: tuple[int, int], fim: tuple[int, int]) -> TimeRange:
    """`(dia do mês, hora)` de outubro de 2026."""
    return TimeRange(datetime(2026, 10, *inicio), datetime(2026, 10, *fim))


def test_os_periodos_sao_os_mesmos_de_staff() -> None:
    assert {p.value for p in DayPart} == {p.value for p in StaffDayPeriod}


@pytest.mark.parametrize(
    ("faixa", "minutos"),
    [
        (_faixa((1, 8), (1, 11)), {DayPart.MORNING: 180}),
        (_faixa((1, 11), (1, 15)), {DayPart.MORNING: 60, DayPart.AFTERNOON: 180}),
        # O exemplo do glossário: termina exatamente onde a madrugada começa.
        (_faixa((1, 16), (2, 0)), {DayPart.AFTERNOON: 120, DayPart.NIGHT: 360}),
        (_faixa((1, 18), (2, 2)), {DayPart.NIGHT: 360, DayPart.OVERNIGHT: 120}),
        (_faixa((1, 1), (1, 7)), {DayPart.OVERNIGHT: 300, DayPart.MORNING: 60}),
    ],
)
def test_minutos_da_faixa_por_periodo(faixa: TimeRange, minutos: dict[DayPart, int]) -> None:
    assert _MAPA.minutes_by_part(faixa) == minutos


def test_faixa_de_24h_soma_os_quatro_periodos_sem_contar_nada_duas_vezes() -> None:
    minutos = _MAPA.minutes_by_part(_faixa((1, 9), (2, 9)))

    assert minutos == dict.fromkeys(DayPart, 360)


def test_mapa_com_madrugada_depois_da_meia_noite_estende_a_noite() -> None:
    mapa = dataclasses.replace(_MAPA, overnight_start=time(2))

    assert mapa.minutes_by_part(_faixa((1, 20), (2, 3))) == {
        DayPart.NIGHT: 360,
        DayPart.OVERNIGHT: 60,
    }


@pytest.mark.parametrize(
    ("faixa", "periodo"),
    [
        (_faixa((1, 16), (2, 0)), DayPart.NIGHT),
        (_faixa((1, 11), (1, 15)), DayPart.AFTERNOON),
        (_faixa((1, 8), (1, 14)), DayPart.MORNING),
        # Empate: vale o período que a faixa toca primeiro, não a ordem do enum.
        (_faixa((1, 10), (1, 14)), DayPart.MORNING),
        (_faixa((1, 22), (2, 2)), DayPart.NIGHT),
        (_faixa((1, 4), (1, 8)), DayPart.OVERNIGHT),
    ],
)
def test_periodo_dominante(faixa: TimeRange, periodo: DayPart) -> None:
    assert _MAPA.dominant_part(faixa) is periodo


@pytest.mark.parametrize(
    "campos",
    [
        {"morning_start": time(12)},
        {"night_start": time(11)},
        {"overnight_start": time(23)},
        {"morning_start": time(6, 0, 1)},
        {"morning_start": time(6, 0, 0, 1)},
        {"morning_start": time(6, tzinfo=UTC)},
    ],
)
def test_mapa_malformado_e_recusado(campos: dict[str, time]) -> None:
    with pytest.raises(InvalidEvaluationInputError):
        dataclasses.replace(_MAPA, **campos)
