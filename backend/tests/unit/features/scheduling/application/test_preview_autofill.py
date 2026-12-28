"""`preview_autofill` — a prévia do auto-preenchimento sobre os fakes (Stage 5.2, ADR 5.2.0001).

A heurística tem a suíte dela no domínio; aqui se prova o que o use case acrescenta: que cada
insumo chega à estratégia (preferência, histórico, vizinhas, configuração), que nada é gravado
nem enviado, e que a proposta passa inteira pelo `publish_schedule`, sem aceite — inclusive
com as políticas mais exigentes ligadas.

As faixas começam depois das 05:00: antes do corte, elas são do dia anterior.
"""

import dataclasses
from collections.abc import Iterable
from datetime import date, datetime, timedelta
from decimal import Decimal
from uuid import UUID

import pytest

from restaurant_hub.features.scheduling.application.dtos.commands import (
    AssignEmployee,
    PublishScheduleCommand,
)
from restaurant_hub.features.scheduling.application.dtos.queries import PreviewAutofillQuery
from restaurant_hub.features.scheduling.application.dtos.results import (
    AutofillPreviewResult,
    ScheduleResult,
    StaffLoadResult,
)
from restaurant_hub.features.scheduling.application.errors import (
    MissingStaffRecordsError,
    ScheduleNotFoundError,
    ScheduleVersionConflictError,
)
from restaurant_hub.features.scheduling.application.ports.out.access_guard import (
    PERMISSION_MANAGE_SCHEDULE,
)
from restaurant_hub.features.scheduling.application.ports.out.schedule_config_repository import (
    SchedulingSettings,
)
from restaurant_hub.features.scheduling.application.use_cases.preview_autofill import (
    PreviewAutofillUseCase,
)
from restaurant_hub.features.scheduling.application.use_cases.publish_schedule import (
    PublishScheduleUseCase,
)
from restaurant_hub.features.scheduling.domain.entities.schedule import Schedule
from restaurant_hub.features.scheduling.domain.services.autofill.autofill_request import (
    AutofillRequest,
)
from restaurant_hub.features.scheduling.domain.services.autofill.greedy_fairness_strategy import (
    GreedyFairnessStrategy,
)
from restaurant_hub.features.scheduling.domain.value_objects.autofill_proposal import (
    AutofillProposal,
    CandidateImpediment,
    UncoveredDemand,
    UncoveredReason,
)
from restaurant_hub.features.scheduling.domain.value_objects.day_part import DayPart
from restaurant_hub.features.scheduling.domain.value_objects.demand_quantity import (
    DemandQuantity,
)
from restaurant_hub.features.scheduling.domain.value_objects.employee_facts import (
    UnavailabilityWindow,
)
from restaurant_hub.features.scheduling.domain.value_objects.identifiers import (
    AssignmentId,
    EmployeeId,
    ScheduleId,
    ShiftBandId,
    ShiftDemandId,
)
from restaurant_hub.features.scheduling.domain.value_objects.operational_calendar import (
    OperationalCalendar,
)
from restaurant_hub.features.scheduling.domain.value_objects.time_range import TimeRange
from restaurant_hub.features.scheduling.domain.value_objects.validation_config import (
    EnforcementMode,
    PolicyKind,
    PolicyRule,
    ValidationConfig,
    WorkloadDirection,
)
from tests.unit.features.scheduling.application.conftest import (
    MONDAY,
    T1,
    T2,
    U1,
    U2,
    WAITER,
    World,
    at,
    blank_change,
    member,
    schedule,
)

pytestmark = pytest.mark.unit

_SABADO = MONDAY + timedelta(days=5)
_DOMINGO = MONDAY + timedelta(days=6)
_SEMANA = timedelta(days=7)


def _vaga(  # noqa: PLR0913 — escala, nome, limites (2), alvo e quem já está nela
    escala: Schedule,
    nome: str,
    start: datetime,
    end: datetime,
    alvo: int = 1,
    alocados: Iterable[str] = (),
    *,
    conta: bool = True,
) -> Schedule:
    """Uma faixa com demanda de garçom (`d-<nome>`) e as alocações dadas."""
    demanda = ShiftDemandId(f"d-{escala.id}-{nome}")
    escala = escala.enable_band(
        ShiftBandId(f"f-{escala.id}-{nome}"), TimeRange(start=start, end=end)
    ).declare_demand(demanda, ShiftBandId(f"f-{escala.id}-{nome}"), WAITER, DemandQuantity(alvo))
    for quem in alocados:
        escala = escala.assign(
            AssignmentId(f"a-{escala.id}-{nome}-{quem}"),
            demanda,
            EmployeeId(quem),
            counts_toward_workload=conta,
        )
    return escala


