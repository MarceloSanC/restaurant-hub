"""O que uma gravação no livro fez com o saldo de cada insumo.

Uma gravação pode trazer vários lançamentos do mesmo livro: refazer um dia de venda estorna e lança
de novo. O que vale é o saldo antes do primeiro e depois do último; o caminho no meio nunca foi o
saldo de ninguém.
"""

from collections.abc import Iterable
from dataclasses import dataclass
from decimal import Decimal

from restaurant_hub.features.inventory.domain.entities.stock_entry import StockEntry
from restaurant_hub.features.inventory.domain.value_objects.stock_address import StockAddress


@dataclass(frozen=True)
class BalanceChange:
    """O saldo de um endereço antes e depois de uma gravação."""

    address: StockAddress
    before: Decimal
    after: Decimal


def balance_changes(entries: Iterable[StockEntry]) -> tuple[BalanceChange, ...]:
    """Uma mudança por livro tocado, na ordem em que os livros aparecem.

    Não olha o tipo do lançamento: tipo novo entra sem mudar nada aqui.
    """
    books: dict[StockAddress, list[StockEntry]] = {}
    for entry in entries:
        books.setdefault(entry.address, []).append(entry)
    changes: list[BalanceChange] = []
    for address, book in books.items():
        first = min(book, key=lambda entry: entry.number)
        last = max(book, key=lambda entry: entry.number)
        before = first.balance_after - first.delta
        changes.append(BalanceChange(address, before, last.balance_after))
    return tuple(changes)
