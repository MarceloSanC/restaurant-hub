"""Propriedades da proposta sobre semanas sorteadas com semente fixa.

O juiz destes testes é a escala **inteira**, com a proposta gravada pela raiz e avaliada pelo
`evaluate` da 4.2 com a config do restaurante — e não o recorte por registro que a estratégia
usa. `test_as_semanas_exercitam_todos_os_ramos` impede que as propriedades passem por falta
de caso.
"""

import dataclasses
import random
import time
from collections import Counter
from datetime import timedelta
from decimal import Decimal
from functools import cache

import pytest

from restaurant_hub.features.scheduling.domain.entities.schedule import Schedule
from restaurant_hub.features.scheduling.domain.services.autofill.autofill_request import (
    AutofillRequest,
)
from restaurant_hub.features.scheduling.domain.services.validation.evaluator import evaluate
from restaurant_hub.features.scheduling.domain.value_objects.autofill_proposal import (
    AutofillProposal,
    UncoveredReason,
)
from restaurant_hub.features.scheduling.domain.value_objects.day_part import DayPart
from restaurant_hub.features.scheduling.domain.value_objects.identifiers import (
    AssignmentId,
    EmployeeId,
    JobFunctionId,
    ShiftDemandId,
)
from restaurant_hub.features.scheduling.domain.value_objects.validation_config import (
    EnforcementMode,
    PolicyKind,
    PolicyRule,
)
from restaurant_hub.features.scheduling.domain.value_objects.violation import Violation
from tests.unit.features.scheduling.domain.services.autofill.cenario import (
    Vaga,
    aplicar,
    pedido,
    propor,
)
from tests.unit.features.scheduling.domain.services.validation.scenario import (
    Turno,
    config,
    em,
    escala,
    fatos,
)

pytestmark = pytest.mark.unit

_FUNCOES = [JobFunctionId(nome) for nome in ("cozinha", "salao", "bar")]
_FAIXAS = [(6, 12), (11, 16), (17, 24), (18, 26)]
_SEMENTES = range(12)
_PESSOAS = 12
_MINIMO_DE_ALOCACOES = 200
_TETO_EM_SEGUNDOS = 15
_BLOCK = PolicyRule(enabled=True, mode=EnforcementMode.BLOCK)


def _sortear_turnos(rng: random.Random, nomes: list[str], semana: int, quantos: int) -> list[Turno]:
    """Turnos do gerente, um por registro e dia — com avisos possíveis, sem recusa da raiz."""
    turnos = []
    for nome, dia in rng.sample([(n, d) for n in nomes for d in range(7)], quantos):
        inicio, fim = rng.choice(_FAIXAS)
        base = em(7 * semana + dia, 0)
        turnos.append(
            Turno(
                nome,
                base + timedelta(hours=inicio),
                base + timedelta(hours=fim),
                function=rng.choice(_FUNCOES),
                counts=rng.randrange(5) > 0,
            )
        )
    return turnos


@cache
def _semana(semente: int) -> AutofillRequest:
    rng = random.Random(semente)
    nomes = [f"f{indice:02}" for indice in range(_PESSOAS)]
    equipe = [
        fatos(
            nome,
            funcoes=rng.sample(_FUNCOES, rng.choice([1, 1, 2])),
            horas=rng.choice([Decimal(44), Decimal("22.5"), Decimal(30), None]),
            ativo=indice != 0,
            indisponivel=[(em(dia, 0), em(dia + 1, 0))] if (dia := rng.randrange(7)) % 2 else [],
        )
        for indice, nome in enumerate(nomes)
    ]
    vagas = [
        Vaga(
            f"d{dia}-{inicio}-{funcao}",
            em(dia, 0) + timedelta(hours=inicio),
            em(dia, 0) + timedelta(hours=fim),
            n=rng.choice([0, 1, 1, 2]),
            function=funcao,
            band_break=60,
        )
        for dia in range(7)
        for inicio, fim in _FAIXAS
        for funcao in _FUNCOES
        if rng.randrange(5) > 1
    ]

    def vizinha(semana: int) -> Schedule:
        return escala(
            _sortear_turnos(rng, nomes, semana, _PESSOAS),
            schedule_id=f"w{semana}",
            first_day=em(7 * semana, 0).date(),
        )

    anterior = vizinha(-1)
    return pedido(
        vagas,
        equipe,
        alocados=_sortear_turnos(rng, nomes, 0, _PESSOAS),
        preferencias={
            nome: rng.sample(list(DayPart), rng.choice([1, 2]))
            for nome in nomes
            if rng.randrange(2) == 0
        },
        historico=[anterior, vizinha(-2), vizinha(-3)],
        config=config(rest_between_shifts=_BLOCK, weekly_cap=_BLOCK) if semente % 2 else config(),
        previous=anterior,
        next=vizinha(1),
    )