def _gravar(world: World, escala: Schedule) -> None:
    world.schedules.add(dataclasses.replace(escala, version=1), blank_change())


@pytest.fixture
def salao(world: World) -> World:
    """O quadro dos testes: só dois garçons sob demanda, Bia e Davi (a Ana é cozinheira)."""
    world.staff.add_member(T1, member("davi", functions=(WAITER,)))
    return world


class _EstrategiaEspia:
    """Guarda o pedido que o use case montou e não propõe nada."""

    def __init__(self) -> None:
        self.pedido: AutofillRequest | None = None

    def propose(self, request: AutofillRequest) -> AutofillProposal:
        self.pedido = request
        return AutofillProposal(allocations=(), uncovered=())


def _previa(world: World, sid: str = "s1", version: int = 1) -> AutofillPreviewResult:
    return PreviewAutofillUseCase(
        world.schedules, world.config, world.staff, world.ids, GreedyFairnessStrategy(), world.guard
    ).execute(PreviewAutofillQuery(world.manager, T1, U1, ScheduleId(sid), version))


def _pedido(world: World) -> AutofillRequest:
    espia = _EstrategiaEspia()
    PreviewAutofillUseCase(
        world.schedules, world.config, world.staff, world.ids, espia, world.guard
    ).execute(PreviewAutofillQuery(world.manager, T1, U1, ScheduleId("s1"), 1))
    assert espia.pedido is not None
    return espia.pedido


def _publicar(world: World, previa: AutofillPreviewResult, version: int = 1) -> ScheduleResult:
    """Aplicar = publicar as operações como vieram, sem nenhum aceite."""
    return PublishScheduleUseCase(
        world.schedules,
        world.config,
        world.staff,
        world.clock,
        world.guard,
        login_emails=world.emails,
        email_sender=world.sender,
        base_url="https://app.exemplo.com",
    ).execute(
        PublishScheduleCommand(
            world.manager, T1, U1, ScheduleId("s1"), version, previa.operations, ()
        )
    )


def _quem(previa: AutofillPreviewResult) -> dict[str, list[str]]:
    por_demanda: dict[str, list[str]] = {}
    for operacao in previa.operations:
        por_demanda.setdefault(operacao.demand_id, []).append(operacao.employee_id)
    return por_demanda


# --- a proposta ---------------------------------------------------------------------------


def test_a_proposta_sai_como_operacoes_com_ids_gerados(salao: World) -> None:
    _gravar(salao, _vaga(schedule(), "almoco", at(MONDAY, 11), at(MONDAY, 15), alvo=2))
    assert _previa(salao).operations == (
        AssignEmployee(
            AssignmentId(str(UUID(int=1))), ShiftDemandId("d-s1-almoco"), EmployeeId("bia")
        ),
        AssignEmployee(
            AssignmentId(str(UUID(int=2))), ShiftDemandId("d-s1-almoco"), EmployeeId("davi")
        ),
    )


def test_a_previa_nao_grava_nem_avisa_mesmo_com_o_aviso_ligado(salao: World) -> None:
    salao.config.set_settings(
        T1,
        SchedulingSettings(
            OperationalCalendar.default(), ValidationConfig.default(), notify_on_publish=True
        ),
    )
    salao.staff.add_member(T1, member("bia", functions=(WAITER,)), user_id="user-bia")
    salao.emails.add_account("user-bia", "bia@example.com", tenant_id=T1)
    _gravar(salao, _vaga(schedule(), "almoco", at(MONDAY, 11), at(MONDAY, 15)))
    antes = salao.schedules.find_by_id(T1, U1, ScheduleId("s1"))
    trilha = salao.schedules.changes_of(ScheduleId("s1"))
    salao.schedules.calls.clear()

    previa = _previa(salao)

    assert _quem(previa) == {"d-s1-almoco": ["bia"]}
    assert salao.schedules.find_by_id(T1, U1, ScheduleId("s1")) == antes
    assert salao.schedules.changes_of(ScheduleId("s1")) == trilha
    assert not [c for c in salao.schedules.calls if c.startswith(("add", "save"))]
    assert not salao.sender.sent
    _publicar(salao, previa)  # controle: é o publicar que avisa
    assert [m.to for m in salao.sender.sent] == ["bia@example.com"]


