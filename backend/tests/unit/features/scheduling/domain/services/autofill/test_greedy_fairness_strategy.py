"""Cenários de referência da estratégia gulosa (ADR 5.1.0001; issue #326)."""

from decimal import Decimal

import pytest

from restaurant_hub.features.scheduling.domain.entities.schedule import Schedule
from restaurant_hub.features.scheduling.domain.value_objects.autofill_proposal import (
    CandidateImpediment,
    UncoveredDemand,
    UncoveredReason,
)
from restaurant_hub.features.scheduling.domain.value_objects.day_part import DayPart
from restaurant_hub.features.scheduling.domain.value_objects.employee_facts import EmployeeFacts
from restaurant_hub.features.scheduling.domain.value_objects.identifiers import (
    EmployeeId,
    ShiftDemandId,
)
from restaurant_hub.features.scheduling.domain.value_objects.validation_config import (
    EnforcementMode,
    PolicyKind,
    PolicyRule,
    WorkloadDirection,
)
from tests.unit.features.scheduling.domain.services.autofill.cenario import (
    INTEGRAL,
    Vaga,
    pedido,
    por_vaga,
    propor,
)
from tests.unit.features.scheduling.domain.services.validation.scenario import (
    ATENDENTE,
    COZINHEIRO,
    Turno,
    config,
    em,
    escala,
    fatos,
)

pytestmark = pytest.mark.unit

_DESLIGADA = PolicyRule(enabled=False, mode=EnforcementMode.WARN)
_SABADO = 5


def _almoco(nome: str, dia: int, n: int = 1) -> Vaga:
    return Vaga(nome, em(dia, 10), em(dia, 16), n)


def _jantar(nome: str, dia: int, n: int = 1) -> Vaga:
    return Vaga(nome, em(dia, 17), em(dia, 23), n)


def _semana_passada(semanas: int, *turnos: tuple[str, int]) -> Schedule:
    """Escala de `semanas` atrás, com `(registro, dia)` no almoço."""
    base = -7 * semanas
    return escala(
        [Turno(quem, em(base + dia, 10), em(base + dia, 16)) for quem, dia in turnos],
        schedule_id=f"h{semanas}",
        first_day=em(base, 0).date(),
    )


def _impedido(
    quem: str, *politicas: PolicyKind, already_in_band: bool = False
) -> CandidateImpediment:
    return CandidateImpediment(EmployeeId(quem), already_in_band, politicas)


# --- fixos primeiro, sob demanda como transbordo ----------------------------------------


def test_fixo_vem_antes_de_sob_demanda_mesmo_com_id_maior() -> None:
    proposta = propor(
        pedido([_almoco("v", 1)], [fatos("a-extra"), fatos("z-fixo", horas=INTEGRAL)])
    )

    assert por_vaga(proposta) == {"v": ["z-fixo"]}


def test_fixo_contra_a_preferencia_ainda_vem_antes_do_sob_demanda() -> None:
    proposta = propor(
        pedido(
            [_almoco("v", 1)],
            [fatos("a-extra"), fatos("z-fixo", horas=INTEGRAL)],
            preferencias={"z-fixo": [DayPart.NIGHT], "a-extra": [DayPart.MORNING]},
        )
    )

    assert por_vaga(proposta) == {"v": ["z-fixo"]}


@pytest.mark.parametrize("workload", [_DESLIGADA, PolicyRule(True, EnforcementMode.WARN)])
@pytest.mark.parametrize("direcao", list(WorkloadDirection))
def test_sob_demanda_entra_quando_a_carga_do_fixo_acaba(
    workload: PolicyRule, direcao: WorkloadDirection
) -> None:
    """A carga limita o fixo até com a política desligada: é ela que define o transbordo."""
    proposta = propor(
        pedido(
            [_almoco(f"v{dia}", dia) for dia in range(4)],
            [fatos("extra"), fatos("fixo", horas=Decimal("12.5"))],
            config=config(workload=workload, workload_direction=direcao),
        )
    )

    assert por_vaga(proposta) == {"v0": ["fixo"], "v1": ["fixo"], "v2": ["extra"], "v3": ["extra"]}


