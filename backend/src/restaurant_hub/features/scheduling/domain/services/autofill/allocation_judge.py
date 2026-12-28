"""Juiz de uma alocação candidata — o avaliador da 4.2 sobre o recorte de um registro.

Nenhuma regra é reescrita: aloca o candidato num recorte da escala só com as faixas **dele**
(e das vizinhas) e pergunta ao `evaluate`. Toda política por registro lê só as alocações do
próprio registro, então o recorte dá o mesmo resultado que a escala inteira a uma fração do
custo; a sobre-cobertura, a única por demanda, é garantida por quem oferece a vaga (só há
vaga abaixo do alvo).

Uma violação impede a alocação quando **a inclui**, seja `block` ou `warn`: aceitar um aviso
é ato do gerente (ADR 4.1.0001 §1), e o que ele já aceitou não conta contra o candidato.

Duas regras valem mesmo se o restaurante as desligou (ADR 5.1.0001 §2): a sobreposição (uma
pessoa em dois lugares) e a carga contratada no sentido do excesso, que define quando os
fixos "estouram" e o sob demanda entra (overview §3).
"""

import dataclasses

from restaurant_hub.features.scheduling.domain.entities.schedule import Schedule
from restaurant_hub.features.scheduling.domain.entities.shift_band import ShiftBand
from restaurant_hub.features.scheduling.domain.entities.shift_demand import ShiftDemand
from restaurant_hub.features.scheduling.domain.services.validation.context import (
    EvaluationContext,
)
from restaurant_hub.features.scheduling.domain.services.validation.evaluator import evaluate
from restaurant_hub.features.scheduling.domain.value_objects.identifiers import (
    AssignmentId,
    EmployeeId,
    ShiftBandId,
    ShiftDemandId,
)
from restaurant_hub.features.scheduling.domain.value_objects.validation_config import (
    EnforcementMode,
    PolicyKind,
    PolicyRule,
    ValidationConfig,
    WorkloadDirection,
)

_ALWAYS_ON = PolicyRule(enabled=True, mode=EnforcementMode.BLOCK)


def _bands_of(schedule: Schedule, employee_id: EmployeeId) -> tuple[ShiftBand, ...]:
    """As faixas em que o registro está, reduzidas à demanda e à alocação dele."""
    return tuple(
        band.with_demands((dataclasses.replace(demand, assignments=(assignment,)),))
        for band in schedule.bands
        for demand in band.demands
        for assignment in demand.assignments
        if assignment.employee_id == employee_id
    )


def _only(schedule: Schedule | None, employee_id: EmployeeId) -> Schedule | None:
    if schedule is None:
        return None
    return dataclasses.replace(schedule, bands=_bands_of(schedule, employee_id))


class AllocationJudge:
    """Diz o que impede cada registro ativo de ocupar uma vaga, dado o que já foi aceito."""

    def __init__(self, context: EvaluationContext, config: ValidationConfig) -> None:
        self._schedule = context.schedule
        self._config = dataclasses.replace(
            config,
            overlap=_ALWAYS_ON,
            workload=_ALWAYS_ON,
            workload_direction=WorkloadDirection.EXCESS,
        )
        self._contexts = {
            facts.employee_id: EvaluationContext(
                schedule=dataclasses.replace(
                    context.schedule, bands=_bands_of(context.schedule, facts.employee_id)
                ),
                facts=(facts,),
                previous=_only(context.previous, facts.employee_id),
                next=_only(context.next, facts.employee_id),
            )
            for facts in context.active_facts
        }
        # O veredito depende só da faixa e do que o registro já tem: vale até ele ganhar outra.
        self._verdicts: dict[tuple[EmployeeId, ShiftBandId], tuple[PolicyKind, ...]] = {}

    def demand_held_in(self, employee_id: EmployeeId, band: ShiftBand) -> ShiftDemandId | None:
        """A demanda que o registro já ocupa na faixa — no máximo uma (ADR 4.1.0012)."""
        for own in self._contexts[employee_id].schedule.bands:
            if own.id == band.id:
                return own.demands[0].id
        return None

    def policies_against(
        self, employee_id: EmployeeId, band: ShiftBand, demand: ShiftDemand
    ) -> tuple[PolicyKind, ...]:
        """As políticas que a alocação violaria; vazio = pode. Pede registro fora da faixa."""
        key = (employee_id, band.id)
        if key not in self._verdicts:
            assignment_id = self._assignment_id(employee_id, demand)
            context = self._context_with(employee_id, band, demand)
            violated = {
                violation.policy
                for violation in evaluate(context, self._config).violations
                if assignment_id in violation.assignment_ids
            }
            self._verdicts[key] = tuple(kind for kind in PolicyKind if kind in violated)
        return self._verdicts[key]

    def admits(self, employee_id: EmployeeId, band: ShiftBand, demand: ShiftDemand) -> bool:
        """Se o registro pode ocupar uma vaga da demanda."""
        return self.demand_held_in(employee_id, band) is None and not self.policies_against(
            employee_id, band, demand
        )

    def accept(self, employee_id: EmployeeId, band: ShiftBand, demand: ShiftDemand) -> None:
        """Passa a contar a alocação nos próximos julgamentos do registro."""
        self._contexts[employee_id] = self._context_with(employee_id, band, demand)
        self._verdicts = {
            key: verdict for key, verdict in self._verdicts.items() if key[0] != employee_id
        }

    @staticmethod
    def _assignment_id(employee_id: EmployeeId, demand: ShiftDemand) -> AssignmentId:
        # Só existe dentro do juiz; quem publica gera o id de verdade.
        return AssignmentId(f"autofill:{demand.id}:{employee_id}")

    def _context_with(
        self, employee_id: EmployeeId, band: ShiftBand, demand: ShiftDemand
    ) -> EvaluationContext:
        current = self._contexts[employee_id]
        empty = band.with_demands((dataclasses.replace(demand, assignments=()),))
        schedule = dataclasses.replace(
            current.schedule, bands=(*current.schedule.bands, empty)
        ).assign(self._assignment_id(employee_id, demand), demand.id, employee_id)
        return dataclasses.replace(current, schedule=schedule)