def test_o_descoberto_sai_com_o_motivo_e_o_impedimento_de_cada_um(salao: World) -> None:
    ferias = UnavailabilityWindow(at(MONDAY, 0), at(_DOMINGO, 0))
    salao.staff.add_member(T1, member("davi", functions=(WAITER,), unavailabilities=(ferias,)))
    _gravar(salao, _vaga(schedule(), "almoco", at(MONDAY, 11), at(MONDAY, 15), 2, ("bia",)))
    previa = _previa(salao)
    assert previa.operations == ()
    assert previa.uncovered == (
        UncoveredDemand(
            demand_id=ShiftDemandId("d-s1-almoco"),
            missing=1,
            reason=UncoveredReason.HOLDERS_IMPEDED,
            impediments=(
                CandidateImpediment(EmployeeId("davi"), False, (PolicyKind.UNAVAILABILITY,)),
            ),
        ),
    )


# --- os insumos ---------------------------------------------------------------------------


def test_a_preferencia_de_turno_decide_quem_vai(salao: World) -> None:
    """Sem ela, o desempate daria a noite à Bia (menor id)."""
    salao.staff.add_member(
        T1,
        dataclasses.replace(
            member("bia", functions=(WAITER,)), shift_preference=frozenset({DayPart.MORNING})
        ),
    )
    _gravar(salao, _vaga(schedule(), "jantar", at(MONDAY, 18), at(MONDAY, 23)))
    assert _quem(_previa(salao)) == {"d-s1-jantar": ["davi"]}


def test_o_historico_decide_quem_vai_no_fim_de_semana(salao: World) -> None:
    """A Bia fez um sábado sete semanas atrás; o de agora é do Davi. Sem histórico, seria dela."""
    antiga = MONDAY - 7 * _SEMANA
    _gravar(
        salao,
        _vaga(
            schedule("s-antiga", antiga),
            "sab",
            at(antiga + timedelta(days=5), 11),
            at(antiga + timedelta(days=5), 15),
            1,
            ("bia",),
        ),
    )
    _gravar(salao, _vaga(schedule(), "sab", at(_SABADO, 11), at(_SABADO, 15)))
    assert _quem(_previa(salao)) == {"d-s1-sab": ["davi"]}


def test_a_estrategia_recebe_as_oito_ultimas_escalas_e_as_vizinhas(salao: World) -> None:
    """Dez semanas gravadas antes e uma depois: histórico 1 a 8, mais a adjacente de cada lado."""
    for n in range(1, 11):
        _gravar(salao, schedule(f"s-{n:02}", MONDAY - n * _SEMANA))
    _gravar(salao, schedule("s-seguinte", MONDAY + _SEMANA))
    _gravar(salao, schedule())
    pedido = _pedido(salao)
    assert {e.id for e in pedido.history} == {f"s-{n:02}" for n in range(1, 9)}
    assert pedido.context.previous is not None and pedido.context.previous.id == "s-01"
    assert pedido.context.next is not None and pedido.context.next.id == "s-seguinte"


def test_o_numero_de_leituras_nao_cresce_com_o_historico(salao: World) -> None:
    """Sem N+1: uma leitura de histórico, qualquer que seja o número de escalas passadas."""

    def _leituras() -> list[str]:
        salao.schedules.calls.clear()
        salao.staff.calls.clear()
        _previa(salao)
        return [c.split("(")[0] for c in (*salao.schedules.calls, *salao.staff.calls)]

    _gravar(salao, schedule())
    sem_historico = _leituras()
    for n in range(1, 9):
        passada = MONDAY - n * _SEMANA
        _gravar(
            salao,
            _vaga(schedule(f"s-{n}", passada), "x", at(passada, 11), at(passada, 15), 1, ("bia",)),
        )
    com_historico = _leituras()
    assert sem_historico.count("list_ending_before") == 1
    assert sorted(set(com_historico)) == sorted({*sem_historico, "list_members"})
    assert com_historico.count("list_ending_before") == 1
    assert com_historico.count("list_members") == 1


