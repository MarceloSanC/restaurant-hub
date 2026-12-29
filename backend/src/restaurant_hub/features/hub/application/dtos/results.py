"""Resultados do BC hub. O painel é value object do domínio e viaja como está (LAYOUT §7)."""

from dataclasses import dataclass
from datetime import date, datetime

from restaurant_hub.features.hub.domain.value_objects.facts import UnitRef
from restaurant_hub.features.hub.domain.value_objects.unit_panel import UnitPanel


@dataclass(frozen=True)
class UnitOverviewResult:
    """Uma unidade que entrou, com o que se sabe dela.

    Attributes:
        has_clock: tem relógio de ponto configurado.
        covered_until: até quando as marcações chegaram; `None` = não se sabe, e nada é falta.
        last_synced_at: a leitura mais recente do relógio; `None` se nunca houve.
    """

    unit: UnitRef
    has_clock: bool
    covered_until: datetime | None
    last_synced_at: datetime | None
    panel: UnitPanel


@dataclass(frozen=True)
class HubOverviewResult:
    """Os painéis, uma entrada por unidade que entrou, por nome."""

    first_day: date
    last_day: date
    units: tuple[UnitOverviewResult, ...]
