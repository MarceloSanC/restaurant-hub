"""O previsto contra o realizado: o que se lê, o que se afirma e o que fica como "não se sabe".

As regras da conta estão nos testes do domínio; aqui, o que o use case monta em volta dela.
"""

from collections.abc import Iterator
from dataclasses import replace
from datetime import date, datetime, time, timedelta

import pytest

from restaurant_hub.features.timeclock.application.dtos.commands import SyncTimeRecordsCommand
from restaurant_hub.features.timeclock.application.dtos.queries import GetAttendanceQuery
from restaurant_hub.features.timeclock.application.dtos.results import (
    AttendanceEdgeResult,
    AttendanceResult,
    AttendanceRowResult,
    ClockSourceResult,
    PlannedResult,
    ToleranceResult,
    UnidentifiedResult,
)
from restaurant_hub.features.timeclock.application.errors import (
    InvalidAttendanceRequestError,
    UnitTimezoneUnavailableError,
)
from restaurant_hub.features.timeclock.application.ports.out.schedule_read_port import (
    PlannedPeriod,
)
from restaurant_hub.features.timeclock.application.ports.out.time_record_repository import (
    StoredClockSource,
)
from restaurant_hub.features.timeclock.application.use_cases.get_attendance import MAX_DAYS
from restaurant_hub.features.timeclock.domain.entities.clock_person_link import ClockPersonLink
from restaurant_hub.features.timeclock.domain.entities.time_record import TimeRecord
from restaurant_hub.features.timeclock.domain.value_objects.identifiers import (
    ClockSourceId,
    EmployeeId,
    PersonRef,
    TenantId,
    UnitId,
)
from restaurant_hub.features.timeclock.domain.value_objects.planned_shift import PlannedShift
from restaurant_hub.features.timeclock.domain.value_objects.tolerance_config import (
    ToleranceConfig,
)
from tests.fakes.features.timeclock.in_memory_time_record_repository import (
    InMemoryTimeRecordRepository,
)
from tests.unit.features.timeclock.application.support import (
    ANA,
    BRUNO,
    CLOCK,
    MONDAY,
    NOW,
    REF_ANA,
    REF_BRUNO,
    T1,
    U1,
    U2,
    World,
    at,
    punch,
    shift,
)

pytestmark = pytest.mark.unit

_ONE_DAY = timedelta(days=1)


def _sync(world: World, source: str = CLOCK) -> None:
    world.use_cases()["sync_time_records"].execute(
        SyncTimeRecordsCommand(world.actor, T1, U1, ClockSourceId(source))
    )


def _link(world: World, employee: EmployeeId = ANA, ref: PersonRef = REF_ANA) -> None:
    world.links.add(ClockPersonLink(T1, U1, ref, employee))


def _report(world: World, first: date = MONDAY, last: date = MONDAY) -> AttendanceResult:
    result = world.use_cases()["get_attendance"].execute(
        GetAttendanceQuery(world.actor, T1, U1, first, last)
    )
    assert isinstance(result, AttendanceResult)
    return result


def _statuses(result: AttendanceResult) -> list[tuple[str, str]]:
    return [(row.employee_id, row.status) for row in result.rows]


def test_o_relatorio_inteiro_de_quem_chegou_atrasado(world: World) -> None:
    world.fill(punch(1, "2026-12-21T16:20"), punch(2, "2026-12-22T00:03"))
    _sync(world)
    _link(world)

    assert _report(world) == AttendanceResult(
        rows=(
            AttendanceRowResult(
                employee_id=ANA,
                display_name="Ana",
                linked=True,
                operational_day=MONDAY,
                status="late",
                planned=PlannedResult(
                    "a1", "cook", datetime(2026, 12, 21, 16), datetime(2026, 12, 22), 480
                ),
                actual_in=AttendanceEdgeResult(datetime(2026, 12, 21, 16, 20), inferred=False),
                actual_out=AttendanceEdgeResult(datetime(2026, 12, 22, 0, 3), inferred=False),
                worked_minutes=463,
                late_minutes=20,
                early_leave_minutes=0,
            ),
        ),
        unidentified=UnidentifiedResult(0, 0),
        sources=(ClockSourceResult(CLOCK, "Entrada", NOW, NOW),),
        covered_until=NOW,
        tolerances=ToleranceResult(5, 5),
    )


# --- cobertura: falta só com certeza ----------------------------------------------------------


def test_com_cobertura_quem_nao_marcou_faltou(world: World) -> None:
    _sync(world)
    _link(world)

    assert _statuses(_report(world)) == [(ANA, "absent")]