def test_tolerancia_da_carga_configurada_vale() -> None:
    vagas = [_almoco(f"v{dia}", dia) for dia in range(2)]
    equipe = [fatos("fixo", horas=Decimal(11))]

    assert por_vaga(propor(pedido(vagas, equipe))) == {"v0": ["fixo"]}
    com_folga = pedido(vagas, equipe, config=config(workload_tolerance_minutes=60))
    assert por_vaga(propor(com_folga)) == {"v0": ["fixo"], "v1": ["fixo"]}


# --- preferência e carga ----------------------------------------------------------------


@pytest.mark.parametrize(
    ("preferencias", "escolhido"),
    [
        ({"ana": [DayPart.MORNING]}, "bia"),
        ({"ana": [DayPart.MORNING], "bia": [DayPart.OVERNIGHT]}, "ana"),
        ({"bia": [DayPart.NIGHT]}, "bia"),
        ({"bia": [DayPart.MORNING, DayPart.NIGHT]}, "bia"),
        ({}, "ana"),
    ],
)
def test_preferencia_que_casa_antes_de_indiferente_antes_de_contraria(
    preferencias: dict[str, list[DayPart]], escolhido: str
) -> None:
    equipe = [fatos("ana", horas=INTEGRAL), fatos("bia", horas=INTEGRAL)]

    proposta = propor(pedido([_jantar("v", 1)], equipe, preferencias=preferencias))

    assert por_vaga(proposta) == {"v": [escolhido]}


def test_preferencia_nao_deixa_vaga_aberta() -> None:
    proposta = propor(
        pedido([_jantar("v", 1)], [fatos("ana")], preferencias={"ana": [DayPart.MORNING]})
    )

    assert por_vaga(proposta) == {"v": ["ana"]}


def test_carga_dos_fixos_enche_em_proporcao_ao_contrato() -> None:
    """6h são metade de 12h e um quarto de 24h: quem tem contrato maior recebe mais."""
    proposta = propor(
        pedido(
            [_almoco(f"v{dia}", dia) for dia in range(4)],
            [fatos("ana", horas=Decimal(12)), fatos("bia", horas=Decimal(24))],
        )
    )

    escolhas = por_vaga(proposta)
    assert escolhas == {"v0": ["ana"], "v1": ["bia"], "v2": ["bia"], "v3": ["ana"]}


def test_sob_demanda_dividem_as_horas_e_as_ja_alocadas_contam() -> None:
    proposta = propor(
        pedido(
            [_almoco("v1", 1), _almoco("v2", 2)],
            [fatos("ana"), fatos("bia"), fatos("cida", funcoes=[ATENDENTE])],
            alocados=[Turno("ana", em(0, 10), em(0, 22), band_break=60)],
        )
    )

    assert por_vaga(proposta) == {"v1": ["bia"], "v2": ["bia"]}


# --- justiça ----------------------------------------------------------------------------


def test_fim_de_semana_vai_para_quem_trabalhou_menos_fins_de_semana() -> None:
    equipe = [fatos("ana", horas=INTEGRAL), fatos("bia", horas=INTEGRAL)]
    historico = [
        _semana_passada(1, ("ana", _SABADO), ("bia", 1)),
        _semana_passada(2, ("ana", 1), ("bia", 1)),
    ]

    proposta = propor(pedido([_almoco("sab", _SABADO)], equipe, historico=historico))

    assert por_vaga(proposta) == {"sab": ["bia"]}


def test_o_rodizio_conta_o_turno_ruim_dado_na_propria_proposta() -> None:
    """A Ana pega o sábado; no domingo ela tem menos carga, mas já pagou o seu."""
    proposta = propor(
        pedido(
            [_almoco("sab", _SABADO), _almoco("dom", _SABADO + 1)],
            [fatos("ana", horas=INTEGRAL), fatos("bia", horas=INTEGRAL)],
            alocados=[Turno("bia", em(dia, 10), em(dia, 19)) for dia in (0, 1)],
        )
    )

    assert por_vaga(proposta) == {"sab": ["ana"], "dom": ["bia"]}


