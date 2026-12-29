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
    EntryBelongsToInvoiceError,
    EntryBelongsToSalesDayError,
    EntryNotReversibleError,
    EntryPrecedesCountError,
    InvalidQuantityError,
)
from restaurant_hub.features.inventory.domain.value_objects.invoice_origin import InvoiceOrigin
from restaurant_hub.features.inventory.domain.value_objects.measure import Quantity
from restaurant_hub.features.inventory.domain.value_objects.sales_day_origin import SalesDayOrigin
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

    @classmethod
    def after(cls, entry: StockEntry) -> "StockPosition":
        """A ponta do livro logo depois de `entry`."""
        return cls(entry.address, entry.number, entry.balance_after)

    def receive(
        self, quantity: Quantity, stamp: EntryStamp, request_key: str | None = None
    ) -> StockEntry:
        """Entrada manual.

        Raises:
            InvalidQuantityError: quantidade zero.
        """
        return self._next(EntryKind.RECEIPT, _positive(quantity), stamp, request_key=request_key)

    def receive_invoice_item(
        self, quantity: Quantity, stamp: EntryStamp, origin: InvoiceOrigin
    ) -> StockEntry:
        """Entrada de um item de nota de compra.

        Raises:
            InvalidQuantityError: quantidade zero.
        """
        return self._next(EntryKind.INVOICE, _positive(quantity), stamp, invoice=origin)

    def lose(
        self, quantity: Quantity, stamp: EntryStamp, request_key: str | None = None
    ) -> StockEntry:
        """Perda. Pode deixar o saldo negativo.

        Raises:
            InvalidQuantityError: quantidade zero.
        """
        return self._next(EntryKind.LOSS, -_positive(quantity), stamp, request_key=request_key)

    def sell(self, quantity: Quantity, stamp: EntryStamp, origin: SalesDayOrigin) -> StockEntry:
        """Baixa pela venda de um dia. Pode deixar o saldo negativo.

        Raises:
            InvalidQuantityError: quantidade zero.
        """
        return self._next(EntryKind.SALE, -_positive(quantity), stamp, sales=origin)

    def count(self, counted: Quantity, stamp: EntryStamp) -> StockEntry:
        """Contagem: o saldo passa a ser o contado, e a variação é a diferença encontrada."""
        return self._next(EntryKind.COUNT, counted.amount - self.balance, stamp)

    def reverse(self, history: EntryHistory, stamp: EntryStamp) -> StockEntry:
        """Estorno: a variação contrária à do lançamento, inteira.

        Raises:
            EntryBelongsToInvoiceError: veio de uma nota, que se estorna inteira.
            EntryBelongsToSalesDayError: veio da venda de um dia, que se refaz.
            EntryNotReversibleError: contagem ou estorno.
            EntryAlreadyReversedError: já estornado.
            EntryPrecedesCountError: uma contagem posterior já corrigiu o saldo.
        """
        entry = history.entry
        if entry.kind is EntryKind.INVOICE:
            raise EntryBelongsToInvoiceError(entry.number)
        if entry.kind is EntryKind.SALE:
            raise EntryBelongsToSalesDayError(entry.number)
        if entry.kind not in REVERSIBLE_KINDS:
            raise EntryNotReversibleError(entry.number, entry.kind.value)
        return self._undo(history, stamp)

    def reverse_invoice_item(self, history: EntryHistory, stamp: EntryStamp) -> StockEntry:
        """Estorno de um lançamento de nota, chamado só pelo estorno da nota inteira.

        Raises:
            EntryNotReversibleError: não é lançamento de nota.
            EntryAlreadyReversedError: já estornado.
            EntryPrecedesCountError: uma contagem posterior já corrigiu o saldo.
        """
        if history.entry.kind is not EntryKind.INVOICE:
            raise EntryNotReversibleError(history.entry.number, history.entry.kind.value)
        return self._undo(history, stamp)

    def reverse_sale(self, history: EntryHistory, stamp: EntryStamp) -> StockEntry:
        """Estorno de uma baixa pela venda, chamado só ao refazer o dia.

        Raises:
            EntryNotReversibleError: não é baixa pela venda.
            EntryAlreadyReversedError: já estornado.
            EntryPrecedesCountError: uma contagem posterior já corrigiu o saldo.
        """
        if history.entry.kind is not EntryKind.SALE:
            raise EntryNotReversibleError(history.entry.number, history.entry.kind.value)
        return self._undo(history, stamp)

    def _undo(self, history: EntryHistory, stamp: EntryStamp) -> StockEntry:
        entry = history.entry
        if history.reversed:
            raise EntryAlreadyReversedError(entry.number)
        if history.counted_after:
            raise EntryPrecedesCountError(entry.number)
        return self._next(EntryKind.REVERSAL, -entry.delta, stamp, reverses=entry.number)

    def _next(  # noqa: PLR0913 — o tipo, a variação, o carimbo, a chave e uma referência por origem
        self,
        kind: EntryKind,
        delta: Decimal,
        stamp: EntryStamp,
        reverses: int | None = None,
        invoice: InvoiceOrigin | None = None,
        sales: SalesDayOrigin | None = None,
        request_key: str | None = None,
    ) -> StockEntry:
        return StockEntry(
            address=self.address,
            number=self.last_number + 1,
            kind=kind,
            delta=delta,
            balance_after=self.balance + delta,
            stamp=stamp,
            reverses=reverses,
            invoice=invoice,
            sales=sales,
            request_key=request_key,
        )


def _positive(quantity: Quantity) -> Decimal:
    if quantity.amount == 0:
        raise InvalidQuantityError("precisa ser maior que zero")
    return quantity.amount
