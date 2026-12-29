"""Sincronizar: cursor, repetição, cobertura, linha com problema e prazo de guarda."""

import logging
from datetime import timedelta

import pytest

from restaurant_hub.features.timeclock.application.dtos.commands import SyncTimeRecordsCommand
from restaurant_hub.features.timeclock.application.dtos.results import LineIssueResult, SyncResult
from restaurant_hub.features.timeclock.application.errors import (
    ClockSourceUnitMismatchError,
    TimeRecordSourceNotConfiguredError,
    TimeRecordSourceUnavailableError,
    UnitTimezoneUnavailableError,
)
from restaurant_hub.features.timeclock.application.ports.out.access_guard import (
    PERMISSION_MANAGE_ATTENDANCE,
)
from restaurant_hub.features.timeclock.application.ports.out.time_record_source import (
    ClockSourceRef,
    LineIssue,
    LineIssueReason,
    RawTimeRecord,
)
from restaurant_hub.features.timeclock.application.use_cases.sync_time_records import RETENTION
from restaurant_hub.features.timeclock.domain.value_objects.identifiers import ClockSourceId, UnitId
from tests.fakes.features.timeclock.in_memory_time_record_source import InMemoryTimeRecordSource
from tests.unit.features.timeclock.application.support import (
    CLOCK,
    NOW,
    REF_ANA,
    REF_BRUNO,
    SAO_PAULO,
    T1,
    U1,
    U2,
    World,
    at,
    punch,
)

pytestmark = pytest.mark.unit

_FAR = timedelta(days=36500)


def _sync(world: World, unit: UnitId = U1, source: str = CLOCK) -> SyncResult:
    result = world.use_cases()["sync_time_records"].execute(
        SyncTimeRecordsCommand(world.actor, T1, unit, ClockSourceId(source))
    )
    assert isinstance(result, SyncResult)
    return result


def _stored(world: World) -> list[int]:
    return [r.sequence for r in world.records.list_punches(T1, U1, NOW - _FAR, NOW + _FAR)]


def test_sincronizar_duas_vezes_nao_duplica(world: World) -> None:
    world.fill(punch(2, "2026-12-21T15:58"), punch(3, "2026-12-22T00:02"))

    first, again = _sync(world), _sync(world)

    assert first == SyncResult(CLOCK, 2, 0, (), False, NOW, NOW)
    assert again.imported == again.conflicts == 0
    assert _stored(world) == [2, 3]


def test_continua_do_cursor_uma_pagina_por_chamada(world: World) -> None:
    world.source = InMemoryTimeRecordSource(page_size=1)
    world.fill(punch(1, "2026-12-21T15:58"), punch(2, "2026-12-22T00:02"))

    first = _sync(world)
    assert (first.imported, first.has_more, first.covered_until) == (1, True, None)
    assert _stored(world) == [1]

    second = _sync(world)
    assert (second.imported, second.has_more, second.covered_until) == (1, False, NOW)
    assert _stored(world) == [1, 2]


def test_a_marcacao_atrasada_entra_pelo_numero_e_nao_pela_data(world: World) -> None:
    world.fill(punch(5, "2026-12-22T00:02"))
    _sync(world)
    world.fill(punch(5, "2026-12-22T00:02"), punch(6, "2026-12-20T15:58"))

    assert _sync(world).imported == 1
    assert _stored(world) == [6, 5]


def test_a_linha_malformada_sai_em_issues_e_nao_derruba_o_lote(world: World) -> None:
    world.fill(
        punch(1, "2026-12-21T15:58"),
        LineIssue(LineIssueReason.MALFORMED, line_number=3, sequence=2),
        punch(3, "2026-12-22T00:02"),
    )

    result = _sync(world)

    assert result.issues == (LineIssueResult("malformed", 3, 2),)
    assert result.imported == len(_stored(world))
    assert _stored(world) == [1, 3]