def test_a_vizinha_conta_para_o_descanso(salao: World) -> None:
    """Bia fechou o domingo à meia-noite; a abertura de segunda, 6h depois, é do Davi."""
    domingo = MONDAY - timedelta(days=1)
    _gravar(
        salao,
        _vaga(schedule("s0", MONDAY - _SEMANA), "fim", at(domingo, 18), at(MONDAY, 0), 1, ("bia",)),
    )
    _gravar(salao, _vaga(schedule(), "abertura", at(MONDAY, 6), at(MONDAY, 10)))
    assert _quem(_previa(salao)) == {"d-s1-abertura": ["davi"]}


def test_a_configuracao_do_restaurante_vale_na_proposta(salao: World) -> None:
    """Com teto diário de 3h, ninguém pode a faixa de 4h; no default (10h), alguém pode."""
    _gravar(salao, _vaga(schedule(), "almoco", at(MONDAY, 11), at(MONDAY, 15)))
    assert _previa(salao).operations
    salao.config.set_settings(
        T1,
        SchedulingSettings(
            OperationalCalendar.default(),
            dataclasses.replace(ValidationConfig.default(), daily_cap_minutes=180),
        ),
    )
    previa = _previa(salao)
    assert previa.operations == ()
    (descoberta,) = previa.uncovered
    assert {i.policies for i in descoberta.impediments} == {(PolicyKind.DAILY_CAP,)}


def test_desligado_e_registro_de_outra_unidade_ficam_de_fora(salao: World) -> None:
    salao.staff.add_member(T1, member("bia", functions=(WAITER,), active=False))
    salao.staff.add_member(T1, member("alice", U2, functions=(WAITER,)))
    salao.staff.add_member(T2, member("abel", functions=(WAITER,)))
    _gravar(salao, _vaga(schedule(), "almoco", at(MONDAY, 11), at(MONDAY, 15), 2, ("bia",)))
    previa = _previa(salao)
    assert _quem(previa) == {"d-s1-almoco": ["davi"]}
    assert [c.employee_id for c in previa.loads] == ["ana", "davi"]


# --- a carga de cada um -------------------------------------------------------------------


def test_a_carga_soma_o_que_havia_e_o_proposto(salao: World) -> None:
    """Bia, fixa de 22,33h (1339,8 min): 4h de segunda já dela, 4h de sábado propostas e 5h de
    terça que não contam. Davi, sob demanda: as mesmas 5h de terça contam, por não haver carga."""
    terca = MONDAY + timedelta(days=1)
    salao.staff.add_member(T1, member("bia", functions=(WAITER,), hours=Decimal("22.33")))
    escala = _vaga(schedule(), "seg", at(MONDAY, 11), at(MONDAY, 15), 1, ("bia",))
    escala = _vaga(escala, "ter", at(terca, 11), at(terca, 16), 2, ("bia", "davi"), conta=False)
    _gravar(salao, _vaga(escala, "sab", at(_SABADO, 11), at(_SABADO, 15)))
    previa = _previa(salao)
    assert _quem(previa) == {"d-s1-sab": ["bia"]}
    assert previa.loads == (
        StaffLoadResult(EmployeeId("ana"), "Ana", 0, None, 0),
        StaffLoadResult(EmployeeId("bia"), "Bia", 480, 1340, 1),
        StaffLoadResult(EmployeeId("davi"), "Davi", 300, None, 0),
    )


# --- aplicar = publicar -------------------------------------------------------------------


def _semana_puxada(inicio: date) -> Schedule:
    """Almoço e jantar todo dia, dois por faixa: mais vagas do que quatro garçons cobrem."""
    escala = schedule("s1", inicio)
    for n in range(7):
        dia = inicio + timedelta(days=n)
        escala = _vaga(escala, f"almoco-{n}", at(dia, 10), at(dia, 16), 2)
        escala = _vaga(escala, f"jantar-{n}", at(dia, 17), at(dia, 23), 2)
    return escala


def _tudo(modo: EnforcementMode, direcao: WorkloadDirection) -> ValidationConfig:
    regra = PolicyRule(enabled=True, mode=modo)
    return dataclasses.replace(
        ValidationConfig.default(),
        overlap=regra,
        rest_between_shifts=regra,
        daily_cap=regra,
        weekly_cap=regra,
        workload=regra,
        function_mismatch=regra,
        over_coverage=regra,
        break_divergence=regra,
        workload_direction=direcao,
    )


