"""Vincular, desvincular, listar as pessoas do relógio e as tolerâncias."""

import pytest

from restaurant_hub.features.timeclock.application.dtos.commands import (
    LinkClockPersonCommand,
    SyncTimeRecordsCommand,
    UnlinkClockPersonCommand,
    UpdateTolerancesCommand,
)
from restaurant_hub.features.timeclock.application.dtos.queries import (
    GetTolerancesQuery,
    ListClockPeopleQuery,
)
from restaurant_hub.features.timeclock.application.dtos.results import (
    ClockPeopleResult,
    ClockPersonResult,
    ToleranceResult,
)
from restaurant_hub.features.timeclock.application.errors import (
    ClockPersonAlreadyLinkedError,
    ClockPersonLinkNotFoundError,
    ClockPersonNotFoundError,
    EmployeeAlreadyLinkedError,
    LinkedEmployeeNotFoundError,
    TimeRecordSourceUnavailableError,
)
from restaurant_hub.features.timeclock.application.ports.out.time_record_source import (
    ClockPerson,
    ClockSourceRef,
)
from restaurant_hub.features.timeclock.domain.entities.clock_person_link import ClockPersonLink
from restaurant_hub.features.timeclock.domain.exceptions.errors import (
    InvalidToleranceConfigError,
)
from restaurant_hub.features.timeclock.domain.value_objects.identifiers import (
    EmployeeId,
    PersonRef,
)
from tests.unit.features.timeclock.application.support import (
    ANA,
    BRUNO,
    CLOCK,
    REF_ANA,
    REF_BRUNO,
    SAO_PAULO,
    T1,
    U1,
    U2,
    World,
    punch,
)

pytestmark = pytest.mark.unit


@pytest.fixture
def synced(world: World) -> World:
    """Ana e Bruno já marcaram o ponto na unidade; a Carla só existe no cadastro do relógio."""
    world.fill(
        punch(1, "2026-12-21T16:00"),
        punch(2, "2026-12-21T16:01", REF_BRUNO),
        people=(
            ClockPerson(REF_BRUNO, "bruno", "0002"),
            ClockPerson(REF_ANA, "Ana", "0001"),
            ClockPerson("ref-carla", "Carla", "0003"),
            ClockPerson(None, "Sem Documento", None),
        ),
    )
    world.use_cases()["sync_time_records"].execute(
        SyncTimeRecordsCommand(world.actor, T1, U1, CLOCK)
    )
    return world


def _link(
    world: World,
    employee: EmployeeId = ANA,
    ref: str = REF_ANA,
    *,
    before_first_punch: bool = False,
) -> None:
    world.use_cases()["link_clock_person"].execute(
        LinkClockPersonCommand(world.actor, T1, U1, employee, PersonRef(ref), before_first_punch)
    )


def _people(world: World, *, include_never_punched: bool = False) -> ClockPeopleResult:
    result = world.use_cases()["list_clock_people"].execute(
        ListClockPeopleQuery(world.actor, T1, U1, include_never_punched)
    )
    assert isinstance(result, ClockPeopleResult)
    return result


def test_vincular_grava_e_repetir_nao_muda_nada(synced: World) -> None:
    _link(synced)
    _link(synced)

    assert synced.links.list_links(T1, U1) == (ClockPersonLink(T1, U1, REF_ANA, ANA),)


def test_uma_pessoa_por_registro_e_um_registro_por_pessoa(synced: World) -> None:
    _link(synced)

    with pytest.raises(ClockPersonAlreadyLinkedError):
        _link(synced, BRUNO, REF_ANA)
    with pytest.raises(EmployeeAlreadyLinkedError):
        _link(synced, ANA, REF_BRUNO)


def test_so_quem_ja_marcou_o_ponto_na_unidade(synced: World) -> None:
    with pytest.raises(ClockPersonNotFoundError) as excinfo:
        _link(synced, ANA, "ref-carla")

    assert "ref-carla" not in str(excinfo.value)


def test_so_registro_ativo_da_unidade(synced: World) -> None:
    synced.staff.add_member(T1, U1, ANA, "Ana", active=False)
    synced.staff.add_member(T1, U2, "caio", "Caio")

    for employee in (ANA, EmployeeId("caio"), EmployeeId("ninguem")):
        with pytest.raises(LinkedEmployeeNotFoundError):
            _link(synced, employee)
    assert synced.links.list_links(T1, U1) == ()


