"""Estratégia gulosa com justiça — a heurística da v1 (ADR 5.1.0001).

Percorre as vagas em ordem fixa e dá cada uma ao melhor registro que o `AllocationJudge`
admite, sem voltar atrás. Não é ótima: pode deixar aberta uma vaga que outra combinação
cobriria.

**Ordem das vagas:** menor folga (admitidos no início menos vagas a preencher), depois mais
pontos de turno ruim — senão a carga dos fixos acabaria antes do fim de semana —, depois
início, fim e id da demanda.

**Escolha do registro** (o menor vence): jornada fixa antes de sob demanda; não contrariar a
preferência declarada; em turno ruim, a menor taxa de turnos ruins; preferência que casa
antes de indiferente; menor carga já preenchida; id do registro.
"""

from collections import Counter
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import datetime
from fractions import Fraction

from restaurant_hub.features.scheduling.domain.entities.shift_band import ShiftBand
from restaurant_hub.features.scheduling.domain.entities.shift_demand import ShiftDemand
from restaurant_hub.features.scheduling.domain.services.autofill.allocation_judge import (
    AllocationJudge,
)
from restaurant_hub.features.scheduling.domain.services.autofill.autofill_request import (
    AutofillRequest,
)
from restaurant_hub.features.scheduling.domain.services.autofill.fairness_score import (
    BurdenLedger,
    burden_points,
)
from restaurant_hub.features.scheduling.domain.value_objects.autofill_proposal import (
    AutofillProposal,
    CandidateImpediment,
    ProposedAllocation,
    UncoveredDemand,
    UncoveredReason,
)
from restaurant_hub.features.scheduling.domain.value_objects.employee_facts import EmployeeFacts
from restaurant_hub.features.scheduling.domain.value_objects.identifiers import (
    EmployeeId,
    ShiftDemandId,
)

_MINUTES_PER_HOUR = 60


class GreedyFairnessStrategy:
    """`AutofillStrategy` gulosa, determinística e sem estado entre chamadas."""

    def propose(self, request: AutofillRequest) -> AutofillProposal:
        return _Run(request).propose()


@dataclass(frozen=True)
class _Opening:
    """Uma demanda abaixo do alvo, com o que a ordenação e a escolha leem dela."""

    band: ShiftBand
    demand: ShiftDemand
    missing: int
    points: int
    holders: tuple[EmployeeFacts, ...]

    @property
    def chronological_key(self) -> tuple[datetime, datetime, ShiftDemandId]:
        return (*self.band.time_range.hours_key, self.demand.id)


class _Run:
    """O estado de uma execução: o juiz, os pontos e a carga vão mudando a cada escolha."""

    def __init__(self, request: AutofillRequest) -> None:
        self._request = request
        self._schedule = request.context.schedule
        self._facts = {facts.employee_id: facts for facts in request.context.active_facts}
        self._preferences = {
            preference.employee_id: preference.periods for preference in request.preferences
        }
        self._judge = AllocationJudge(request.context, request.config)
        self._burden = BurdenLedger(self._schedule, request.history, request.day_parts)
        self._minutes: Counter[EmployeeId] = Counter()
        for view in request.context.allocations:
            if view.counts_toward_workload:
                self._minutes[view.employee_id] += view.worked_minutes

    def propose(self) -> AutofillProposal:
        openings = sorted(self._openings(), key=lambda opening: opening.chronological_key)
        filled = {
            opening.demand.id: self._fill(opening)
            for opening in sorted(openings, key=self._filling_key)
        }
        return AutofillProposal(
            allocations=tuple(
                ProposedAllocation(demand_id=opening.demand.id, employee_id=employee_id)
                for opening in openings
                for employee_id in sorted(filled[opening.demand.id])
            ),
            uncovered=tuple(
                self._uncovered(opening, opening.missing - len(filled[opening.demand.id]))
                for opening in openings
                if len(filled[opening.demand.id]) < opening.missing
            ),
        )

    def _openings(self) -> Iterator[_Opening]:
        for band in self._schedule.bands:
            day = self._schedule.operational_day_of(band)
            points = burden_points(day, band.time_range, self._request.day_parts)
            for demand in band.demands:
                # Alocação de registro desligado não cobre a vaga (ADR 4.1.0006).
                active = sum(1 for a in demand.assignments if a.employee_id in self._facts)
                if active < demand.quantity.value:
                    yield _Opening(
                        band=band,
                        demand=demand,
                        missing=demand.quantity.value - active,
                        points=points,
                        holders=tuple(
                            facts
                            for facts in self._facts.values()
                            if demand.job_function_id in facts.job_function_ids
                        ),
                    )

    def _filling_key(
        self, opening: _Opening
    ) -> tuple[int, int, tuple[datetime, datetime, ShiftDemandId]]:
        slack = len(self._admitted(opening)) - opening.missing
        return (slack, -opening.points, opening.chronological_key)

    def _admitted(self, opening: _Opening) -> list[EmployeeFacts]:
        return [
            facts
            for facts in opening.holders
            if self._judge.admits(facts.employee_id, opening.band, opening.demand)
        ]

    def _fill(self, opening: _Opening) -> list[EmployeeId]:
        """Ocupa as vagas da demanda com os melhores admitidos, até faltar vaga ou gente."""
        # Escolher um registro não muda a posição nem o veredito dos outros: uma ordenação basta.
        ranked = sorted(self._admitted(opening), key=lambda facts: self._rank(facts, opening))
        chosen = [facts.employee_id for facts in ranked[: opening.missing]]
        for employee_id in chosen:
            self._judge.accept(employee_id, opening.band, opening.demand)
            self._burden.add(employee_id, opening.points)
            self._minutes[employee_id] += opening.band.time_range.worked_minutes()
        return chosen

    def _rank(
        self, facts: EmployeeFacts, opening: _Opening
    ) -> tuple[bool, bool, Fraction, bool, Fraction, EmployeeId]:
        preferred = self._preferences[facts.employee_id]
        period = self._request.day_parts.dominant_part(opening.band.time_range)
        return (
            facts.contracted_weekly_hours is None,
            preferred is not None and period not in preferred,
            self._burden.rate(facts.employee_id) if opening.points else Fraction(0),
            preferred is None,
            self._load(facts),
            facts.employee_id,
        )

    def _load(self, facts: EmployeeFacts) -> Fraction:
        """Fração da carga já preenchida (fixo) ou minutos na semana (sob demanda)."""
        minutes = Fraction(self._minutes[facts.employee_id])
        if facts.contracted_weekly_hours is None:
            return minutes
        return minutes / (Fraction(facts.contracted_weekly_hours) * _MINUTES_PER_HOUR)

    def _uncovered(self, opening: _Opening, missing: int) -> UncoveredDemand:
        """O motivo, julgado contra a proposta **final** — a que a tela mostra."""
        impediments: list[CandidateImpediment] = []
        for employee_id in sorted(facts.employee_id for facts in opening.holders):
            held = self._judge.demand_held_in(employee_id, opening.band)
            if held == opening.demand.id:
                continue
            impediments.append(
                CandidateImpediment(
                    employee_id=employee_id,
                    already_in_band=held is not None,
                    policies=()
                    if held is not None
                    else self._judge.policies_against(employee_id, opening.band, opening.demand),
                )
            )
        return UncoveredDemand(
            demand_id=opening.demand.id,
            missing=missing,
            reason=(
                UncoveredReason.HOLDERS_IMPEDED
                if opening.holders
                else UncoveredReason.NO_ACTIVE_HOLDER
            ),
            impediments=tuple(impediments),
        )
