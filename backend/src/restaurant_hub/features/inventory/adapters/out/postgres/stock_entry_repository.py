"""Adapter Postgres de `StockEntryRepository` — L-SE1 a L-SE8 (ADR 9.2.0001).

**Gravar é uma transação com o livro do endereço travado** (`pg_advisory_xact_lock`, a forma
do ADR 4.4.0003): o lock vem antes de ler a posição, e em `READ COMMITTED` a leitura seguinte
já vê o que o lançamento anterior comitou. O lock é por endereço, então lançar em insumos ou
unidades diferentes não faz fila. Um escritor que o contornasse não perderia lançamento em
silêncio: a PK recusa o número repetido.

**O saldo é o `balance_after` do último lançamento.** Somar o livro lê todas as linhas da
unidade; o último lançamento é uma busca no índice da PK por insumo (medição no ADR §1).
"""

from collections.abc import Callable, Mapping
from decimal import Decimal

from sqlalchemy import ColumnElement, Connection, Engine, Executable, func, select, true
from sqlalchemy.exc import IntegrityError

from restaurant_hub.features.inventory.adapters.out.postgres import mappers
from restaurant_hub.features.inventory.adapters.out.postgres.integrity_errors import violates
from restaurant_hub.features.inventory.adapters.out.postgres.ledger_writer import LedgerWriter
from restaurant_hub.features.inventory.adapters.out.postgres.tables import (
    FK_STOCK_ENTRIES_INGREDIENT,
    ingredients,
    stock_entries,
)
from restaurant_hub.features.inventory.application.errors import (
    IngredientNotFoundError,
    StockEntryNotFoundError,
)
from restaurant_hub.features.inventory.application.ports.out.stock_entry_repository import (
    OnRecorded,
)
from restaurant_hub.features.inventory.domain.entities.stock_entry import EntryKind, StockEntry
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

# "Unit separator": impede que endereços diferentes colidam por concatenação. O prefixo
# separa estes locks dos da escala, que usam o mesmo espaço de chaves.
_LOCK_KEY_SEPARATOR = "\x1f"
_LOCK_KEY_PREFIX = "stock"


def ledger_lock_statement(address: StockAddress) -> Executable:
    """O lock transacional do livro do endereço."""
    key = _LOCK_KEY_SEPARATOR.join(
        (_LOCK_KEY_PREFIX, address.tenant_id, address.unit_id, address.ingredient_id)
    )
    return select(func.pg_advisory_xact_lock(func.hashtextextended(key, 0)))


def _at(address: StockAddress) -> tuple[ColumnElement[bool], ...]:
    return (
        stock_entries.c.tenant_id == address.tenant_id,
        stock_entries.c.unit_id == address.unit_id,
        stock_entries.c.ingredient_id == address.ingredient_id,
    )


def hold_ingredients(
    connection: Connection, tenant_id: TenantId, ingredient_ids: frozenset[IngredientId]
) -> None:
    """Os insumos existem, e nenhum é apagado até o fim da transação."""
    found = connection.execute(
        select(ingredients.c.id)
        .where(ingredients.c.tenant_id == tenant_id, ingredients.c.id.in_(ingredient_ids))
        .order_by(ingredients.c.id)
        .with_for_update(key_share=True, read=True)
    ).scalars()
    missing = ingredient_ids - set(found)
    if missing:
        raise IngredientNotFoundError(min(missing))


def locked_position(connection: Connection, address: StockAddress) -> StockPosition:
    """Trava o livro e **depois** lê a ponta dele. A nota e a venda usam a mesma leitura."""
    connection.execute(ledger_lock_statement(address))
    return last_position(connection, address)


def last_position(connection: Connection, address: StockAddress) -> StockPosition:
    """A ponta do livro, sem travar: serve a quem só mostra."""
    last = connection.execute(
        select(stock_entries.c.number, stock_entries.c.balance_after)
        .where(*_at(address))
        .order_by(stock_entries.c.number.desc())
        .limit(1)
    ).one_or_none()
    if last is None:
        return StockPosition(address)
    return StockPosition(address, last_number=last.number, balance=last.balance_after)