@cache
def _proposta(semente: int) -> AutofillProposal:
    return propor(_semana(semente))


@cache
def _aplicada(semente: int) -> Schedule:
    return aplicar(_semana(semente).context.schedule, _proposta(semente))


def _violacoes(semente: int, escala_: Schedule) -> tuple[Violation, ...]:
    dados = _semana(semente)
    return evaluate(dataclasses.replace(dados.context, schedule=escala_), dados.config).violations


def _politicas_se_alocar(
    semente: int, employee_id: EmployeeId, demand_id: ShiftDemandId
) -> tuple[PolicyKind, ...]:
    """O que a escala inteira diz de mais uma alocação sobre a proposta já gravada."""
    a_mais = AssignmentId("a-mais")
    com_ela = _aplicada(semente).assign(a_mais, demand_id, employee_id)
    return tuple(
        dict.fromkeys(
            violacao.policy
            for violacao in _violacoes(semente, com_ela)
            if a_mais in violacao.assignment_ids
        )
    )


def _na_faixa(escala_: Schedule, demand_id: ShiftDemandId) -> set[EmployeeId]:
    faixa, _ = escala_.locate_demand(demand_id)
    return {a.employee_id for demanda in faixa.demands for a in demanda.assignments}


@pytest.mark.parametrize("semente", _SEMENTES)
def test_nenhuma_alocacao_sugerida_viola_politica_alguma(semente: int) -> None:
    antes = {v.key for v in _violacoes(semente, _semana(semente).context.schedule)}
    depois = _violacoes(semente, _aplicada(semente))

    assert [v for v in depois if any(a.startswith("nova-") for a in v.assignment_ids)] == []
    assert {v.key for v in depois if v.mode is EnforcementMode.BLOCK} <= antes


@pytest.mark.parametrize("semente", _SEMENTES)
def test_cada_vaga_e_coberta_ou_relatada_sem_passar_do_alvo(semente: int) -> None:
    dados, proposta = _semana(semente), _proposta(semente)
    ativos = {fato.employee_id for fato in dados.context.active_facts}
    novas = Counter(a.demand_id for a in proposta.allocations)
    abertas = {d.demand_id: d.missing for d in proposta.uncovered}

    assert all(falta > 0 for falta in abertas.values())
    for faixa in dados.context.schedule.bands:
        for demanda in faixa.demands:
            cobertas = sum(1 for a in demanda.assignments if a.employee_id in ativos)
            falta = max(0, demanda.quantity.value - cobertas)
            assert novas[demanda.id] + abertas.get(demanda.id, 0) == falta


@pytest.mark.parametrize("semente", _SEMENTES)
def test_so_registro_ativo_com_a_funcao_e_dentro_da_carga(semente: int) -> None:
    dados, proposta, aplicada = _semana(semente), _proposta(semente), _aplicada(semente)
    fatos_por_id = {fato.employee_id: fato for fato in dados.context.active_facts}
    contexto_final = dataclasses.replace(dados.context, schedule=aplicada)
    minutos: Counter[EmployeeId] = Counter()
    for vista in contexto_final.allocations:
        minutos[vista.employee_id] += vista.worked_minutes * vista.counts_toward_workload

    for alocacao in proposta.allocations:
        fato = fatos_por_id[alocacao.employee_id]
        _, demanda = aplicada.locate_demand(alocacao.demand_id)
        assert demanda.job_function_id in fato.job_function_ids
        if fato.contracted_weekly_hours is not None:
            assert minutos[fato.employee_id] <= fato.contracted_weekly_hours * 60


@pytest.mark.parametrize("semente", _SEMENTES)
def test_sob_demanda_so_entra_onde_nenhum_fixo_podia(semente: int) -> None:
    dados, proposta, aplicada = _semana(semente), _proposta(semente), _aplicada(semente)
    fatos_por_id = {fato.employee_id: fato for fato in dados.context.active_facts}
    for alocacao in proposta.allocations:
        if fatos_por_id[alocacao.employee_id].contracted_weekly_hours is not None:
            continue
        _, demanda = aplicada.locate_demand(alocacao.demand_id)
        ocupados = _na_faixa(aplicada, alocacao.demand_id)
        for fato in fatos_por_id.values():
            if (
                fato.contracted_weekly_hours is None
                or demanda.job_function_id not in fato.job_function_ids
                or fato.employee_id in ocupados
            ):
                continue
            politicas = set(_politicas_se_alocar(semente, fato.employee_id, demanda.id))
            assert politicas - {PolicyKind.OVER_COVERAGE}


