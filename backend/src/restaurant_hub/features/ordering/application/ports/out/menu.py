"""Port de saída: o nome e o preço que o cardápio dá a cada produto pedido.

O pedido **copia** o que este port devolve (ADR 0.0.0034 §4), então ele é consultado uma vez, na
hora de pedir, e nunca para ler um pedido já feito.

**Provisório até a Stage 11.4** (ADR 11.1.0001 §5): enquanto a fachada do cardápio não existe,
quem lança o pedido informa nome e preço, e `InformedMenu` os devolve. Quando o adapter passar a
ler a fachada de `catalog`, `informed_name` e `informed_price` saem daqui e do command.

**L-MN1** — uma entrada por seleção, na mesma ordem.
"""

from dataclasses import dataclass
from decimal import Decimal
from typing import Protocol

from restaurant_hub.features.ordering.domain.value_objects.identifiers import (
    ProductId,
    TenantId,
    UnitId,
)


@dataclass(frozen=True)
class MenuSelection:
    """O produto escolhido, com o nome e o preço que quem pediu informou."""

    product_id: ProductId
    informed_name: str
    informed_price: Decimal


@dataclass(frozen=True)
class MenuEntry:
    """O nome e o preço a copiar para o pedido; quem os valida é o domínio."""

    name: str
    unit_price: Decimal


class Menu(Protocol):
    """O cardápio de uma unidade, no instante da consulta."""

    def entries_for(
        self, tenant_id: TenantId, unit_id: UnitId, selections: tuple[MenuSelection, ...]
    ) -> tuple[MenuEntry, ...]:
        """O nome e o preço de cada produto escolhido (L-MN1)."""
        ...
