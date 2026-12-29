"""Port de saída: a baixa de cada dia de venda, e os lançamentos dela no livro.

Como nos outros ports do livro, **quem decide os lançamentos é o domínio, e o port decide
quando** (ADR 9.2.0001 §2): `decide` é uma função pura, chamada com o dia e os livros travados.

**As leis** (suíte de contrato, contra o fake e o Postgres):

- **L-SX1** — `replace_day` lê o que o dia já baixou, decide e grava como **uma** operação: de
  pedidos simultâneos para o mesmo dia, o segundo parte do que o primeiro deixou.
- **L-SX2** — o registro do dia e **todos** os lançamentos entram, ou nada; se `decide` levanta,
  nada é gravado e a exceção sai crua.
- **L-SX3** — os livros entregues são os dos insumos pedidos **e** os de todo insumo que o dia já
  baixou, cada um com a ponta atual, o último lançamento do dia e a última contagem.
- **L-SX4** — todo insumo pedido existe no restaurante no instante da gravação.
- **L-SX5** — `find_day` entrega o mesmo que `replace_day` entregaria a `decide`, e não grava.
- **L-SX6** — outro dia, outra unidade e outro restaurante não aparecem nem mudam.
"""

from collections.abc import Callable
from typing import Protocol

from restaurant_hub.features.inventory.domain.entities.sales_depletion import (
    DayLedgers,
    DepletedDay,
    SalesDayAddress,
    SalesDepletion,
)
from restaurant_hub.features.inventory.domain.value_objects.identifiers import IngredientId

type DecideDepletion = Callable[[SalesDepletion | None, DayLedgers], DepletedDay]


class SalesDepletionRepository(Protocol):
    """Persistência de `SalesDepletion` com os lançamentos do dia."""

    def replace_day(
        self,
        address: SalesDayAddress,
        ingredient_ids: frozenset[IngredientId],
        decide: DecideDepletion,
    ) -> DepletedDay:
        """Grava o que `decide` devolve, e o devolve (L-SX1 a L-SX4).

        Raises:
            IngredientNotFoundError: um dos insumos não existe no restaurante.
        """
        ...

    def find_day(
        self, address: SalesDayAddress, ingredient_ids: frozenset[IngredientId]
    ) -> tuple[SalesDepletion | None, DayLedgers]:
        """O registro do dia, ou `None` se nunca foi baixado, e os livros (L-SX5)."""
        ...
