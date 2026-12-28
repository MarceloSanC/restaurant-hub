"""Insumo do auto-preenchimento — o contexto do avaliador mais preferência e histórico.

Reaproveita `EvaluationContext` (escala, vizinhas e fatos do quadro), já validado, e
acrescenta o que nenhuma política lê: a preferência de turno e as escalas passadas, base do
rodízio. **Fail-closed** como o contexto: preferência esquecida ou escala de outra unidade é
recusa, não silêncio.
"""

from dataclasses import dataclass

from restaurant_hub.features.scheduling.domain.entities.schedule import Schedule
from restaurant_hub.features.scheduling.domain.exceptions.errors import (
    InvalidEvaluationInputError,
)
from restaurant_hub.features.scheduling.domain.services.validation.context import (
    EvaluationContext,
)
from restaurant_hub.features.scheduling.domain.value_objects.day_part import (
    DayPart,
    DayPartMap,
)
from restaurant_hub.features.scheduling.domain.value_objects.identifiers import EmployeeId
from restaurant_hub.features.scheduling.domain.value_objects.validation_config import (
    ValidationConfig,
)


@dataclass(frozen=True)
class DeclaredPreference:
    """A preferência de turno de um registro.

    Attributes:
        employee_id: o registro.
        periods: os períodos preferidos, nunca vazio; `None` = indiferente (ADR 3.1.0004).
    """

    employee_id: EmployeeId
    periods: frozenset[DayPart] | None

    def __post_init__(self) -> None:
        if self.periods is not None and not self.periods:
            raise InvalidEvaluationInputError("preferência de turno declarada não pode ser vazia")


@dataclass(frozen=True)
class AutofillRequest:
    """O que a estratégia recebe.

    Attributes:
        context: a escala a completar, as vizinhas e os fatos — com **todo** o quadro ativo,
            que são os candidatos.
        config: a configuração de validação do restaurante.
        preferences: exatamente uma por registro ativo dos fatos.
        history: escalas passadas da mesma unidade. Inclui a imediatamente anterior, se ela
            deve contar para o rodízio: `context.previous` só serve às políticas.
        day_parts: o mapa período nomeado → horas.
    """

    context: EvaluationContext
    config: ValidationConfig
    preferences: tuple[DeclaredPreference, ...]
    history: tuple[Schedule, ...]
    day_parts: DayPartMap

    def __post_init__(self) -> None:
        declared = sorted(preference.employee_id for preference in self.preferences)
        if declared != sorted(facts.employee_id for facts in self.context.active_facts):
            raise InvalidEvaluationInputError(
                "o auto-preenchimento pede uma preferência por registro ativo, sem sobra"
            )
        target = self.context.schedule
        if len({past.id for past in self.history}) != len(self.history):
            raise InvalidEvaluationInputError("escala repetida no histórico")
        for past in self.history:
            if (past.tenant_id, past.unit_id) != (target.tenant_id, target.unit_id):
                raise InvalidEvaluationInputError(
                    f"escala do histórico {past.id!r} de outro tenant ou unidade"
                )
            if past.period.last_day >= target.period.first_day:
                raise InvalidEvaluationInputError(
                    f"escala do histórico {past.id!r} não é anterior à escala a completar"
                )
