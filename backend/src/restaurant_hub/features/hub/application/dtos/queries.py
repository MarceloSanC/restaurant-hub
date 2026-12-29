"""Queries do BC hub."""

from dataclasses import dataclass
from datetime import date

from restaurant_hub.features.hub.application.ports.out.access_guard import Actor
from restaurant_hub.features.hub.domain.value_objects.identifiers import UnitId


@dataclass(frozen=True)
class GetHubOverviewQuery:
    """Os painéis de `first_day` a `last_day`, inclusive.

    Attributes:
        unit_id: a unidade; `None` = a Unidade Geral, todas as que o ator enxerga. O restaurante
            é o do ator (ADR 0.0.0005).
    """

    actor: Actor
    unit_id: UnitId | None
    first_day: date
    last_day: date
