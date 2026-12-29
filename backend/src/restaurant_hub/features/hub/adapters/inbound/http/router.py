"""Rota HTTP do BC hub (Stage 8.2, ADR 8.2.0001).

Adapter fino: valida o identificador, chama o use case e mapeia o result. A unidade vem na query, e
não no path, porque o alvo pode ser a Unidade Geral, que não é uma unidade. O restaurante é sempre
o do ator (ADR 0.0.0005).
"""

from datetime import date
from typing import Annotated, Final

from fastapi import APIRouter, Depends, Query

from restaurant_hub.features.hub.adapters.inbound.http.dependencies import (
    CurrentActor,
    not_wired,
    validate_identifier,
)
from restaurant_hub.features.hub.adapters.inbound.http.schemas import HubOverviewResponse
from restaurant_hub.features.hub.application.dtos.queries import GetHubOverviewQuery
from restaurant_hub.features.hub.application.use_cases.get_hub_overview import (
    GetHubOverviewUseCase,
)
from restaurant_hub.features.hub.domain.value_objects.identifiers import UnitId

router = APIRouter(tags=["hub"])

# O valor de `unit_id` que pede a Unidade Geral. Id de unidade é UUID: não colide.
GENERAL_UNIT: Final = "general"


def _get_get_hub_overview() -> GetHubOverviewUseCase:
    not_wired("hub_get_hub_overview")


@router.get("/hub/overview", response_model=HubOverviewResponse)
def get_hub_overview(
    unit_id: Annotated[
        str, Query(description="O id de uma unidade, ou `general` para todas as que você enxerga.")
    ],
    first_day: date,
    last_day: date,
    actor: CurrentActor,
    use_case: Annotated[GetHubOverviewUseCase, Depends(_get_get_hub_overview)],
) -> HubOverviewResponse:
    """Os painéis da operação em até 42 dias: cobertura, horas, extras e ponto."""
    unit = validate_identifier(unit_id, entity="unidade")
    result = use_case.execute(
        GetHubOverviewQuery(
            actor=actor,
            unit_id=None if unit == GENERAL_UNIT else UnitId(unit),
            first_day=first_day,
            last_day=last_day,
        )
    )
    return HubOverviewResponse.from_result(result)
