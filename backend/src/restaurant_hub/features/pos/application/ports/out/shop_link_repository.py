"""Port de saída: que loja do PDV é cada unidade (Stage 10.3, ADR 10.3.0002).

**As leis** (suíte de contrato, contra o fake e o Postgres):

- **L-SL1 — uma loja por unidade**: ligar de novo troca a loja da unidade.
- **L-SL2 — uma unidade por loja**, dentro do restaurante: a loja já ligada a outra unidade é
  `ShopAlreadyLinkedError`, e nada muda. A mesma venda em duas unidades contaria em dobro.
- **L-SL3 — só o próprio restaurante**: outro pode ter a mesma loja (o
  identificador é de outra conta), e não vê nem apaga a ligação deste.
- **L-SL4 — a lista vem em ordem de unidade**, por codepoint.
- **L-SL5 — `list_linked_units` atravessa os restaurantes**, em ordem de restaurante e unidade, e
  devolve só os endereços. Quem a chama é só o comando agendado (ADR 10.4.0001).
"""

from dataclasses import dataclass
from datetime import datetime
from typing import Protocol

from restaurant_hub.features.pos.domain.value_objects.identifiers import TenantId, UnitId


@dataclass(frozen=True)
class ShopLink:
    """A loja do PDV que corresponde a uma unidade.

    Attributes:
        shop_name: o nome da loja quando foi ligada, só para exibir.
    """

    unit_id: UnitId
    shop_id: str
    shop_name: str
    linked_by: str
    linked_at: datetime


@dataclass(frozen=True)
class LinkedUnit:
    """O endereço de uma unidade que tem loja."""

    tenant_id: TenantId
    unit_id: UnitId


class ShopLinkRepository(Protocol):
    """Persistência de `ShopLink`."""

    def save(self, tenant_id: TenantId, link: ShopLink) -> None:
        """Liga a unidade à loja, no lugar da anterior (L-SL1).

        Raises:
            ShopAlreadyLinkedError: a loja é de outra unidade (L-SL2).
        """
        ...

    def find_link(self, tenant_id: TenantId, unit_id: UnitId) -> ShopLink | None:
        """A ligação da unidade, ou `None`."""
        ...

    def list_links(self, tenant_id: TenantId) -> tuple[ShopLink, ...]:
        """As ligações do restaurante (L-SL4)."""
        ...

    def list_linked_units(self) -> tuple[LinkedUnit, ...]:
        """As unidades com loja, de todos os restaurantes (L-SL5)."""
        ...

    def delete(self, tenant_id: TenantId, unit_id: UnitId) -> None:
        """Desfaz a ligação, se houver."""
        ...