@pytest.mark.parametrize("modo", list(EnforcementMode))
@pytest.mark.parametrize("direcao", list(WorkloadDirection))
def test_a_proposta_sem_alteracao_e_publicada_sem_aceite(
    salao: World, modo: EnforcementMode, direcao: WorkloadDirection
) -> None:
    """Com tudo ligado, `block` ou `warn`. Em `both`, os fixos já estão aquém da carga antes da
    proposta, e ela só encurta a falta: não introduz violação."""
    salao.ids = type(salao.ids)([UUID(int=n) for n in range(1, 100)])
    salao.staff.add_member(T1, member("bia", functions=(WAITER,), hours=Decimal(44)))
    salao.staff.add_member(T1, member("eva", functions=(WAITER,), hours=Decimal("22.5")))
    salao.staff.add_member(T1, member("gil", functions=(WAITER,)))
    salao.config.set_settings(
        T1, SchedulingSettings(OperationalCalendar.default(), _tudo(modo, direcao))
    )
    _gravar(salao, _semana_puxada(MONDAY))

    previa = _previa(salao)
    assert previa.operations and previa.uncovered  # sobrou vaga: os limites apertaram de fato

    publicada = _publicar(salao, previa)

    assert publicada.summary.version == 1 + len(previa.operations)
    alocadas = {
        (d.demand_id, a.employee_id, a.assignment_id)
        for f in publicada.bands
        for d in f.demands
        for a in d.assignments
    }
    assert alocadas == {(o.demand_id, o.employee_id, o.assignment_id) for o in previa.operations}
    mudanca = salao.schedules.changes_of(ScheduleId("s1"))[-1]
    assert (mudanca.operations, mudanca.acknowledged) == (previa.operations, ())


def test_aplicar_sobre_escala_que_mudou_e_recusado_pela_versao(salao: World) -> None:
    _gravar(salao, _vaga(schedule(), "almoco", at(MONDAY, 11), at(MONDAY, 15), 2))
    previa = _previa(salao)
    _publicar(salao, dataclasses.replace(previa, operations=previa.operations[:1]))
    with pytest.raises(ScheduleVersionConflictError):
        _publicar(salao, previa)


def test_propor_de_novo_depois_de_aplicar_nao_acrescenta_nada(salao: World) -> None:
    _gravar(salao, _vaga(schedule(), "almoco", at(MONDAY, 11), at(MONDAY, 15), 2))
    aplicada = _publicar(salao, _previa(salao))
    de_novo = _previa(salao, version=aplicada.summary.version)
    assert (de_novo.operations, de_novo.uncovered) == ((), ())


# --- recusas ------------------------------------------------------------------------------


def test_versao_vencida_e_recusada_antes_de_ler_o_quadro(salao: World) -> None:
    _gravar(salao, schedule())
    with pytest.raises(ScheduleVersionConflictError) as excinfo:
        _previa(salao, version=3)
    assert (excinfo.value.expected_version, excinfo.value.current_version) == (3, 1)
    assert salao.staff.calls == []


def test_escala_inexistente_de_outra_unidade_ou_tenant_e_a_mesma_recusa(salao: World) -> None:
    _gravar(salao, schedule("s-u2", unit=U2))
    _gravar(salao, schedule("s-t2", tenant=T2))
    for sid in ("s-nada", "s-u2", "s-t2"):
        with pytest.raises(ScheduleNotFoundError) as excinfo:
            _previa(salao, sid)
        assert str(excinfo.value).replace(sid, "") == str(ScheduleNotFoundError(ScheduleId("")))


def test_sem_a_permissao_de_montar_a_escala_nada_e_lido(salao: World) -> None:
    _gravar(salao, schedule())
    salao.schedules.calls.clear()
    use_case = PreviewAutofillUseCase(
        salao.schedules, salao.config, salao.staff, salao.ids, GreedyFairnessStrategy(), salao.guard
    )
    with pytest.raises(Exception) as excinfo:
        use_case.execute(PreviewAutofillQuery(salao.manager, T1, U2, ScheduleId("s1"), 1))
    assert excinfo.value is salao.guard.authorization_error
    assert salao.guard.calls[-1] == f"authorize({PERMISSION_MANAGE_SCHEDULE},{T1},{U2})"
    assert salao.port_calls() == []


def test_registro_alocado_que_sumiu_de_staff_recusa(salao: World) -> None:
    _gravar(salao, _vaga(schedule(), "almoco", at(MONDAY, 11), at(MONDAY, 15), 2, ("bia",)))
    salao.staff.remove_member(T1, U1, "bia")
    with pytest.raises(MissingStaffRecordsError):
        _previa(salao)