def test_em_dia_comum_o_historico_nao_pesa() -> None:
    equipe = [fatos("ana", horas=INTEGRAL), fatos("bia", horas=INTEGRAL)]

    proposta = propor(
        pedido([_almoco("ter", 1)], equipe, historico=[_semana_passada(1, ("ana", _SABADO))])
    )

    assert por_vaga(proposta) == {"ter": ["ana"]}


def test_em_turno_ruim_o_rodizio_vem_antes_da_preferencia_que_casa() -> None:
    """Quem declara preferência não herda todos os fins de semana."""
    proposta = propor(
        pedido(
            [_almoco("sab", _SABADO)],
            [fatos("ana", horas=INTEGRAL), fatos("bia", horas=INTEGRAL)],
            preferencias={"ana": [DayPart.AFTERNOON]},
            historico=[_semana_passada(1, ("ana", _SABADO), ("bia", 1))],
        )
    )

    assert por_vaga(proposta) == {"sab": ["bia"]}


def test_em_turno_ruim_a_preferencia_contraria_ainda_pesa_mais_que_o_rodizio() -> None:
    proposta = propor(
        pedido(
            [_almoco("sab", _SABADO)],
            [fatos("ana", horas=INTEGRAL), fatos("bia", horas=INTEGRAL)],
            preferencias={"bia": [DayPart.NIGHT]},
            historico=[_semana_passada(1, ("ana", _SABADO), ("bia", 1))],
        )
    )

    assert por_vaga(proposta) == {"sab": ["ana"]}


def test_quatro_semanas_seguidas_revezam_o_sabado() -> None:
    """O rodízio fecha o ciclo: cada um dos quatro pega um sábado antes de alguém repetir."""
    nomes = ["ana", "bia", "cida", "duda"]
    historico: list[Schedule] = []
    escolhidos: list[str] = []
    for semanas in range(4, 0, -1):
        base = -7 * semanas
        primeiro = em(base, 0).date()
        equipe = [fatos(nome, horas=INTEGRAL) for nome in nomes]
        vaga = Vaga("sab", em(base + _SABADO, 10), em(base + _SABADO, 16))
        proposta = propor(pedido([vaga], equipe, historico=historico, first_day=primeiro))
        (escolhido,) = por_vaga(proposta)["sab"]
        escolhidos.append(escolhido)
        historico.append(
            _semana_passada(semanas, (escolhido, _SABADO), *[(nome, 1) for nome in nomes])
        )

    assert sorted(escolhidos) == nomes


def test_fim_de_semana_e_preenchido_antes_de_a_carga_acabar() -> None:
    proposta = propor(
        pedido([_almoco(f"v{dia}", dia) for dia in range(7)], [fatos("ana", horas=Decimal(12))])
    )

    assert por_vaga(proposta) == {"v5": ["ana"], "v6": ["ana"]}


# --- ordem das vagas --------------------------------------------------------------------


def test_vaga_com_menos_folga_e_preenchida_primeiro() -> None:
    """Só a Ana pode na quinta; a ordem cronológica gastaria a carga dela na segunda."""
    equipe = [
        fatos("ana", horas=Decimal(6)),
        fatos("bia", horas=Decimal(6), indisponivel=[(em(3, 0), em(4, 0))]),
    ]

    proposta = propor(pedido([_almoco("seg", 0), _almoco("qui", 3)], equipe))

    assert por_vaga(proposta) == {"seg": ["bia"], "qui": ["ana"]}
    assert proposta.uncovered == ()