def test_sincronizar_no_meio_da_leitura_nao_inventa_falta(world: World) -> None:
    """A cobertura que se lê nunca pode ser mais nova do que as marcações lidas."""
    world.fill(covered_until=at("2026-12-21T12:00"))
    _sync(world)
    _link(world)
    world.fill(punch(1, "2026-12-21T16:00"), punch(2, "2026-12-22T00:00"))
    world.records = _SyncsBetweenReads(world)

    assert _statuses(_report(world)) == [(ANA, "pending")]


class _SyncsBetweenReads(InMemoryTimeRecordRepository):
    """Entre a primeira leitura do relatório e a seguinte, uma sincronização inteira comita."""

    def __init__(self, world: World) -> None:
        self.__dict__.update(vars(world.records))
        self._world = world
        self._synced = False

    def list_sources(self, tenant_id: TenantId, unit_id: UnitId) -> tuple[StoredClockSource, ...]:
        return self._then_sync(super().list_sources(tenant_id, unit_id))

    def list_punches(
        self, tenant_id: TenantId, unit_id: UnitId, start: datetime, end: datetime
    ) -> tuple[TimeRecord, ...]:
        return self._then_sync(super().list_punches(tenant_id, unit_id, start, end))

    def _of_unit(self, tenant_id: TenantId, unit_id: UnitId) -> list[TimeRecord]:
        return [r for r in self._records.values() if (r.tenant_id, unit_id) == (tenant_id, U1)]

    def _then_sync[T](self, read: T) -> T:
        if not self._synced:
            self._synced = True
            _sync(self._world)
        return read


def test_cobertura_nula_e_nao_se_sabe_e_nao_vira_falta(world: World) -> None:
    world.fill(punch(1, "2026-12-20T10:00"), covered_until=None)
    _sync(world)
    _link(world)

    result = _report(world)

    assert _statuses(result) == [(ANA, "pending")]
    assert result.covered_until is None
    assert result.rows[0].worked_minutes is None


def test_unidade_nunca_sincronizada_so_tem_pending(world: World) -> None:
    _link(world)

    result = _report(world)

    assert _statuses(result) == [(ANA, "pending")]
    assert result.sources == (ClockSourceResult(CLOCK, "Entrada", None, None),)


def test_unidade_sem_relogio_nao_tem_falta(world: World) -> None:
    world.catalog.remove_source(CLOCK)
    _link(world)

    result = _report(world)

    assert (_statuses(result), result.sources) == ([(ANA, "pending")], ())


def test_a_cobertura_e_a_do_relogio_mais_atrasado(world: World) -> None:
    world.catalog.add_source(T1, U1, "clock-2", "Cozinha")
    world.fill(source="clock-2", covered_until=at("2026-12-21T20:00"))
    _sync(world)
    _link(world)
    assert _report(world).covered_until is None  # o segundo ainda não foi lido

    _sync(world, "clock-2")

    result = _report(world)
    assert result.covered_until == at("2026-12-21T20:00")
    assert _statuses(result) == [(ANA, "pending")]


def test_escalado_sem_vinculo_e_pending_e_sinalizado_nunca_falta(world: World) -> None:
    _sync(world)

    (row,) = _report(world).rows

    assert (row.employee_id, row.status, row.linked) == (ANA, "pending", False)


# --- as margens ---------------------------------------------------------------------------------


def test_a_escala_vem_com_um_dia_a_mais_de_cada_lado(world: World) -> None:
    _report(world, MONDAY, MONDAY + _ONE_DAY)

    assert world.schedule.asked == [(MONDAY - _ONE_DAY, MONDAY + 2 * _ONE_DAY)]


