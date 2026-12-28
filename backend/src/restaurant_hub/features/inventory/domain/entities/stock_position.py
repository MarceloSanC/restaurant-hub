"""A posição do estoque de um insumo numa unidade, e as regras de cada lançamento.

`StockPosition` é a ponta do livro: o número do último lançamento e o saldo que ele deixou.
Cada operação devolve o **próximo** lançamento; quem o grava é o port, com a posição lida e o
lançamento escrito sob o mesmo lock (ADR 9.2.0001 §2). Lida fora do lock, a posição pode
estar velha, e a contagem calcularia a diferença contra o saldo errado.

**O saldo pode ficar negativo.** A perda lançada antes da entrada é comum (a nota chega
depois), e recusá-la faria a pessoa deixar de lançar. O saldo negativo é o aviso de que falta
um lançamento (ADR 9.2.0001 §4).
"""

from dataclasses import dataclass
from decimal import Decimal

from restaurant_hub.features.inventory.domain.entities.stock_entry import (
    REVERSIBLE_KINDS,
    EntryKind,
    EntryStamp,
    StockEntry,
)
from restaurant_hub.features.inventory.domain.exceptions.errors import (
    EntryAlreadyReversedError,
    EntryNotReversibleError,
    EntryPrecedesCountError,
    InvalidQuantityError,
)
from restaurant_hub.features.inventory.domain.value_objects.measure import Quantity
from restaurant_hub.features.inventory.domain.value_objects.stock_address import StockAddress


@dataclass(frozen=True)
class EntryHistory:
    """Um lançamento gravado e o que aconteceu depois dele no mesmo livro.

    Attributes:
        entry: o lançamento.
        reversed: já existe um estorno dele.
        counted_after: existe contagem posterior a ele.
    """

    entry: StockEntry
    reversed: bool
    counted_after: bool


@dataclass(frozen=True)
class StockPosition:
    """A ponta do livro de um endereço; o livro vazio é número 0 e saldo zero."""

    address: StockAddress
    last_number: int = 0
    balance: Decimal = Decimal(0)

    def receive(self, quantity: Quantity, stamp: EntryStamp) -> StockEntry:
        """Entrada manual.

        Raises:
            InvalidQuantityError: quantidade zero.
        """
        return self._next(EntryKind.RECEIPT, _positive(quantity), stamp)

    def lose(self, quantity: Quantity, stamp: EntryStamp) -> StockEntry:
        """Perda. Pode deixar o saldo negativo.

        Raises:
            InvalidQuantityError: quantidade zero.
        """
        return self._next(EntryKind.LOSS, -_positive(quantity), stamp)

    def count(self, counted: Quantity, stamp: EntryStamp) -> StockEntry:
        """Contagem: o saldo passa a ser o contado, e a variação é a diferença encontrada."""
        return self._next(EntryKind.COUNT, counted.amount - self.balance, stamp)

    def reverse(self, history: EntryHistory, stamp: EntryStamp) -> StockEntry:
        """Estorno: a variação contrária à do lançamento, inteira.

        Raises:
            EntryNotReversibleError: contagem ou estorno.
            EntryAlreadyReversedError: já estornado.
            EntryPrecedesCountError: uma contagem posterior já corrigiu o saldo.
        """
        entry = history.entry
        if entry.kind not in REVERSIBLE_KINDS:
            raise EntryNotReversibleError(entry.number, entry.kind.value)
        if history.reversed:
            raise EntryAlreadyReversedError(entry.number)
        if history.counted_after:
            raise EntryPrecedesCountError(entry.number)
        return self._next(EntryKind.REVERSAL, -entry.delta, stamp, reverses=entry.number)

    def _next(
        self, kind: EntryKind, delta: Decimal, stamp: EntryStamp, reverses: int | None = None
    ) -> StockEntry:
        return StockEntry(
            address=self.address,
            number=self.last_number + 1,
            kind=kind,
            delta=delta,
            balance_after=self.balance + delta,
            stamp=stamp,
            reverses=reverses,
        )


def _positive(quantity: Quantity) -> Decimal:
    if quantity.amount == 0:
        raise InvalidQuantityError("precisa ser maior que zero")
    return quantity.amount
