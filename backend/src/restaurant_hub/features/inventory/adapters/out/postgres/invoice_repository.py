"""Adapter Postgres de `InvoiceRepository` — L-NF1 a L-NF6 (ADRs 9.4.0001 e 9.4.0003).

**A nota e os lançamentos dela são uma transação.** A ordem dos bloqueios é sempre a mesma: a
linha da nota, os insumos, e os livros em ordem de insumo. Duas notas com os mesmos insumos em
ordem trocada, ou uma nota e o estorno de outra, esperam em vez de se travarem.

**Quem impede a nota repetida é o índice único parcial**, e não uma leitura anterior: o segundo
envio simultâneo espera no `INSERT` da nota até o primeiro terminar, e então é recusado.
"""

from collections.abc import Collection, Sequence
from typing import Any

from sqlalchemy import Connection, Engine, Row, select, tuple_
from sqlalchemy.exc import IntegrityError

from restaurant_hub.features.inventory.adapters.out.postgres import mappers
from restaurant_hub.features.inventory.adapters.out.postgres.integrity_errors import violates
from restaurant_hub.features.inventory.adapters.out.postgres.ledger_writer import LedgerWriter
from restaurant_hub.features.inventory.adapters.out.postgres.stock_entry_repository import (
    entry_history,
    hold_ingredients,
    locked_position,
)
from restaurant_hub.features.inventory.adapters.out.postgres.tables import (
    UQ_INVOICES_ACTIVE_ACCESS_KEY,
    invoice_not_stock_items,
    invoices,
    stock_entries,
)
from restaurant_hub.features.inventory.application.errors import (
    InvoiceAlreadyReceivedError,
    InvoiceNotFoundError,
)
from restaurant_hub.features.inventory.application.ports.out.invoice_repository import (
    DecideReceipt,
    DecideReversal,
)
from restaurant_hub.features.inventory.application.ports.out.stock_entry_repository import (
    OnRecorded,
)
from restaurant_hub.features.inventory.domain.entities.received_invoice import ReceivedInvoice
from restaurant_hub.features.inventory.domain.entities.stock_position import StockPosition
from restaurant_hub.features.inventory.domain.value_objects.identifiers import (
    IngredientId,
    TenantId,
    UnitId,
)
from restaurant_hub.features.inventory.domain.value_objects.invoice import AccessKey
from restaurant_hub.features.inventory.domain.value_objects.invoice_origin import InvoiceId
from restaurant_hub.features.inventory.domain.value_objects.stock_address import StockAddress


