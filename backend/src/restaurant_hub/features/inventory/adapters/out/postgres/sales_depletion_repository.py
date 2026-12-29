"""Adapter Postgres de `SalesDepletionRepository` — L-SX1 a L-SX6 (ADR 9.6.0001).

**Gravar é uma transação**, com os bloqueios sempre nesta ordem: o dia (`pg_advisory_xact_lock`,
a forma do ADR 4.4.0003), os insumos, e os livros em ordem de insumo. As duas últimas são as da
nota de compra, então uma nota e um dia com os mesmos insumos esperam em vez de se travarem. O
lock é do dia, e não da linha dele, porque na primeira baixa a linha ainda não existe.

Um escritor que contornasse o lock não baixaria o dia duas vezes em silêncio: calcularia a mesma
revisão, e `uq_stock_entries_sales_day` a recusa.
"""

from collections.abc import Callable
from datetime import UTC, datetime

from sqlalchemy import Connection, Engine, Executable, func, select
from sqlalchemy.dialects.postgresql import insert

from restaurant_hub.features.inventory.adapters.out.postgres import mappers
from restaurant_hub.features.inventory.adapters.out.postgres.ledger_writer import LedgerWriter
from restaurant_hub.features.inventory.adapters.out.postgres.stock_entry_repository import (
    entry_history,
    hold_ingredients,
    last_position,
    locked_position,
)
from restaurant_hub.features.inventory.adapters.out.postgres.tables import (
    sales_depletions,
    stock_entries,
)
from restaurant_hub.features.inventory.application.ports.out.sales_depletion_repository import (
    DecideDepletion,
)
from restaurant_hub.features.inventory.application.ports.out.stock_entry_repository import (
    OnRecorded,
)
from restaurant_hub.features.inventory.domain.entities.sales_depletion import (
    DayLedger,
    DayLedgers,
    DepletedDay,
    SalesDayAddress,
    SalesDepletion,
)
from restaurant_hub.features.inventory.domain.entities.stock_entry import EntryKind
from restaurant_hub.features.inventory.domain.entities.stock_position import StockPosition
from restaurant_hub.features.inventory.domain.value_objects.identifiers import IngredientId
from restaurant_hub.features.inventory.domain.value_objects.stock_address import StockAddress

_LOCK_KEY_SEPARATOR = "\x1f"
_LOCK_KEY_PREFIX = "sales-depletion"


def day_lock_statement(address: SalesDayAddress) -> Executable:
    """O lock transacional do dia de venda da unidade."""
    key = _LOCK_KEY_SEPARATOR.join(
        (_LOCK_KEY_PREFIX, address.tenant_id, address.unit_id, address.day.isoformat())
    )
    return select(func.pg_advisory_xact_lock(func.hashtextextended(key, 0)))


class PostgresSalesDepletionRepository:
    """Implementação PostgreSQL do port `SalesDepletionRepository`."""

    def __init__(self, engine: Engine, on_recorded: OnRecorded) -> None:
        self._engine = engine
        self._ledger = LedgerWriter(engine, on_recorded)

    def replace_day(
        self,
        address: SalesDayAddress,
        ingredient_ids: frozenset[IngredientId],
        decide: DecideDepletion,
    ) -> DepletedDay:
        """L-SX1 a L-SX4."""
        with self._ledger.transaction() as ledger:
            connection = ledger.connection
            connection.execute(day_lock_statement(address))
            hold_ingredients(connection, address.tenant_id, ingredient_ids)
            depleted = decide(
                _depletion(connection, address),
                _ledgers(connection, address, ingredient_ids, locked_position),
            )
            _save(connection, depleted.depletion)
            ledger.append(depleted.entries)
        return depleted

    def find_day(
        self, address: SalesDayAddress, ingredient_ids: frozenset[IngredientId]
    ) -> tuple[SalesDepletion | None, DayLedgers]:
        """L-SX5 — um instantâneo só: sem ele, uma baixa em curso apareceria pela metade."""
        with self._engine.connect() as connection:
            connection.execution_options(isolation_level="REPEATABLE READ")
            return (
                _depletion(connection, address),
                _ledgers(connection, address, ingredient_ids, last_position),
            )


def _depletion(connection: Connection, address: SalesDayAddress) -> SalesDepletion | None:
    row = connection.execute(
        select(sales_depletions).where(
            sales_depletions.c.tenant_id == address.tenant_id,
            sales_depletions.c.unit_id == address.unit_id,
            sales_depletions.c.day == address.day,
        )
    ).one_or_none()
    return None if row is None else mappers.row_to_depletion(row)


def _save(connection: Connection, depletion: SalesDepletion) -> None:
    """Insere o dia, ou atualiza o que uma nova baixa muda; a primeira baixa não muda mais."""
    statement = insert(sales_depletions).values(mappers.depletion_to_row(depletion))
    connection.execute(
        statement.on_conflict_do_update(
            constraint=sales_depletions.primary_key,
            set_={
                name: statement.excluded[name]
                for name in ("revision", "depleted_by", "depleted_at")
            },
        )
    )


def _ledgers(
    connection: Connection,
    address: SalesDayAddress,
    ingredient_ids: frozenset[IngredientId],
    position_of: Callable[[Connection, StockAddress], StockPosition],
) -> dict[IngredientId, DayLedger]:
    """L-SX3 — os livros pedidos e os que o dia já baixou, lidos em ordem de insumo.

    Com o dia travado, nenhum outro pedido acrescenta insumo a ele entre a busca e os locks.
    """
    last_of_day = {
        IngredientId(row.ingredient_id): row.number
        for row in connection.execute(
            select(stock_entries.c.ingredient_id, func.max(stock_entries.c.number).label("number"))
            .where(
                stock_entries.c.tenant_id == address.tenant_id,
                stock_entries.c.unit_id == address.unit_id,
                stock_entries.c.sales_day == address.day,
            )
            .group_by(stock_entries.c.ingredient_id)
        )
    }
    addresses = {
        ingredient_id: StockAddress(address.tenant_id, address.unit_id, ingredient_id)
        for ingredient_id in sorted(ingredient_ids | last_of_day.keys())
    }
    # Todas as travas antes de qualquer outra leitura dos livros.
    positions = {i: position_of(connection, book) for i, book in addresses.items()}
    counted_at = _last_counts(connection, address, frozenset(addresses))
    return {
        ingredient_id: DayLedger(
            position=positions[ingredient_id],
            depletion=entry_history(connection, book, last_of_day[ingredient_id])
            if ingredient_id in last_of_day
            else None,
            last_counted_at=counted_at.get(ingredient_id),
        )
        for ingredient_id, book in addresses.items()
    }


def _last_counts(
    connection: Connection, address: SalesDayAddress, ingredient_ids: frozenset[IngredientId]
) -> dict[IngredientId, datetime]:
    """A última contagem de cada insumo, pelo índice `ix_stock_entries_counts`."""
    rows = connection.execute(
        select(
            stock_entries.c.ingredient_id,
            func.max(stock_entries.c.recorded_at).label("counted_at"),
        )
        .where(
            stock_entries.c.tenant_id == address.tenant_id,
            stock_entries.c.unit_id == address.unit_id,
            stock_entries.c.ingredient_id.in_(ingredient_ids),
            stock_entries.c.kind == EntryKind.COUNT.value,
        )
        .group_by(stock_entries.c.ingredient_id)
    )
    return {IngredientId(row.ingredient_id): row.counted_at.astimezone(UTC) for row in rows}
