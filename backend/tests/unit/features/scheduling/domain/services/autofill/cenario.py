"""Cenários do auto-preenchimento — sobre os construtores dos testes de validação.

`Vaga` é uma demanda vazia; `Turno` (do cenário da 4.2) é o que o gerente já alocou. As
faixas dos testes começam depois das 05:00: antes do corte elas pertencem ao dia anterior.
"""

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal

from restaurant_hub.features.scheduling.domain.entities.schedule import Schedule
from restaurant_hub.features.scheduling.domain.services.autofill.autofill_request import (
    AutofillRequest,
    DeclaredPreference,
)
from restaurant_hub.features.scheduling.domain.services.autofill.autofill_strategy_protocol import (
    AutofillStrategy,
)
from restaurant_hub.features.scheduling.domain.services.autofill.greedy_fairness_strategy import (
    GreedyFairnessStrategy,
)
from restaurant_hub.features.scheduling.domain.value_objects.autofill_proposal import (
    AutofillProposal,
)
from restaurant_hub.features.scheduling.domain.value_objects.day_part import (
    DayPart,
    DayPartMap,
)
from restaurant_hub.features.scheduling.domain.value_objects.demand_quantity import (
    DemandQuantity,
)
from restaurant_hub.features.scheduling.domain.value_objects.employee_facts import EmployeeFacts
from restaurant_hub.features.scheduling.domain.value_objects.identifiers import (
    AssignmentId,
    JobFunctionId,
    ShiftBandId,
    ShiftDemandId,
)
from restaurant_hub.features.scheduling.domain.value_objects.time_range import TimeRange
from restaurant_hub.features.scheduling.domain.value_objects.validation_config import (
    ValidationConfig,
)
from tests.unit.features.scheduling.domain.services.validation.scenario import (
    COZINHEIRO,
    SEGUNDA,
    Turno,
    contexto,
    escala,
)

INTEGRAL = Decimal(44)


@dataclass(frozen=True)
class Vaga:
    """Uma demanda de `n` pessoas numa faixa."""

    nome: str
    start: datetime
    end: datetime
    n: int = 1
    function: JobFunctionId = COZINHEIRO
    band_break: int = 0


def com_vagas(raiz: Schedule, vagas: Iterable[Vaga]) -> Schedule:
    """A escala com as demandas dadas; a de mesma faixa e função troca o alvo."""
    for vaga in vagas:
        chave = (vaga.start, vaga.end)
        faixa = next((b for b in raiz.bands if b.time_range.hours_key == chave), None)
        if faixa is None:
            faixa_id = ShiftBandId(f"{raiz.id}-b-{vaga.nome}")
            raiz = raiz.enable_band(faixa_id, TimeRange(*chave, vaga.band_break))
            faixa = raiz.band(faixa_id)
        existente = next((d for d in faixa.demands if d.job_function_id == vaga.function), None)
        if existente is not None:
            raiz = raiz.change_demand_quantity(existente.id, DemandQuantity(vaga.n))
            continue
        raiz = raiz.declare_demand(
            ShiftDemandId(vaga.nome), faixa.id, vaga.function, DemandQuantity(vaga.n)
        )
    return raiz


def pedido(  # noqa: PLR0913
    vagas: Iterable[Vaga],
    equipe: Iterable[EmployeeFacts],
    *,
    alocados: Iterable[Turno] = (),
    preferencias: Mapping[str, Iterable[DayPart]] | None = None,
    historico: Iterable[Schedule] = (),
    config: ValidationConfig | None = None,
    previous: Schedule | None = None,
    next: Schedule | None = None,
    first_day: date = SEGUNDA,
) -> AutofillRequest:
    """O pedido completo; sem preferência declarada o registro é indiferente."""
    raiz = com_vagas(escala(alocados, first_day=first_day), vagas)
    ctx = contexto(raiz, *equipe, previous=previous, next=next)
    declaradas = preferencias or {}
    return AutofillRequest(
        context=ctx,
        config=config or ValidationConfig.default(),
        preferences=tuple(
            DeclaredPreference(
                fato.employee_id,
                frozenset(declaradas[fato.employee_id]) if fato.employee_id in declaradas else None,
            )
            for fato in ctx.active_facts
        ),
        history=tuple(historico),
        day_parts=DayPartMap.default(),
    )


_ESTRATEGIA: AutofillStrategy = GreedyFairnessStrategy()
"""Anotada com o protocolo: o mypy confere a conformidade da estratégia da v1."""


def propor(pedido_: AutofillRequest) -> AutofillProposal:
    return _ESTRATEGIA.propose(pedido_)


def por_vaga(proposta: AutofillProposal) -> dict[str, list[str]]:
    """`{demanda: [registros]}` das alocações sugeridas."""
    resultado: dict[str, list[str]] = {}
    for alocacao in proposta.allocations:
        resultado.setdefault(str(alocacao.demand_id), []).append(str(alocacao.employee_id))
    return resultado


def aplicar(raiz: Schedule, proposta: AutofillProposal) -> Schedule:
    """A escala com a proposta gravada, pela API pública da raiz."""
    for indice, alocacao in enumerate(proposta.allocations):
        raiz = raiz.assign(AssignmentId(f"nova-{indice}"), alocacao.demand_id, alocacao.employee_id)
    return raiz