def test_folga_desconta_as_vagas_pedidas() -> None:
    """Dois candidatos para duas vagas é mais apertado que dois para uma."""
    equipe = [fatos("ana", horas=Decimal(6)), fatos("bia", horas=Decimal(6))]

    proposta = propor(pedido([_almoco("seg", 0), _almoco("ter", 1, n=2)], equipe))

    assert por_vaga(proposta) == {"ter": ["ana", "bia"]}


# --- o que o gerente já fez -------------------------------------------------------------


def test_so_preenche_o_que_falta_e_conta_a_carga_ja_alocada() -> None:
    proposta = propor(
        pedido(
            [Vaga("seg", em(0, 10), em(0, 16), n=2), _almoco("ter", 1)],
            [fatos("ana", horas=Decimal(6)), fatos("bia", horas=INTEGRAL)],
            alocados=[Turno("ana", em(0, 10), em(0, 16))],
        )
    )

    assert por_vaga(proposta) == {"s-b0-cozinheiro": ["bia"], "ter": ["bia"]}


def test_demanda_ja_no_alvo_ou_acima_nao_recebe_ninguem() -> None:
    proposta = propor(
        pedido(
            [Vaga("seg", em(0, 10), em(0, 16), n=1)],
            [fatos("ana"), fatos("bia"), fatos("cida")],
            alocados=[Turno("ana", em(0, 10), em(0, 16)), Turno("bia", em(0, 10), em(0, 16))],
        )
    )

    assert (proposta.allocations, proposta.uncovered) == ((), ())


def test_alocado_desligado_nao_cobre_a_vaga() -> None:
    proposta = propor(
        pedido(
            [Vaga("seg", em(0, 10), em(0, 16), n=1)],
            [fatos("ana", ativo=False), fatos("bia")],
            alocados=[Turno("ana", em(0, 10), em(0, 16))],
        )
    )

    assert por_vaga(proposta) == {"s-b0-cozinheiro": ["bia"]}


def test_aviso_ja_aceito_pelo_gerente_nao_impede_nem_e_agravado() -> None:
    """Descanso curto entre segunda e terça já existe; o sábado não tem nada com isso."""
    proposta = propor(
        pedido(
            [_almoco("sab", _SABADO), _jantar("ter", 1)],
            [fatos("ana")],
            alocados=[Turno("ana", em(0, 17), em(0, 23)), Turno("ana", em(1, 8), em(1, 16))],
        )
    )

    assert por_vaga(proposta) == {"sab": ["ana"]}
    assert proposta.uncovered[0].impediments == (_impedido("ana", PolicyKind.DAILY_CAP),)


# --- o que fica descoberto, e por quê ---------------------------------------------------


def _descoberta(vaga: Vaga, equipe: list[EmployeeFacts], **opcoes: object) -> UncoveredDemand:
    proposta = propor(pedido([vaga], equipe, **opcoes))  # type: ignore[arg-type]
    assert proposta.allocations == ()
    (descoberta,) = proposta.uncovered
    return descoberta


def test_sem_ninguem_ativo_na_funcao() -> None:
    equipe = [fatos("ana", funcoes=[ATENDENTE]), fatos("bia", ativo=False)]

    assert _descoberta(_almoco("v", 1, n=2), equipe) == UncoveredDemand(
        ShiftDemandId("v"), 2, UncoveredReason.NO_ACTIVE_HOLDER, ()
    )