class PostgresInvoiceRepository:
    """Implementação PostgreSQL do port `InvoiceRepository`."""

    def __init__(self, engine: Engine, on_recorded: OnRecorded) -> None:
        self._engine = engine
        self._ledger = LedgerWriter(engine, on_recorded)

    # ---- escrita ----------------------------------------------------------

    def receive(
        self,
        invoice: ReceivedInvoice,
        ingredient_ids: frozenset[IngredientId],
        decide: DecideReceipt,
    ) -> None:
        """L-NF1, L-NF2 e L-NF3."""
        try:
            with self._ledger.transaction() as ledger:
                connection = ledger.connection
                connection.execute(invoices.insert().values(mappers.invoice_to_row(invoice)))
                if invoice.not_stock_items:  # lista vazia inseriria uma linha de valores padrão
                    connection.execute(
                        invoice_not_stock_items.insert(), mappers.not_stock_items_to_rows(invoice)
                    )
                hold_ingredients(connection, invoice.tenant_id, ingredient_ids)
                ledger.append(decide(_positions(connection, invoice, ingredient_ids)))
        except IntegrityError as error:
            if violates(error, UQ_INVOICES_ACTIVE_ACCESS_KEY):
                raise InvoiceAlreadyReceivedError(invoice.access_key.value) from error
            raise

    def reverse(
        self,
        tenant_id: TenantId,
        unit_id: UnitId,
        invoice_id: InvoiceId,
        decide: DecideReversal,
    ) -> ReceivedInvoice:
        """L-NF2 e L-NF4 — a linha da nota travada primeiro: dois estornos entram em fila."""
        with self._ledger.transaction() as ledger:
            connection = ledger.connection
            row = connection.execute(
                select(invoices)
                .where(
                    invoices.c.tenant_id == tenant_id,
                    invoices.c.unit_id == unit_id,
                    invoices.c.id == invoice_id,
                )
                .with_for_update()
            ).one_or_none()
            if row is None:
                raise InvoiceNotFoundError(invoice_id)
            (invoice,) = _with_items(connection, [row])
            entered = connection.execute(
                select(stock_entries.c.ingredient_id, stock_entries.c.number)
                .where(stock_entries.c.invoice_id == invoice_id)
                .order_by(stock_entries.c.invoice_item)
            ).all()
            positions = _positions(
                connection, invoice, {IngredientId(entry.ingredient_id) for entry in entered}
            )
            histories = tuple(
                entry_history(
                    connection, positions[IngredientId(e.ingredient_id)].address, e.number
                )
                for e in entered
            )
            reversed_invoice, entries = decide(invoice, histories, positions)
            ledger.append(entries)
            values = mappers.invoice_to_row(reversed_invoice)
            connection.execute(
                invoices.update()
                .where(invoices.c.id == invoice_id)
                .values(reversed_by=values["reversed_by"], reversed_at=values["reversed_at"])
            )
        return reversed_invoice

    # ---- leitura ----------------------------------------------------------

    def find_active(self, tenant_id: TenantId, access_key: AccessKey) -> ReceivedInvoice | None:
        """A nota não estornada, pelo índice da unicidade."""
        with self._engine.connect() as connection:
            row = connection.execute(
                select(invoices).where(
                    invoices.c.tenant_id == tenant_id,
                    invoices.c.access_key == access_key.value,
                    invoices.c.reversed_at.is_(None),
                )
            ).one_or_none()
            return None if row is None else _with_items(connection, [row])[0]

    def list_by_unit(
        self, tenant_id: TenantId, unit_id: UnitId, *, before: InvoiceId | None, limit: int
    ) -> tuple[ReceivedInvoice, ...]:
        """L-NF5 — instante e, no empate, id por codepoint."""
        order = (invoices.c.received_at, invoices.c.id.collate("C"))
        of_unit = select(invoices).where(
            invoices.c.tenant_id == tenant_id, invoices.c.unit_id == unit_id
        )
        with self._engine.connect() as connection:
            statement = of_unit
            if before is not None:
                last = connection.execute(of_unit.where(invoices.c.id == before)).one_or_none()
                if last is None:
                    raise InvoiceNotFoundError(before)
                statement = statement.where(tuple_(*order) < (last.received_at, last.id))
            rows = connection.execute(
                statement.order_by(*(column.desc() for column in order)).limit(limit)
            ).all()
            return _with_items(connection, rows)


def _with_items(connection: Connection, rows: Sequence[Row[Any]]) -> tuple[ReceivedInvoice, ...]:
    """As notas com os itens que não são estoque (L-NF6), numa leitura só para a página toda."""
    items: dict[str, list[Row[Any]]] = {row.id: [] for row in rows}
    if items:
        found = connection.execute(
            select(invoice_not_stock_items)
            .where(invoice_not_stock_items.c.invoice_id.in_(items))
            .order_by(invoice_not_stock_items.c.item_number)
        )
        for item in found:
            items[item.invoice_id].append(item)
    return tuple(mappers.row_to_invoice(row, items[row.id]) for row in rows)


def _positions(
    connection: Connection, invoice: ReceivedInvoice, ingredient_ids: Collection[IngredientId]
) -> dict[IngredientId, StockPosition]:
    """Trava os livros em ordem de insumo e lê a ponta de cada um."""
    return {
        ingredient_id: locked_position(
            connection, StockAddress(invoice.tenant_id, invoice.unit_id, ingredient_id)
        )
        for ingredient_id in sorted(ingredient_ids)
    }
