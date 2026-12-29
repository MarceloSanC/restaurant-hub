"""Port de saída: o livro de lançamentos de estoque, só de acréscimo.

Não há método que altere ou apague lançamento: correção é outro lançamento.

**Quem decide o lançamento é o domínio, e o port decide quando** (ADR 9.2.0001 §2). A
contagem precisa do saldo do instante em que é gravada, então `record` recebe a decisão como
função da posição e a chama com o livro do endereço travado. A função é pura: não faz I/O nem
chama o port.

**As leis** (suíte de contrato, contra o fake e o Postgres):

- **L-SE1** — `record` lê a posição, decide e grava como **uma** operação: de lançamentos
  concorrentes no mesmo endereço, cada um parte do saldo que o anterior deixou, e nenhum se
  perde. Se `decide` levanta, nada é gravado e a exceção sai crua.
- **L-SE2** — os números do endereço são 1, 2, 3…, sem buraco; endereços diferentes não se
  misturam (outro restaurante, outra unidade ou outro insumo).
- **L-SE3** — `record_reversal` entrega a `decide` também o lançamento alvo, com o que
  aconteceu depois dele, lido sob o mesmo lock; alvo inexistente no endereço é
  `StockEntryNotFoundError`.
- **L-SE4** — o insumo precisa existir no restaurante no instante da gravação.
- **L-SE5** — `list_balances` traz o saldo do último lançamento de cada insumo que tem
  algum naquela unidade; insumo sem lançamento não aparece.
- **L-SE6** — `list_entries` traz os mais recentes primeiro, no máximo `limit`, só os de
  número menor que `before` quando informado.
- **L-SE7** — todo repositório que lança no livro, este e os outros, chama o `OnRecorded` que
  recebeu uma vez por gravação, **depois** do commit, com todos os lançamentos dela, que são de
  uma unidade só. Gravação recusada, ou sem lançamento, não chama. Quem recebe não levanta.
- **L-SE8** — um endereço tem no máximo um lançamento por `request_key`, também sob concorrência:
  `record` com chave já gravada nele não grava, não avisa, e devolve o lançamento que a tem.
"""

from collections.abc import Callable, Mapping
from decimal import Decimal
from typing import Protocol

from restaurant_hub.features.inventory.domain.entities.stock_entry import StockEntry
from restaurant_hub.features.inventory.domain.entities.stock_position import (
    EntryHistory,
    StockPosition,
)
from restaurant_hub.features.inventory.domain.value_objects.identifiers import (
    IngredientId,
    TenantId,
    UnitId,
)
from restaurant_hub.features.inventory.domain.value_objects.stock_address import StockAddress

type OnRecorded = Callable[[tuple[StockEntry, ...]], None]


class StockEntryRepository(Protocol):
    """Persistência do livro de lançamentos."""

    def record(
        self, address: StockAddress, decide: Callable[[StockPosition], StockEntry]
    ) -> StockEntry:
        """Grava o que `decide` devolve para a posição atual (L-SE1), ou devolve o repetido (L-SE8).

        Raises:
            IngredientNotFoundError: o insumo não existe no restaurante (L-SE4).
        """
        ...

    def record_reversal(
        self,
        address: StockAddress,
        number: int,
        decide: Callable[[StockPosition, EntryHistory], StockEntry],
    ) -> StockEntry:
        """Grava o estorno que `decide` devolve para o lançamento `number` (L-SE3).

        Raises:
            StockEntryNotFoundError: o endereço não tem lançamento com este número.
        """
        ...

    def list_balances(self, tenant_id: TenantId, unit_id: UnitId) -> Mapping[IngredientId, Decimal]:
        """O saldo de cada insumo com lançamento na unidade (L-SE5)."""
        ...

    def list_entries(
        self, address: StockAddress, *, before: int | None, limit: int
    ) -> tuple[StockEntry, ...]:
        """O histórico do endereço, do mais recente para o mais antigo (L-SE6)."""
        ...
