"""Value objects do resultado do auto-preenchimento — a proposta e o que ficou descoberto.

A proposta **não aplica nada** nem gera id de alocação (o id vem de quem publica, ADR
4.3.0004): diz quem ocupa qual demanda. O que falta sai por demanda, com o motivo em
códigos — sem texto livre, a mensagem é da borda, como na `Violation`.
"""

from dataclasses import dataclass
from enum import StrEnum

from restaurant_hub.features.scheduling.domain.value_objects.identifiers import (
    EmployeeId,
    ShiftDemandId,
)
from restaurant_hub.features.scheduling.domain.value_objects.validation_config import PolicyKind


class UncoveredReason(StrEnum):
    """Por que a demanda ficou com vaga: ninguém exerce a função, ou quem exerce não pode."""

    NO_ACTIVE_HOLDER = "no_active_holder"
    HOLDERS_IMPEDED = "holders_impeded"


@dataclass(frozen=True)
class ProposedAllocation:
    """Uma alocação sugerida — conta para a carga e herda o intervalo da faixa.

    Attributes:
        demand_id: a demanda cuja vaga é ocupada.
        employee_id: o registro sugerido; no máximo uma vez por faixa.
    """

    demand_id: ShiftDemandId
    employee_id: EmployeeId


@dataclass(frozen=True)
class CandidateImpediment:
    """Por que um registro ativo, com a função, não cobre a vaga.

    Attributes:
        employee_id: o registro.
        already_in_band: se já ocupa uma vaga da mesma faixa (ADR 4.1.0012).
        policies: as políticas que a alocação violaria, na ordem de `PolicyKind`; vazia
            só quando `already_in_band`.
    """

    employee_id: EmployeeId
    already_in_band: bool
    policies: tuple[PolicyKind, ...]


@dataclass(frozen=True)
class UncoveredDemand:
    """Uma demanda que a proposta não completa.

    Attributes:
        demand_id: a demanda.
        missing: quantas vagas seguem abertas; `> 0`.
        reason: o motivo resumido.
        impediments: um por registro ativo com a função que **não** está nesta demanda,
            por id; vazio se todos já estão nela ou se ninguém tem a função.
    """

    demand_id: ShiftDemandId
    missing: int
    reason: UncoveredReason
    impediments: tuple[CandidateImpediment, ...]


@dataclass(frozen=True)
class AutofillProposal:
    """O que a estratégia sugere para completar a escala.

    Attributes:
        allocations: as alocações novas, por início da faixa, demanda e registro.
        uncovered: as demandas com vaga aberta, na mesma ordem.
    """

    allocations: tuple[ProposedAllocation, ...]
    uncovered: tuple[UncoveredDemand, ...]
