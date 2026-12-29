"""De que dia de venda, e de que baixa dele, um lançamento veio."""

from dataclasses import dataclass
from datetime import date

from restaurant_hub.features.inventory.domain.exceptions.errors import InvalidStockEntryError


@dataclass(frozen=True)
class SalesDayOrigin:
    """O dia vendido e a revisão da baixa: 1 na primeira, mais um a cada vez que ela muda.

    Com o insumo e a unidade, identifica o lançamento: é a chave que impede o mesmo dia de
    baixar duas vezes (ADR 9.6.0001).
    """

    day: date
    revision: int

    def __post_init__(self) -> None:
        if self.revision < 1:
            raise InvalidStockEntryError("a revisão da baixa do dia começa em 1")