def entry_history(connection: Connection, address: StockAddress, number: int) -> EntryHistory:
    """O lançamento e o que aconteceu depois dele, lidos com o livro já travado."""
    row = connection.execute(
        select(stock_entries).where(*_at(address), stock_entries.c.number == number)
    ).one_or_none()
    if row is None:
        raise StockEntryNotFoundError(number)
    later = connection.execute(
        select(
            func.coalesce(func.bool_or(stock_entries.c.reverses == number), False).label(
                "reversed"
            ),
            func.coalesce(func.bool_or(stock_entries.c.kind == EntryKind.COUNT.value), False).label(
                "counted_after"
            ),
        ).where(*_at(address), stock_entries.c.number > number)
    ).one()
    return EntryHistory(
        entry=mappers.row_to_entry(row),
        reversed=later.reversed,
        counted_after=later.counted_after,
    )


def _sent_as(
    connection: Connection, address: StockAddress, request_key: str | None
) -> StockEntry | None:
    """O lançamento que esta chave de envio criou no livro."""
    if request_key is None:
        return None
    row = connection.execute(
        select(stock_entries).where(*_at(address), stock_entries.c.request_key == request_key)
    ).one_or_none()
    return None if row is None else mappers.row_to_entry(row)


class PostgresStockEntryRepository:
    """Implementação PostgreSQL do port `StockEntryRepository`."""

    def __init__(self, engine: Engine, on_recorded: OnRecorded) -> None:
        self._engine = engine
        self._ledger = LedgerWriter(engine, on_recorded)

    # ---- escrita ----------------------------------------------------------

    def record(
        self, address: StockAddress, decide: Callable[[StockPosition], StockEntry]
    ) -> StockEntry:
        """L-SE1, L-SE4 e L-SE8."""
        return self._append(
            address, lambda connection: decide(locked_position(connection, address))
        )

    def record_reversal(
        self,
        address: StockAddress,
        number: int,
        decide: Callable[[StockPosition, EntryHistory], StockEntry],
    ) -> StockEntry:
        """L-SE3 — a posição (que trava) antes do histórico do alvo."""

        def build(connection: Connection) -> StockEntry:
            position = locked_position(connection, address)
            return decide(position, entry_history(connection, address, number))

        return self._append(address, build)

    # ---- leitura ----------------------------------------------------------

    def list_balances(self, tenant_id: TenantId, unit_id: UnitId) -> Mapping[IngredientId, Decimal]:
        """L-SE5 — uma busca no índice por insumo do cadastro, e não a varredura do livro."""
        last = (
            select(stock_entries.c.balance_after)
            .where(
                stock_entries.c.tenant_id == ingredients.c.tenant_id,
                stock_entries.c.unit_id == unit_id,
                stock_entries.c.ingredient_id == ingredients.c.id,
            )
            .order_by(stock_entries.c.number.desc())
            .limit(1)
            .lateral("last_entry")
        )
        with self._engine.connect() as connection:
            rows = connection.execute(
                select(ingredients.c.id, last.c.balance_after)
                .join(last, true())
                .where(ingredients.c.tenant_id == tenant_id)
            ).all()
        return {IngredientId(row.id): row.balance_after for row in rows}

    def list_entries(
        self, address: StockAddress, *, before: int | None, limit: int
    ) -> tuple[StockEntry, ...]:
        """L-SE6."""
        statement = select(stock_entries).where(*_at(address))
        if before is not None:
            statement = statement.where(stock_entries.c.number < before)
        with self._engine.connect() as connection:
            rows = connection.execute(
                statement.order_by(stock_entries.c.number.desc()).limit(limit)
            ).all()
        return tuple(mappers.row_to_entry(row) for row in rows)

    # ---- núcleo -----------------------------------------------------------

    def _append(
        self, address: StockAddress, build: Callable[[Connection], StockEntry]
    ) -> StockEntry:
        try:
            with self._ledger.transaction() as ledger:
                entry = build(ledger.connection)
                # Com o livro travado: de dois envios iguais, o segundo já acha o primeiro.
                repeated = _sent_as(ledger.connection, address, entry.request_key)
                if repeated is not None:
                    return repeated
                ledger.append((entry,))
        except IntegrityError as error:
            if violates(error, FK_STOCK_ENTRIES_INGREDIENT):
                raise IngredientNotFoundError(address.ingredient_id) from error
            raise
        return entry