def test_as_marcacoes_vem_com_dois_dias_a_mais_de_cada_lado(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    asked: list[tuple[datetime, datetime]] = []
    original = world.records.list_punches

    def spy(tenant: str, unit: str, start: datetime, end: datetime) -> object:
        asked.append((start, end))
        return original(T1, U1, start, end)

    monkeypatch.setattr(world.records, "list_punches", spy)
    _report(world)

    # De sábado 00:00 a quinta 00:00: dois dias inteiros antes e dois depois da segunda.
    assert asked == [(at("2026-12-19T00:00"), at("2026-12-24T00:00"))]


def test_o_turno_do_dia_seguinte_decide_a_ponta_sem_virar_linha(world: World) -> None:
    """Dias encostados: sem o turno da terça, a saída das 14:00 dela mudaria a segunda."""
    world.schedule = type(world.schedule)()
    world.schedule.add_shift(T1, U1, shift("a1", start=22, end=30))
    world.schedule.add_shift(T1, U1, shift("a2", day=MONDAY + _ONE_DAY, start=6, end=14))
    world.fill(punch(1, "2026-12-21T22:00"), punch(2, "2026-12-22T14:00"))
    _sync(world)
    _link(world)

    (row,) = _report(world).rows

    assert row.planned is not None and row.planned.assignment_id == "a1"
    assert (row.status, row.worked_minutes) == ("on_time", 480)
    assert row.actual_out == AttendanceEdgeResult(datetime(2026, 12, 22, 6), inferred=True)


# --- de quem é ----------------------------------------------------------------------------------


def test_marcacao_sem_vinculo_e_contada_so_dentro_do_periodo(world: World) -> None:
    world.fill(
        punch(1, "2026-12-21T04:59", REF_BRUNO),  # antes do corte: é do domingo
        punch(2, "2026-12-21T05:00", REF_BRUNO),
        punch(3, "2026-12-22T04:59", REF_BRUNO),
        punch(4, "2026-12-22T04:30", PersonRef("ref-carla")),
        punch(5, "2026-12-22T05:00", REF_BRUNO),
    )
    _sync(world)

    assert _report(world).unidentified == UnidentifiedResult(people=2, punches=3)


def test_o_recorte_dos_sem_vinculo_segue_o_corte_de_cada_dia(world: World) -> None:
    world.schedule.cutoffs = {MONDAY: time(3), MONDAY + _ONE_DAY: time(6)}
    world.fill(
        punch(1, "2026-12-21T02:59"),
        punch(2, "2026-12-21T03:00"),
        punch(3, "2026-12-22T05:59"),
        punch(4, "2026-12-22T06:00"),
    )
    _sync(world)

    assert _report(world).unidentified == UnidentifiedResult(people=1, punches=2)


def test_vincular_faz_as_marcacoes_antigas_contarem(world: World) -> None:
    world.fill(punch(1, "2026-12-21T16:00"), punch(2, "2026-12-22T00:00"))
    _sync(world)
    before = _report(world)
    _link(world)
    after = _report(world)

    assert (_statuses(before), before.unidentified) == (
        [(ANA, "pending")],
        UnidentifiedResult(1, 2),
    )
    assert (_statuses(after), after.unidentified) == (
        [(ANA, "on_time")],
        UnidentifiedResult(0, 0),
    )


def test_quem_trabalhou_sem_escala_aparece_uma_vez(world: World) -> None:
    world.fill(punch(1, "2026-12-21T10:00", REF_BRUNO), punch(2, "2026-12-21T14:00", REF_BRUNO))
    _sync(world)
    _link(world)
    _link(world, BRUNO, REF_BRUNO)

    result = _report(world)

    # Bruno entrou às 10:00 e Ana está escalada às 16:00: a ordem é a do início.
    assert _statuses(result) == [(BRUNO, "unscheduled"), (ANA, "absent")]
    row = result.rows[0]
    assert (row.planned, row.linked, row.worked_minutes) == (None, True, 240)
    assert row.actual_out == AttendanceEdgeResult(datetime(2026, 12, 21, 14), inferred=False)


def test_marcacao_unica_fora_de_escala_nao_tem_saida(world: World) -> None:
    world.fill(punch(1, "2026-12-21T10:00", REF_BRUNO))
    _sync(world)
    _link(world, BRUNO, REF_BRUNO)

    row = _report(world).rows[0]

    assert (row.actual_out, row.worked_minutes) == (None, None)


def test_desligado_nao_aparece_e_nao_conta_como_sem_identificacao(world: World) -> None:
    world.fill(punch(1, "2026-12-21T16:00"), punch(2, "2026-12-22T00:00"))
    _sync(world)
    _link(world)
    world.staff.add_member(T1, U1, ANA, "Ana", active=False)

    result = _report(world)

    assert (result.rows, result.unidentified) == ((), UnidentifiedResult(0, 0))


def test_vinculo_com_registro_que_sumiu_volta_a_ser_sem_identificacao(world: World) -> None:
    world.fill(punch(1, "2026-12-21T10:00"))
    _sync(world)
    _link(world, EmployeeId("apagado"))

    assert _report(world).unidentified == UnidentifiedResult(1, 1)


def test_a_ordem_e_dia_inicio_e_nome(world: World) -> None:
    world.staff.add_member(T1, U1, "z", "ana paula")
    world.schedule.add_shift(T1, U1, shift("a2", BRUNO))
    world.schedule.add_shift(T1, U1, shift("a3", EmployeeId("z")))
    world.schedule.add_shift(T1, U1, shift("a4", BRUNO, start=8, end=12))
    world.schedule.add_shift(T1, U1, shift("a0", BRUNO, MONDAY + _ONE_DAY, start=6, end=8))

    rows = _report(world, last=MONDAY + _ONE_DAY).rows

    assert [r.planned.assignment_id for r in rows if r.planned] == ["a4", "a1", "a3", "a2", "a0"]


def test_o_relogio_trocado_nao_some_com_o_passado(world: World) -> None:
    world.fill(punch(1, "2026-12-21T16:00"), punch(2, "2026-12-22T00:00"))
    _sync(world)
    _link(world)
    world.catalog.remove_source(CLOCK)
    world.catalog.add_source(T1, U1, "clock-novo", "Entrada")
    world.fill(source="clock-novo")
    _sync(world, "clock-novo")

    result = _report(world)

    assert _statuses(result) == [(ANA, "on_time")]
    assert [source.source_id for source in result.sources] == ["clock-novo"]


def test_outra_unidade_nao_entra(world: World) -> None:
    world.schedule.add_shift(T1, U2, shift("b1", BRUNO))
    world.links.add(ClockPersonLink(T1, U2, REF_BRUNO, BRUNO))
    world.fill(punch(1, "2026-12-21T10:00", REF_BRUNO))
    _sync(world)

    result = _report(world)

    assert _statuses(result) == [(ANA, "pending")]
    assert result.unidentified == UnidentifiedResult(1, 1)


# --- tolerância, período e fuso -----------------------------------------------------------------


def test_a_tolerancia_gravada_muda_a_leitura_e_sai_no_resultado(world: World) -> None:
    world.fill(punch(1, "2026-12-21T16:20"), punch(2, "2026-12-22T00:00"))
    _sync(world)
    _link(world)
    world.config.save_tolerances(T1, ToleranceConfig(20, 0))

    result = _report(world)

    assert (_statuses(result), result.tolerances) == ([(ANA, "on_time")], ToleranceResult(20, 0))


@pytest.mark.parametrize(
    ("first", "last", "message"),
    [
        (MONDAY, MONDAY - _ONE_DAY, "depois do último"),
        (MONDAY, MONDAY + MAX_DAYS * _ONE_DAY, "42 dias"),
        (date(1999, 12, 31), date(2000, 1, 1), "2000 a 2100"),
        (date.max, date.max, "2000 a 2100"),
        (date.min, date.min, "2000 a 2100"),
    ],
)
def test_periodo_malformado_e_recusado(world: World, first: date, last: date, message: str) -> None:
    with pytest.raises(InvalidAttendanceRequestError, match=message):
        _report(world, first, last)


def test_o_periodo_maximo_e_aceito(world: World) -> None:
    last = MONDAY + (MAX_DAYS - 1) * _ONE_DAY

    assert _statuses(_report(world, MONDAY, last)) == [(ANA, "pending")]


def test_sem_fuso_nao_ha_relatorio(world: World) -> None:
    world.timezones.zones.clear()

    with pytest.raises(UnitTimezoneUnavailableError, match="u1"):
        _report(world)


def test_o_recorte_por_funcionario_so_tira_linhas(world: World) -> None:
    world.fill(punch(1, "2026-12-21T10:00", REF_BRUNO), punch(2, "2026-12-21T11:00", "ref-outro"))
    _sync(world)
    _link(world)
    _link(world, BRUNO, REF_BRUNO)
    query = GetAttendanceQuery(world.actor, T1, U1, MONDAY, MONDAY, employee_id=BRUNO)

    result = world.use_cases()["get_attendance"].execute(query)

    whole = _report(world)
    assert [row.employee_id for row in whole.rows] == [BRUNO, ANA]
    assert result == replace(whole, rows=whole.rows[:1])


class _CountedShifts(tuple[PlannedShift, ...]):
    """Os turnos do período, contando quantas vezes alguém os percorreu."""

    passes = 0

    def __iter__(self) -> Iterator[PlannedShift]:
        type(self).passes += 1
        return super().__iter__()


def test_os_turnos_nao_sao_percorridos_de_novo_por_pessoa(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    """O custo sem relógio (issue #453): uma volta na escala inteira por pessoa é quadrático."""
    list_planned = world.schedule.list_planned

    def counted(tenant: TenantId, unit: UnitId, first: date, last: date) -> PlannedPeriod:
        found = list_planned(tenant, unit, first, last)
        return replace(found, shifts=_CountedShifts(found.shifts))

    monkeypatch.setattr(world.schedule, "list_planned", counted)

    def passes() -> int:
        _CountedShifts.passes = 0
        _report(world)
        return _CountedShifts.passes

    with_one = passes()
    for number in range(20):
        employee = EmployeeId(f"p{number}")
        world.staff.add_member(T1, U1, employee, employee)
        world.schedule.add_shift(T1, U1, shift(f"x{number}", employee))

    assert passes() == with_one
    assert len(_report(world).rows) == 21  # noqa: PLR2004