def test_cobertura_desconhecida_nao_apaga_a_conhecida(world: World) -> None:
    world.fill(punch(1, "2026-12-21T15:58"), covered_until=None)
    assert _sync(world).covered_until is None

    world.fill(punch(1, "2026-12-21T15:58"), covered_until=at("2026-12-22T09:00"))
    assert _sync(world).covered_until == at("2026-12-22T09:00")

    world.fill(punch(1, "2026-12-21T15:58"), covered_until=None)
    assert _sync(world).covered_until == at("2026-12-22T09:00")


def test_o_que_passou_do_prazo_de_guarda_nao_entra_mas_o_cursor_passa(world: World) -> None:
    edge = NOW - RETENTION
    world.fill(
        RawTimeRecord(1, edge - timedelta(minutes=1), REF_ANA),
        RawTimeRecord(2, edge, REF_ANA),
    )

    assert _sync(world).imported == 1
    assert _stored(world) == [2]
    assert _sync(world).imported == 0
    assert timedelta(days=5 * 365 + 1) <= RETENTION <= timedelta(days=5 * 365 + 2)


def test_conteudo_diferente_com_o_mesmo_numero_vale_o_guardado_e_vai_ao_log_sem_pessoa(
    world: World, caplog: pytest.LogCaptureFixture
) -> None:
    world.fill(punch(1, "2026-12-21T15:58"))
    _sync(world)
    # Uma fonte relida do começo: o cursor guardado é o mesmo, então o fake o ignora.
    world.fill(punch(1, "2026-12-21T17:00", REF_BRUNO))
    world.source.fetch_after = lambda ref, after: InMemoryTimeRecordSource.fetch_after(  # type: ignore[method-assign, assignment]
        world.source, ref, None
    )

    with caplog.at_level(logging.DEBUG):
        result = _sync(world)

    assert (result.imported, result.conflicts) == (0, 1)
    assert world.records.list_person_refs(T1, U1) == {REF_ANA}
    assert "1 marcações divergem" in caplog.text
    assert REF_ANA not in caplog.text and REF_BRUNO not in caplog.text


def test_so_o_relogio_desta_unidade(world: World) -> None:
    world.guard.grant(PERMISSION_MANAGE_ATTENDANCE, tenant_id=T1, unit_id=U2)
    world.timezones.zones[(T1, U2)] = SAO_PAULO

    with pytest.raises(TimeRecordSourceNotConfiguredError):
        _sync(world, unit=U2)
    with pytest.raises(TimeRecordSourceNotConfiguredError):
        _sync(world, source="clock-9")


def test_relogio_que_mudou_de_unidade_na_configuracao_e_recusado(world: World) -> None:
    world.fill(punch(1, "2026-12-21T15:58"))
    _sync(world)
    world.guard.grant(PERMISSION_MANAGE_ATTENDANCE, tenant_id=T1, unit_id=U2)
    world.timezones.zones[(T1, U2)] = SAO_PAULO
    world.catalog.remove_source(CLOCK)
    world.catalog.add_source(T1, U2, CLOCK, "Entrada")

    with pytest.raises(ClockSourceUnitMismatchError):
        _sync(world, unit=U2)
    assert _stored(world) == [1]


def test_fonte_fora_do_ar_nao_grava_nada(world: World) -> None:
    error = TimeRecordSourceUnavailableError("fora do ar")
    world.source.fail_with(ClockSourceRef(T1, CLOCK, SAO_PAULO), error)

    with pytest.raises(TimeRecordSourceUnavailableError) as excinfo:
        _sync(world)

    assert excinfo.value is error
    assert world.records.list_sources(T1, U1) == ()


@pytest.mark.parametrize("zone", [None, "America/Lugar_Nenhum", "../etc"])
def test_sem_fuso_nao_le_o_relogio(world: World, zone: str | None) -> None:
    if zone is None:
        world.timezones.zones.clear()
    else:
        world.timezones.zones[(T1, U1)] = zone

    with pytest.raises(UnitTimezoneUnavailableError):
        _sync(world)
