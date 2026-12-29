"""L-RR1 a L-RR7, contra o fake e o Postgres."""

import pytest

from restaurant_hub.features.timeclock.application.errors import ClockSourceUnitMismatchError
from restaurant_hub.features.timeclock.application.ports.out.time_record_repository import (
    ImportOutcome,
    TimeRecordRepository,
)
from restaurant_hub.features.timeclock.domain.value_objects.identifiers import TenantId, UnitId
from tests.contract.features.timeclock.repositories.support import (
    T1,
    T2,
    U1,
    U2,
    after,
    batch,
    source,
)

pytestmark = pytest.mark.contract


def _sequences(
    records: TimeRecordRepository, tenant: TenantId = T1, unit: UnitId = U1
) -> list[int]:
    found = records.list_punches(tenant, unit, after(-10_000), after(10_000))
    return [record.sequence for record in found]


def test_l_rr1_reimportar_nao_duplica(records: TimeRecordRepository) -> None:
    lot = batch(source(last=2), (1, 0, "a"), (2, 1, "b"))

    first, again = records.import_records(lot), records.import_records(lot)

    assert first == ImportOutcome(source(last=2), imported=2, conflicts=0)
    assert (again.imported, again.conflicts) == (0, 0)
    assert _sequences(records) == [1, 2]


def test_l_rr1_o_lote_que_se_sobrepoe_guarda_so_o_novo(records: TimeRecordRepository) -> None:
    records.import_records(batch(source(last=3), (1, 0, "a"), (3, 1, "a")))

    outcome = records.import_records(
        batch(source(last=4), (1, 0, "a"), (2, 5, "a"), (3, 1, "a"), (4, 6, "a"))
    )

    assert (outcome.imported, outcome.conflicts) == (2, 0)
    assert _sequences(records) == [1, 3, 2, 4]


def test_l_rr2_conteudo_diferente_nao_substitui_e_e_contado(records: TimeRecordRepository) -> None:
    lot = batch(source(last=3), (1, 0, "a"), (2, 1, "a"), (3, 2, "a"))
    records.import_records(lot)

    outcome = records.import_records(
        batch(source(last=3), (1, 9, "a"), (2, 1, "outra"), (3, 2, "a"))
    )

    assert (outcome.imported, outcome.conflicts) == (0, 2)
    assert records.list_punches(T1, U1, after(0), after(60)) == lot.records


def test_l_rr4_nada_recua_e_o_desconhecido_nao_apaga(records: TimeRecordRepository) -> None:
    records.import_records(batch(source(last=5, covered=after(50), synced=after(60))))

    for older in (
        source(last=None, covered=None, synced=after(70)),
        source(last=4, covered=after(40), synced=after(70)),
    ):
        stored = source(last=5, covered=after(50), synced=after(70))
        assert records.import_records(batch(older)).source == stored
        assert records.list_sources(T1, U1) == (stored,)

    ahead = source(last=6, covered=after(80), synced=after(90))
    assert records.import_records(batch(ahead)).source == ahead


def test_l_rr4_a_cobertura_nasce_desconhecida(records: TimeRecordRepository) -> None:
    records.import_records(batch(source()))

    assert records.list_sources(T1, U1) == (source(last=None, covered=None),)


def test_l_rr5_a_fonte_de_outra_unidade_e_recusada_sem_gravar(
    records: TimeRecordRepository,
) -> None:
    records.import_records(batch(source(last=1), (1, 0, "a")))

    with pytest.raises(ClockSourceUnitMismatchError):
        records.import_records(batch(source(unit=U2, last=2, covered=after(9)), (2, 1, "a")))

    assert records.list_sources(T1, U1) == (source(last=1),)
    assert records.list_sources(T1, U2) == ()
    assert _sequences(records) == [1]


def test_l_rr6_a_unidade_soma_as_suas_fontes_e_so_elas(records: TimeRecordRepository) -> None:
    records.import_records(batch(source("clock-1", last=1), (1, 3, "a")))
    records.import_records(batch(source("clock-2", last=1), (2, 1, "b")))
    records.import_records(batch(source("clock-3", unit=U2, last=1), (3, 0, "c")))
    # O mesmo identificador de fonte em outro restaurante é outra fonte.
    records.import_records(batch(source("clock-1", tenant=T2, last=1), (4, 0, "d")))

    assert _sequences(records) == [2, 1]
    assert _sequences(records, unit=U2) == [3]
    assert _sequences(records, tenant=T2) == [4]
    assert records.list_person_refs(T1, U1) == {"a", "b"}
    assert records.list_person_refs(T2, U1) == {"d"}
    assert [s.source_id for s in records.list_sources(T1, U1)] == ["clock-1", "clock-2"]


def test_l_rr7_o_recorte_inclui_o_inicio_e_exclui_o_fim(records: TimeRecordRepository) -> None:
    records.import_records(
        batch(source(last=4), (1, 30, "a"), (2, 10, "a"), (3, 9, "a"), (4, 20, "a"))
    )

    found = records.list_punches(T1, U1, after(10), after(30))

    assert [(record.sequence, record.punched_at) for record in found] == [
        (2, after(10)),
        (4, after(20)),
    ]
