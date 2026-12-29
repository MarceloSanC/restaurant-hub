"""Lançamento do livro de estoque — imutável, numerado e com o saldo que deixou.

O livro só cresce: nada aqui altera um lançamento gravado, e correção é outro lançamento
(`docs/domain/inventory/stock-ledger.md`). Cada linha carrega a variação (`delta`) e o saldo
depois dela (`balance_after`), e o saldo atual é o da última linha (ADR 9.2.0001 §1).
"""

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from enum import StrEnum
from typing import Final

from restaurant_hub.features.inventory.domain.exceptions.errors import (
    InvalidEntryNoteError,
    InvalidIdentifierError,
    InvalidStockEntryError,
)
from restaurant_hub.features.inventory.domain.value_objects.invoice_origin import InvoiceOrigin
from restaurant_hub.features.inventory.domain.value_objects.sales_day_origin import SalesDayOrigin
from restaurant_hub.features.inventory.domain.value_objects.stock_address import StockAddress

MAX_NOTE_LENGTH: Final = 500
MAX_REQUEST_KEY_LENGTH: Final = 64


class EntryKind(StrEnum):
    """O que o lançamento registra. Conjunto fechado: tipo novo vem com a sua migration."""

    RECEIPT = "receipt"
    LOSS = "loss"
    COUNT = "count"
    REVERSAL = "reversal"
    INVOICE = "invoice"
    SALE = "sale"


# Os tipos que um estorno avulso desfaz (regra em `StockPosition.reverse`). O da nota sai com a
# nota inteira (`ReceivedInvoice.reverse`), e o da venda, ao refazer o dia (`sales_depletion.py`).
REVERSIBLE_KINDS: Final = frozenset({EntryKind.RECEIPT, EntryKind.LOSS})


@dataclass(frozen=True)
class EntryStamp:
    """Quem lançou, quando, e a observação livre.

    Attributes:
        recorded_by: a conta autenticada que lançou — id de login, opaco aqui.
        recorded_at: o instante do lançamento, com fuso.
        note: observação opcional ("queimou", "caixa amassada").
    """

    recorded_by: str
    recorded_at: datetime
    note: str | None = None

    def __post_init__(self) -> None:
        if not self.recorded_by.strip():
            raise InvalidIdentifierError("autor do lançamento")
        if self.recorded_at.tzinfo is None:
            raise InvalidStockEntryError("o instante do lançamento precisa de fuso")
        if self.note is None:
            return
        if not self.note.strip():
            raise InvalidEntryNoteError("não pode ser vazia")
        if "\x00" in self.note:
            raise InvalidEntryNoteError("não pode conter o byte NUL")
        if len(self.note) > MAX_NOTE_LENGTH:
            raise InvalidEntryNoteError(f"passa de {MAX_NOTE_LENGTH} caracteres")


@dataclass(frozen=True)
class StockEntry:
    """Um lançamento. Identidade: o endereço e o número nele.

    Attributes:
        address: o insumo na unidade.
        number: a posição no livro do endereço, de 1 em 1.
        kind: o que registra.
        delta: a variação do saldo, com sinal; na contagem, a diferença encontrada (pode ser 0).
        balance_after: o saldo depois dele; na contagem, a quantidade contada.
        stamp: quem, quando e a observação.
        reverses: no estorno, o número do lançamento desfeito; nos outros, `None`.
        invoice: na entrada por nota, a nota e o item; nos outros, `None`.
        sales: na baixa pela venda, o dia vendido; nos outros, `None`.
        request_key: a chave que o cliente deu ao envio da entrada ou da perda, para a repetição
            dele não virar outro lançamento; `None` se ele não deu, e nos outros tipos.
    """

    address: StockAddress
    number: int
    kind: EntryKind
    delta: Decimal
    balance_after: Decimal
    stamp: EntryStamp
    reverses: int | None = None
    invoice: InvoiceOrigin | None = None
    sales: SalesDayOrigin | None = None
    request_key: str | None = None

    def __post_init__(self) -> None:
        if self.number < 1:
            raise InvalidStockEntryError("o número começa em 1")
        if self.number == 1 and self.balance_after != self.delta:
            raise InvalidStockEntryError("o primeiro lançamento parte do saldo zero")
        if (self.kind is EntryKind.REVERSAL) != (self.reverses is not None):
            raise InvalidStockEntryError("só o estorno, e todo estorno, aponta um lançamento")
        if self.reverses is not None and not 1 <= self.reverses < self.number:
            raise InvalidStockEntryError("o estorno aponta um lançamento anterior")
        if (self.kind is EntryKind.INVOICE) != (self.invoice is not None):
            raise InvalidStockEntryError("só a entrada por nota, e toda ela, aponta uma nota")
        if (self.kind is EntryKind.SALE) != (self.sales is not None):
            raise InvalidStockEntryError("só a baixa pela venda, e toda ela, aponta um dia")
        if self.request_key is not None and (
            not self.request_key.strip()
            or "\x00" in self.request_key
            or len(self.request_key) > MAX_REQUEST_KEY_LENGTH
        ):
            raise InvalidStockEntryError("a chave do envio é vazia, longa demais ou traz NUL")
        if not self._delta_matches_kind():
            raise InvalidStockEntryError(f"variação incoerente com o tipo {self.kind.value!r}")

    def _delta_matches_kind(self) -> bool:
        match self.kind:
            case EntryKind.RECEIPT | EntryKind.INVOICE:
                return self.delta > 0
            case EntryKind.LOSS | EntryKind.SALE:
                return self.delta < 0
            case EntryKind.COUNT:
                # Contagem sem diferença também é registro: prova que alguém conferiu.
                return self.balance_after >= 0
            case EntryKind.REVERSAL:
                return self.delta != 0