def test_desvincular_libera_as_duas_pontas_e_guarda_as_marcacoes(synced: World) -> None:
    command = UnlinkClockPersonCommand(synced.actor, T1, U1, ANA)
    unlink = synced.use_cases()["unlink_clock_person"]
    _link(synced)

    unlink.execute(command)

    assert synced.records.list_person_refs(T1, U1) == {REF_ANA, REF_BRUNO}
    with pytest.raises(ClockPersonLinkNotFoundError):
        unlink.execute(command)
    _link(synced, BRUNO, REF_ANA)


def test_a_lista_so_traz_quem_marcou_na_unidade(synced: World) -> None:
    """A lista do relógio é da empresa: a Carla pode ser da equipe de outra unidade."""
    _link(synced)

    assert _people(synced) == ClockPeopleResult(
        people=(
            ClockPersonResult(REF_ANA, "Ana", "0001", ANA, has_punched=True),
            ClockPersonResult(REF_BRUNO, "bruno", "0002", None, has_punched=True),
        ),
        without_document=1,
    )


def test_o_dono_ve_e_liga_quem_nunca_marcou(synced: World) -> None:
    before = _people(synced, include_never_punched=True)
    _link(synced, ANA, "ref-carla", before_first_punch=True)

    assert [(p.name, p.has_punched) for p in before.people] == [
        ("Ana", True),
        ("bruno", True),
        ("Carla", False),
    ]
    # Ligada, ela é da unidade, e passa a aparecer também para quem não é dono.
    assert ("Carla", ANA, False) in [
        (p.name, p.employee_id, p.has_punched) for p in _people(synced).people
    ]


def test_quem_o_relogio_tambem_nao_conhece_nao_e_ligado(synced: World) -> None:
    with pytest.raises(ClockPersonNotFoundError):
        _link(synced, ANA, "ref-ninguem", before_first_punch=True)

    assert synced.links.list_links(T1, U1) == ()


def test_ligar_quem_ja_marcou_nao_depende_do_relogio(synced: World) -> None:
    error = TimeRecordSourceUnavailableError("fora do ar")
    synced.source.fail_with(ClockSourceRef(T1, CLOCK, SAO_PAULO), error)

    _link(synced, before_first_punch=True)
    with pytest.raises(TimeRecordSourceUnavailableError):
        _link(synced, BRUNO, "ref-carla", before_first_punch=True)

    assert synced.links.list_links(T1, U1) == (ClockPersonLink(T1, U1, REF_ANA, ANA),)


def test_quem_saiu_do_relogio_continua_na_lista_sem_nome(synced: World) -> None:
    synced.fill(people=(ClockPerson(REF_BRUNO, "Bruno", None),))

    assert [(p.person_ref, p.name) for p in _people(synced).people] == [
        (REF_BRUNO, "Bruno"),
        (REF_ANA, None),
    ]


def test_relogio_fora_do_ar_nao_vira_lista_sem_nomes(synced: World) -> None:
    error = TimeRecordSourceUnavailableError("fora do ar")
    synced.source.fail_with(ClockSourceRef(T1, CLOCK, SAO_PAULO), error)

    with pytest.raises(TimeRecordSourceUnavailableError):
        _people(synced)


def test_a_referencia_e_o_nome_nao_saem_no_repr(synced: World) -> None:
    shown = [
        repr(_people(synced)),
        repr(LinkClockPersonCommand(None, T1, U1, ANA, REF_ANA)),
    ]

    assert not any(secret in text for text in shown for secret in (REF_ANA, REF_BRUNO, "0002"))


def test_tolerancias_nascem_no_default_e_mudam_juntas(world: World) -> None:
    get, update = world.use_cases()["get_tolerances"], world.use_cases()["update_tolerances"]
    query = GetTolerancesQuery(world.actor, T1)
    assert get.execute(query) == ToleranceResult(5, 5)

    changed = update.execute(UpdateTolerancesCommand(world.actor, T1, 10, 0))

    assert changed == get.execute(query) == ToleranceResult(10, 0)


@pytest.mark.parametrize(("late", "early"), [(-1, 5), (5, 121)])
def test_tolerancia_fora_da_faixa_nao_grava(world: World, late: int, early: int) -> None:
    with pytest.raises(InvalidToleranceConfigError):
        world.use_cases()["update_tolerances"].execute(
            UpdateTolerancesCommand(world.actor, T1, late, early)
        )
    assert world.config.find_tolerances(T1) is None