@pytest.mark.parametrize(
    ("equipe", "opcoes", "politica"),
    [
        (
            [fatos("ana", indisponivel=[(em(1, 12), em(1, 13))])],
            {},
            PolicyKind.UNAVAILABILITY,
        ),
        ([fatos("ana", horas=Decimal(5))], {}, PolicyKind.WORKLOAD),
        ([fatos("ana")], {"config": config(daily_cap_minutes=300)}, PolicyKind.DAILY_CAP),
        ([fatos("ana")], {"config": config(weekly_cap_minutes=300)}, PolicyKind.WEEKLY_CAP),
        (
            [fatos("ana")],
            {"alocados": [Turno("ana", em(0, 18), em(1, 0))]},
            PolicyKind.REST_BETWEEN_SHIFTS,
        ),
        (
            [fatos("ana")],
            {"alocados": [Turno("ana", em(1, 15), em(1, 17))]},
            PolicyKind.OVERLAP,
        ),
        (
            [fatos("ana")],
            {
                "alocados": [Turno("ana", em(1, 15), em(1, 17))],
                "config": config(overlap=_DESLIGADA),
            },
            PolicyKind.OVERLAP,
        ),
    ],
)
def test_o_motivo_nomeia_a_politica(
    equipe: list[EmployeeFacts], opcoes: dict[str, object], politica: PolicyKind
) -> None:
    descoberta = _descoberta(_almoco("v", 1), equipe, **opcoes)

    assert descoberta.reason is UncoveredReason.HOLDERS_IMPEDED
    assert descoberta.impediments == (_impedido("ana", politica),)


def test_politica_desligada_nao_impede() -> None:
    proposta = propor(
        pedido(
            [_almoco("v", 1)],
            [fatos("ana")],
            config=config(daily_cap=_DESLIGADA, daily_cap_minutes=60),
        )
    )

    assert por_vaga(proposta) == {"v": ["ana"]}


def test_todas_as_politicas_violadas_aparecem_na_ordem_do_enum() -> None:
    descoberta = _descoberta(
        _almoco("v", 1),
        [fatos("ana", horas=Decimal(1), indisponivel=[(em(0, 0), em(7, 0))])],
        config=config(daily_cap_minutes=60),
    )

    assert descoberta.impediments == (
        _impedido("ana", PolicyKind.UNAVAILABILITY, PolicyKind.DAILY_CAP, PolicyKind.WORKLOAD),
    )


def test_quem_ja_esta_na_faixa_em_outra_funcao() -> None:
    descoberta = _descoberta(
        _almoco("v", 1),
        [fatos("ana", funcoes=[COZINHEIRO, ATENDENTE])],
        alocados=[Turno("ana", em(1, 10), em(1, 16), function=ATENDENTE)],
    )

    assert descoberta.impediments == (_impedido("ana", already_in_band=True),)


def test_quem_ja_esta_na_propria_demanda_nao_e_impedimento() -> None:
    """A demanda pede dois e só existe a Ana: falta uma vaga, e ninguém está impedido."""
    proposta = propor(pedido([_almoco("v", 1, n=2)], [fatos("ana")]))

    assert por_vaga(proposta) == {"v": ["ana"]}
    assert proposta.uncovered == (
        UncoveredDemand(ShiftDemandId("v"), 1, UncoveredReason.HOLDERS_IMPEDED, ()),
    )


def test_vizinhas_contam_para_o_descanso() -> None:
    anterior = escala(
        [Turno("ana", em(-1, 18), em(0, 2))], schedule_id="p", first_day=em(-7, 0).date()
    )
    seguinte = escala(
        [Turno("ana", em(7, 6), em(7, 12))], schedule_id="n", first_day=em(7, 0).date()
    )
    vagas = [_almoco("seg", 0), _almoco("qua", 2), _jantar("dom", 6)]

    proposta = propor(pedido(vagas, [fatos("ana")], previous=anterior, next=seguinte))

    assert por_vaga(proposta) == {"qua": ["ana"]}
    assert [d.impediments for d in proposta.uncovered] == [
        (_impedido("ana", PolicyKind.REST_BETWEEN_SHIFTS),)
    ] * 2


def test_saida_em_ordem_cronologica() -> None:
    vagas = [_almoco("c", 2, n=2), _jantar("b", 0), _almoco("a", 1), _almoco("z", 0, n=2)]

    proposta = propor(pedido(vagas, [fatos("bia"), fatos("ana")]))

    assert [(a.demand_id, a.employee_id) for a in proposta.allocations] == [
        ("z", "ana"),
        ("z", "bia"),
        ("a", "ana"),
        ("c", "ana"),
        ("c", "bia"),
    ]
    assert [d.demand_id for d in proposta.uncovered] == ["b"]
