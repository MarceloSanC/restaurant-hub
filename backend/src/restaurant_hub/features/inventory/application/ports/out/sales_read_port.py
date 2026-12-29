"""Port de saída: a venda do dia, que é de pos, no vocabulário de inventory.

O implementador é `adapters/out/pos/local_sales_read_adapter.py`, sobre a `SalesReadFacade` (ADR
0.0.0034). Só lê, e não autoriza: o use case já autorizou.

- **L-SR1** — o dia é o da unidade e do restaurante pedidos, de um envio só; `None` é o dia que
  ninguém importou, diferente do dia sem venda.
- **L-SR2** — um item por código do PDV, em ordem de código, com a quantidade exata.
"""

from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from typing import Protocol

from restaurant_hub.features.inventory.domain.value_objects.identifiers import TenantId, UnitId


@dataclass(frozen=True)
class SoldProduct:
    """Um código do PDV, o nome com que foi vendido e quantas porções."""

    product_code: str
    product_name: str
    quantity: Decimal


@dataclass(frozen=True)
class SalesDay:
    """O que se vendeu no dia, e quando a venda foi importada."""

    imported_at: datetime
    products: tuple[SoldProduct, ...]


class SalesReadPort(Protocol):
    """Leitura da venda de uma unidade."""

    def find_sales_day(self, tenant_id: TenantId, unit_id: UnitId, day: date) -> SalesDay | None:
        """A venda do dia, ou `None` se ninguém a importou (L-SR1, L-SR2)."""
        ...
