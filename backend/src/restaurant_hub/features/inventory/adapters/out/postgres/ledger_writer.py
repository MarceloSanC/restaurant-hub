"""A única porta de escrita do livro: grava os lançamentos e, depois do commit, avisa (L-SE7).

Todo repositório que lança abre a transação por aqui, no lugar de `engine.begin()`, e entrega os
lançamentos a `append`. `test_ledger_writer.py` reprova qualquer outro módulo que escreva em
`stock_entries`: um tipo novo de lançamento não escapa do aviso por esquecimento.
"""

from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass, field

from sqlalchemy import Connection, Engine

from restaurant_hub.features.inventory.adapters.out.postgres import mappers
from restaurant_hub.features.inventory.adapters.out.postgres.tables import stock_entries
from restaurant_hub.features.inventory.application.ports.out.stock_entry_repository import (
    OnRecorded,
)
from restaurant_hub.features.inventory.domain.entities.stock_entry import StockEntry


@dataclass(frozen=True)
class LedgerTransaction:
    """A transação aberta: a conexão, para o resto da gravação, e o livro."""

    connection: Connection
    recorded: list[StockEntry] = field(default_factory=list)

    def append(self, entries: Sequence[StockEntry]) -> None:
        """Insere os lançamentos; nenhum é um caso normal (nada mudou)."""
        if not entries:
            return
        self.connection.execute(
            stock_entries.insert(), [mappers.entry_to_row(entry) for entry in entries]
        )
        self.recorded.extend(entries)


class LedgerWriter:
    """Abre transações que lançam no livro."""

    def __init__(self, engine: Engine, on_recorded: OnRecorded) -> None:
        self._engine = engine
        self._on_recorded = on_recorded

    @contextmanager
    def transaction(self) -> Iterator[LedgerTransaction]:
        """Comita ao sair do bloco, e só então avisa; se o bloco levanta, não avisa nada."""
        with self._engine.begin() as connection:
            ledger = LedgerTransaction(connection)
            yield ledger
        if ledger.recorded:
            self._on_recorded(tuple(ledger.recorded))
