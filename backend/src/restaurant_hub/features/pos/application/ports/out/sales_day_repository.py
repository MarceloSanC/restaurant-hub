"""Port de saída: a venda gravada, por restaurante, unidade e dia.

Toda fonte grava por aqui: o arquivo (Stage 10.1) e a sincronização (Stages 10.3 e 10.4).

**As leis** (suíte de contrato, contra o fake e o Postgres):

- **L-SD1 — o dia é substituído inteiro**: depois de `replace_days`, cada dia dado tem exatamente
  os produtos dados, e nada do que havia antes. Um dia sem produtos continua gravado.
- **L-SD2 — só os dias dados mudam**: outro dia, outra unidade e outro restaurante ficam como
  estavam.
- **L-SD3 — tudo ou nada**: se um dia não grava, nenhum grava.
- **L-SD4 — envios simultâneos da mesma unidade equivalem a um depois do outro**: o resultado
  de cada dia é o de um envio só, nunca a soma nem a mistura.
- **L-SD5 — `replace_days` diz quais dias já existiam.**
- **L-SD6 — `find_day` devolve o que foi gravado**, com decimais exatos e os produtos em ordem de
  código (por codepoint); `None` é o dia que ninguém gravou, diferente do dia sem venda. A leitura
  é de um envio só, mesmo com uma substituição em curso.
- **L-SD7 — `list_totals` traz só os dias gravados** entre `first` e `last`, inclusive, em ordem
  de dia, com a soma exata; o dia sem venda vem com zero.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from typing import Protocol

from restaurant_hub.features.pos.domain.entities.sales_day import SalesDay, SalesSource
from restaurant_hub.features.pos.domain.value_objects.identifiers import TenantId, UnitId


@dataclass(frozen=True)
class SalesDayTotal:
    """O total de um dia gravado, sem os produtos."""

    day: date
    source: SalesSource
    imported_at: datetime
    product_count: int
    amount: Decimal


class SalesDayRepository(Protocol):
    """Persistência de `SalesDay`."""

    def replace_days(
        self, tenant_id: TenantId, unit_id: UnitId, days: Sequence[SalesDay]
    ) -> frozenset[date]:
        """Grava os dias, de datas distintas, substituindo os que existem (L-SD1 a L-SD4).

        Returns:
            As datas que já estavam gravadas (L-SD5).
        """
        ...

    def find_day(self, tenant_id: TenantId, unit_id: UnitId, day: date) -> SalesDay | None:
        """O dia gravado, ou `None` (L-SD6)."""
        ...

    def list_totals(
        self, tenant_id: TenantId, unit_id: UnitId, first: date, last: date
    ) -> tuple[SalesDayTotal, ...]:
        """Os totais dos dias gravados no intervalo (L-SD7)."""
        ...