@pytest.mark.parametrize("semente", _SEMENTES)
def test_vaga_aberta_traz_o_motivo_de_cada_registro_com_a_funcao(semente: int) -> None:
    """Vale nos dois sentidos: ninguém que podia ficou de fora, e o motivo é o do avaliador."""
    dados, aplicada = _semana(semente), _aplicada(semente)
    for descoberta in _proposta(semente).uncovered:
        _, demanda = aplicada.locate_demand(descoberta.demand_id)
        com_funcao = {
            fato.employee_id
            for fato in dados.context.active_facts
            if demanda.job_function_id in fato.job_function_ids
        }
        nela = {a.employee_id for a in demanda.assignments}
        ocupados = _na_faixa(aplicada, demanda.id)

        assert (descoberta.reason is UncoveredReason.NO_ACTIVE_HOLDER) == (not com_funcao)
        assert [i.employee_id for i in descoberta.impediments] == sorted(com_funcao - nela)
        for impedimento in descoberta.impediments:
            assert impedimento.already_in_band == (impedimento.employee_id in ocupados)
            if impedimento.already_in_band:
                assert impedimento.policies == ()
                continue
            assert impedimento.policies
            assert impedimento.policies == _politicas_se_alocar(
                semente, impedimento.employee_id, demanda.id
            )


@pytest.mark.parametrize("semente", _SEMENTES)
def test_mesma_entrada_mesma_saida_em_qualquer_ordem(semente: int) -> None:
    dados = _semana(semente)
    rng = random.Random(semente)

    def embaralhar[T](itens: tuple[T, ...]) -> tuple[T, ...]:
        return tuple(rng.sample(itens, len(itens)))

    raiz = dados.context.schedule
    embaralhada = dataclasses.replace(
        raiz,
        bands=embaralhar(
            tuple(faixa.with_demands(embaralhar(faixa.demands)) for faixa in raiz.bands)
        ),
    )
    outro = dataclasses.replace(
        dados,
        context=dataclasses.replace(
            dados.context, schedule=embaralhada, facts=embaralhar(dados.context.facts)
        ),
        preferences=embaralhar(dados.preferences),
        history=embaralhar(dados.history),
    )

    assert propor(dados) == _proposta(semente)
    assert propor(outro) == _proposta(semente)


def test_as_semanas_exercitam_todos_os_ramos() -> None:
    propostas = [_proposta(semente) for semente in _SEMENTES]
    descobertas = [d for proposta in propostas for d in proposta.uncovered]
    impedimentos = [i for d in descobertas for i in d.impediments]
    sob_demanda = {
        (semente, fato.employee_id)
        for semente in _SEMENTES
        for fato in _semana(semente).context.active_facts
        if fato.contracted_weekly_hours is None
    }

    assert all(proposta.allocations for proposta in propostas)
    assert any(
        (semente, a.employee_id) in sob_demanda
        for semente, proposta in enumerate(propostas)
        for a in proposta.allocations
    )
    assert any(i.already_in_band for i in impedimentos)
    assert {politica for i in impedimentos for politica in i.policies} >= {
        PolicyKind.OVERLAP,
        PolicyKind.UNAVAILABILITY,
        PolicyKind.REST_BETWEEN_SHIFTS,
        PolicyKind.DAILY_CAP,
        PolicyKind.WEEKLY_CAP,
        PolicyKind.WORKLOAD,
    }


def test_semana_cheia_de_quadro_grande_cabe_numa_requisicao() -> None:
    """Dezenas de pessoas (ASSUM-5) e centenas de vagas, com teto folgado.

    Medido em 2026-12-28: 1,4 s para 60 pessoas e 252 vagas. O teto só pega regressão de
    ordem de grandeza.
    """
    equipe = [
        fatos(
            f"f{indice:02}",
            funcoes=[_FUNCOES[indice % 3], _FUNCOES[(indice + indice % 2) % 3]],
            horas=None if indice % 5 == 0 else Decimal(44),
        )
        for indice in range(60)
    ]
    vagas = [
        Vaga(
            f"d{dia}-{inicio}-{funcao}",
            em(dia, inicio),
            em(dia, 0) + timedelta(hours=fim),
            3,
            funcao,
            60,
        )
        for dia in range(7)
        for inicio, fim in _FAIXAS
        for funcao in _FUNCOES
    ]
    nomes = [str(fato.employee_id) for fato in equipe]
    vizinhas = {
        semana: escala(
            _sortear_turnos(random.Random(semana), nomes, semana, 250),
            schedule_id=f"w{semana}",
            first_day=em(7 * semana, 0).date(),
        )
        for semana in (-1, 1)
    }
    dados = pedido(vagas, equipe, historico=[vizinhas[-1]], previous=vizinhas[-1], next=vizinhas[1])

    inicio_da_medida = time.perf_counter()
    proposta = propor(dados)
    duracao = time.perf_counter() - inicio_da_medida

    assert len(proposta.allocations) >= _MINIMO_DE_ALOCACOES
    assert duracao < _TETO_EM_SEGUNDOS
