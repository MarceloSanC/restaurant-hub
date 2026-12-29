"""`SalesDay`: a venda de um dia numa unidade, na forma em que qualquer fonte a entrega.

O dia é o **do caixa**, como o PDV o fecha: a venda de 1h da manhã pertence ao dia em que o turno
abriu. O arquivo já traz o dia assim; na sincronização, quem o calcula é o adapter do PDV.

O dia é a unidade de escrita: grava-se inteiro, e gravar de novo **substitui** (ADR 10.1.0001).
Um dia sem produto é um dia em que não houve venda, diferente de um dia que ninguém importou.
"""

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from decimal import Decimal
from enum import StrEnum
from typing import Final

from restaurant_hub.features.pos.domain.exceptions.errors import InvalidSalesDayError
from restaurant_hub.features.pos.domain.value_objects.sold_product import SoldProduct

# Pega o ano digitado errado (`0026`), que faria o dia sumir de todo relatório.
EARLIEST_DAY: Final = date(2000, 1, 1)

# O fuso da unidade é de identity. O maior deslocamento que existe (UTC+14) basta para recusar o
# dia que ainda não começou em lugar nenhum, sem recusar o de hoje em nenhum fuso.
_FURTHEST_OFFSET: Final = timedelta(hours=14)


class SalesSource(StrEnum):
    """De onde veio a venda do dia."""

    FILE = "file"
    SYNC = "sync"


def day_defect(day: date, imported_at: datetime) -> str | None:
    """O defeito da data para quem importa em `imported_at`, como predicado, ou `None`."""
    if day < EARLIEST_DAY:
        return f"é anterior a {EARLIEST_DAY.year}"
    if day > (imported_at + _FURTHEST_OFFSET).date():
        return "está no futuro"
    return None


def total_amount(products: Iterable[SoldProduct]) -> Decimal:
    """A soma exata dos valores."""
    return sum((product.amount.value for product in products), Decimal("0.00"))


@dataclass(frozen=True)
class SalesDay:
    """A venda de um dia, por produto.

    Attributes:
        day: o dia do caixa.
        source: de onde veio.
        imported_by: a conta que enviou o arquivo ou pediu a sincronização; `None` na agendada.
        imported_at: o instante do envio, em UTC; muda a cada substituição.
        products: um item por código. O PDV que vende o mesmo código duas vezes chega aqui somado.

    Raises:
        InvalidSalesDayError: data fora da faixa, código repetido, arquivo sem autor ou instante
            sem fuso.
    """

    day: date
    source: SalesSource
    imported_by: str | None
    imported_at: datetime
    products: tuple[SoldProduct, ...]

    def __post_init__(self) -> None:
        if self.imported_at.utcoffset() != timedelta(0):
            raise InvalidSalesDayError("o instante da gravação precisa estar em UTC")
        defect = day_defect(self.day, self.imported_at)
        if defect is not None:
            raise InvalidSalesDayError(f"a data {defect}")
        if self.source is SalesSource.FILE and not self.imported_by:
            raise InvalidSalesDayError("a venda por arquivo precisa de quem a enviou")
        if len({product.code for product in self.products}) != len(self.products):
            raise InvalidSalesDayError("há produto repetido")

    @property
    def amount(self) -> Decimal:
        """O faturamento do dia."""
        return total_amount(self.products)
