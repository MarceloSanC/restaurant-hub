"""A nota que entrou no estoque de uma unidade, e que só sai inteira.

A nota entra com todos os itens ou não entra, e é isso que os métodos daqui garantem: cada um
devolve **todos** os lançamentos, e o port os grava numa transação (ADR 9.4.0001). O item que não é
estoque fica guardado na nota, e não no livro (ADR 9.4.0003).
"""

import dataclasses
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime

from restaurant_hub.features.inventory.domain.entities.stock_entry import EntryStamp, StockEntry
from restaurant_hub.features.inventory.domain.entities.stock_position import (
    EntryHistory,
    StockPosition,
)
from restaurant_hub.features.inventory.domain.exceptions.errors import (
    InvalidIdentifierError,
    InvalidInvoiceError,
    InvoiceAlreadyReversedError,
    InvoicePrecedesCountError,
)
from restaurant_hub.features.inventory.domain.value_objects.identifiers import (
    IngredientId,
    TenantId,
    UnitId,
)
from restaurant_hub.features.inventory.domain.value_objects.invoice import (
    AccessKey,
    InvoiceItem,
    Supplier,
)
from restaurant_hub.features.inventory.domain.value_objects.invoice_origin import (
    InvoiceId,
    InvoiceOrigin,
)
from restaurant_hub.features.inventory.domain.value_objects.measure import Quantity

type Positions = Mapping[IngredientId, StockPosition]


@dataclass(frozen=True)
class InvoiceLine:
    """O que um item da nota põe no estoque, já convertido."""

    item_number: int
    ingredient_id: IngredientId
    quantity: Quantity


@dataclass(frozen=True, eq=False)
class ReceivedInvoice:
    """Nota recebida. Igualdade por identidade.

    Attributes:
        id: identidade do recebimento; a mesma nota, estornada e recebida de novo, tem outro.
        tenant_id: o restaurante, em que a chave de acesso vale uma vez.
        unit_id: a unidade em cujo estoque ela entrou.
        access_key: a chave de acesso.
        supplier: quem vendeu.
        issued_at: quando foi emitida.
        received: quem recebeu e quando.
        reversal: quem estornou e quando, ou `None`.
        not_stock_items: os itens que alguém marcou como não sendo estoque, na ordem da nota, como
            a marca estava na entrada; mudá-la depois não muda a nota.
    """

    id: InvoiceId
    tenant_id: TenantId
    unit_id: UnitId
    access_key: AccessKey
    supplier: Supplier
    issued_at: datetime
    received: EntryStamp
    reversal: EntryStamp | None = None
    not_stock_items: tuple[InvoiceItem, ...] = ()

    def __post_init__(self) -> None:
        for value, entity in (
            (self.id, "nota"),
            (self.tenant_id, "restaurante da nota"),
            (self.unit_id, "unidade da nota"),
        ):
            if not value.strip():
                raise InvalidIdentifierError(entity)

    def enter(self, lines: tuple[InvoiceLine, ...], positions: Positions) -> tuple[StockEntry, ...]:
        """Um lançamento por item. Itens do mesmo insumo entram um depois do outro.

        Raises:
            InvalidInvoiceError: uma das linhas é de item que não é estoque.
        """
        if {line.item_number for line in lines} & {item.number for item in self.not_stock_items}:
            raise InvalidInvoiceError("item que não é estoque não lança no livro")
        current = dict(positions)
        entries = []
        for line in lines:
            entry = current[line.ingredient_id].receive_invoice_item(
                line.quantity, self.received, InvoiceOrigin(self.id, line.item_number)
            )
            current[line.ingredient_id] = StockPosition.after(entry)
            entries.append(entry)
        return tuple(entries)

    def reverse(
        self, histories: tuple[EntryHistory, ...], positions: Positions, stamp: EntryStamp
    ) -> tuple["ReceivedInvoice", tuple[StockEntry, ...]]:
        """A nota estornada e o estorno de cada lançamento dela.

        Raises:
            InvoiceAlreadyReversedError: já estornada.
            InvoicePrecedesCountError: algum insumo dela foi contado depois da entrada.
        """
        if self.reversal is not None:
            raise InvoiceAlreadyReversedError(self.id)
        counted = [_item_number(h.entry) for h in histories if h.counted_after]
        if counted:
            raise InvoicePrecedesCountError(sorted(counted))
        current = dict(positions)
        entries = []
        for history in histories:
            ingredient_id = history.entry.address.ingredient_id
            entry = current[ingredient_id].reverse_invoice_item(history, stamp)
            current[ingredient_id] = StockPosition.after(entry)
            entries.append(entry)
        return dataclasses.replace(self, reversal=stamp), tuple(entries)

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, ReceivedInvoice):
            return NotImplemented
        return self.id == other.id

    def __hash__(self) -> int:
        return hash(self.id)


def _item_number(entry: StockEntry) -> int:
    return entry.invoice.item_number if entry.invoice is not None else 0
