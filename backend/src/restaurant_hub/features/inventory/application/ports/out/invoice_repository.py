"""Port de saída: as notas recebidas, e os lançamentos que elas põem e tiram do livro.

Como no `StockEntryRepository`, **quem decide os lançamentos é o domínio, e o port decide
quando** (ADR 9.2.0001 §2): a decisão é uma função pura, chamada com os livros de todos os
insumos da nota travados.

**As leis** (suíte de contrato, contra o fake e o Postgres):

- **L-NF1** — uma chave de acesso tem no máximo **uma** nota não estornada no restaurante,
  inclusive entre envios simultâneos e entre unidades. Estornada, a nota pode ser recebida de novo.
- **L-NF2** — `receive` grava a nota e **todos** os lançamentos, ou nada; se `decide` levanta,
  nada é gravado e a exceção sai crua. O mesmo vale para `reverse`.
- **L-NF3** — `decide` recebe a posição atual de cada insumo pedido, lida com o livro travado:
  lançamento concorrente no mesmo insumo entra antes ou depois da nota, nunca no meio.
- **L-NF4** — `reverse` entrega a nota como está gravada e a história de cada lançamento dela;
  nota de outra unidade ou restaurante é `InvoiceNotFoundError`.
- **L-NF5** — `list_by_unit` traz as mais recentes primeiro, em ordem total, no máximo `limit`;
  com `before`, só as que vêm depois dela na lista.
- **L-NF6** — os itens que não são estoque são gravados com a nota e voltam em toda leitura dela, na
  ordem da nota e com os números como a nota os escreveu. A nota só com eles entra sem lançamento, e
  sem aviso do livro (L-SE7).
"""

from collections.abc import Callable, Mapping
from typing import Protocol

from restaurant_hub.features.inventory.domain.entities.received_invoice import ReceivedInvoice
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
from restaurant_hub.features.inventory.domain.value_objects.invoice import AccessKey
from restaurant_hub.features.inventory.domain.value_objects.invoice_origin import InvoiceId

type DecideReceipt = Callable[[Mapping[IngredientId, StockPosition]], tuple[StockEntry, ...]]
type DecideReversal = Callable[
    [ReceivedInvoice, tuple[EntryHistory, ...], Mapping[IngredientId, StockPosition]],
    tuple[ReceivedInvoice, tuple[StockEntry, ...]],
]


class InvoiceRepository(Protocol):
    """Persistência de `ReceivedInvoice` com os lançamentos dela."""

    def receive(
        self,
        invoice: ReceivedInvoice,
        ingredient_ids: frozenset[IngredientId],
        decide: DecideReceipt,
    ) -> None:
        """Grava a nota e os lançamentos que `decide` devolve (L-NF1, L-NF2, L-NF3).

        Raises:
            InvoiceAlreadyReceivedError: a chave já está no restaurante, sem estorno.
            IngredientNotFoundError: um dos insumos não existe no restaurante.
        """
        ...

    def reverse(
        self,
        tenant_id: TenantId,
        unit_id: UnitId,
        invoice_id: InvoiceId,
        decide: DecideReversal,
    ) -> ReceivedInvoice:
        """Grava o estorno que `decide` devolve, e devolve a nota estornada (L-NF2, L-NF4).

        Raises:
            InvoiceNotFoundError: não existe na unidade.
        """
        ...

    def find_active(self, tenant_id: TenantId, access_key: AccessKey) -> ReceivedInvoice | None:
        """A nota não estornada do restaurante com esta chave, em qualquer unidade."""
        ...

    def list_by_unit(
        self, tenant_id: TenantId, unit_id: UnitId, *, before: InvoiceId | None, limit: int
    ) -> tuple[ReceivedInvoice, ...]:
        """As notas da unidade, estornadas inclusive (L-NF5).

        Raises:
            InvoiceNotFoundError: `before` não é nota da unidade.
        """
        ...
