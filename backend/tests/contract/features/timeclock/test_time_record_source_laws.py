"""Leis L-TR1 a L-TR6 de `TimeRecordSource` (Stage 7.3, ADR 7.1.0001), no fake e no RHiD."""

from dataclasses import replace

import pytest

from restaurant_hub.features.timeclock.application.errors import (
    TimeRecordSourceCredentialsRefusedError,
    TimeRecordSourceNotConfiguredError,
    TimeRecordSourceUnavailableError,
)
from restaurant_hub.features.timeclock.application.ports.out.time_record_source import (
    LineIssueReason,
    RawTimeRecord,
)
from tests.contract.features.timeclock.conftest import ClockWorld

pytestmark = pytest.mark.contract

_WHOLE = 100
_SMALLEST_THAT_ADVANCES = 3
_LAST = 6


def _minutes(records: tuple[RawTimeRecord, ...]) -> list[tuple[int, str]]:
    return [(r.sequence, r.punched_at.isoformat(timespec="minutes")) for r in records]


def test_do_comeco_vem_tudo_em_ordem_de_sequencia(world: ClockWorld) -> None:
    batch = world.open_source(_WHOLE).fetch_after(world.source, None)

    # A 5 é marcação atrasada: fica na ordem do NSR, não na do horário.
    assert _minutes(batch.records) == [
        (2, "2026-12-20T15:58-03:00"),
        (3, "2026-12-20T18:00-03:00"),
        (5, "2026-12-19T23:00-03:00"),
        (6, "2026-12-21T00:02-03:00"),
    ]
    assert batch.last_sequence == _LAST
    assert batch.has_more is False


def test_o_cursor_e_exclusivo_e_reler_devolve_o_mesmo(world: ClockWorld) -> None:
    source = world.open_source(_WHOLE)

    batch = source.fetch_after(world.source, 3)

    assert [r.sequence for r in batch.records] == [5, 6]
    assert source.fetch_after(world.source, 3) == batch


def test_sem_nada_novo_o_cursor_fica_onde_estava(world: ClockWorld) -> None:
    batch = world.open_source(_WHOLE).fetch_after(world.source, _LAST)

    assert batch.records == ()
    assert batch.last_sequence == _LAST
    assert batch.has_more is False


def test_retomar_pelo_cursor_nao_perde_nem_repete(world: ClockWorld) -> None:
    source = world.open_source(_SMALLEST_THAT_ADVANCES)
    collected: list[RawTimeRecord] = []
    cursor, more, pages = None, True, 0
    while more:
        batch = source.fetch_after(world.source, cursor)
        collected += batch.records
        cursor, more, pages = batch.last_sequence, batch.has_more, pages + 1

    assert pages > 1
    assert [r.sequence for r in collected] == [2, 3, 5, 6]
    assert tuple(collected) == world.open_source(_WHOLE).fetch_after(world.source, None).records


def test_a_linha_estragada_e_relatada_e_nao_derruba_o_lote(world: ClockWorld) -> None:
    batch = world.open_source(_WHOLE).fetch_after(world.source, None)

    assert [(i.reason, i.sequence) for i in batch.issues] == [
        (LineIssueReason.CHECKSUM_MISMATCH, 4)
    ]
    assert [r.sequence for r in batch.records] == [2, 3, 5, 6]


def test_a_cobertura_so_vem_na_ultima_pagina(world: ClockWorld) -> None:
    first = world.open_source(_SMALLEST_THAT_ADVANCES).fetch_after(world.source, None)
    whole = world.open_source(_WHOLE).fetch_after(world.source, None)

    assert first.has_more is True
    assert first.covered_until is None
    assert whole.covered_until is not None
    assert whole.covered_until.isoformat() == "2026-12-28T12:00:00-03:00"


def test_a_fonte_de_outro_restaurante_e_recusada(world: ClockWorld) -> None:
    source = world.open_source(_WHOLE)
    foreign = replace(world.source, tenant_id="tenant-b")

    with pytest.raises(TimeRecordSourceNotConfiguredError):
        source.fetch_after(foreign, None)
    with pytest.raises(TimeRecordSourceNotConfiguredError):
        source.list_people(foreign)


def test_a_pessoa_da_lista_e_a_mesma_das_marcacoes(world: ClockWorld) -> None:
    source = world.open_source(_WHOLE)

    people = {p.name: p for p in source.list_people(world.source)}
    refs = {r.sequence: r.person_ref for r in source.fetch_after(world.source, None).records}

    assert refs[2] == refs[5] == people["Ana"].person_ref
    assert refs[3] == refs[6] == people["Bruno"].person_ref
    assert refs[2] != refs[3]
    assert people["Ana"].registration == "0001"


def test_pessoa_sem_documento_aparece_sem_codigo(world: ClockWorld) -> None:
    people = {p.name: p for p in world.open_source(_WHOLE).list_people(world.source)}

    assert people["Sem Documento"].person_ref is None


def test_credencial_recusada_e_fonte_fora_do_ar_sao_erros_diferentes(world: ClockWorld) -> None:
    with pytest.raises(TimeRecordSourceCredentialsRefusedError):
        world.open_source(_WHOLE).fetch_after(world.refused, None)
    with pytest.raises(TimeRecordSourceUnavailableError):
        world.unavailable.fetch_after(world.source, None)
