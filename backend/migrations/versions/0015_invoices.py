"""inventory — notas de compra recebidas e ligações de item de fornecedor (Stage 9.4).

Cria `invoices` (ADR 9.4.0001) e `supplier_item_links` (ADR 9.4.0002), e põe no livro o tipo
`invoice`, com as colunas que apontam a nota e o item. Escrita à mão, com os conjuntos fechados
congelados aqui.

O `downgrade` **falha** se houver lançamento de nota: o schema anterior não tem como guardá-lo,
e apagar linha do livro mudaria o saldo.

Revision ID: 0015
Revises: 0014
Create Date: 2026-12-28
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0015"
down_revision: str | None = "0014"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_KIND = "ck_stock_entries_kind_known"
_DELTA = "ck_stock_entries_delta_matches_kind"


def upgrade() -> None:
    op.create_table(
        "invoices",
        sa.Column("id", sa.Text(), nullable=False),
        sa.Column("tenant_id", sa.Text(), nullable=False),
        sa.Column("unit_id", sa.Text(), nullable=False),
        sa.Column("access_key", sa.Text(), nullable=False),
        sa.Column("supplier_tax_id", sa.Text(), nullable=False),
        sa.Column("supplier_name", sa.Text(), nullable=False),
        sa.Column("issued_at", sa.TIMESTAMP(timezone=True), nullable=False),
        sa.Column("received_by", sa.Text(), nullable=False),
        sa.Column("received_at", sa.TIMESTAMP(timezone=True), nullable=False),
        sa.Column("reversed_by", sa.Text(), nullable=True),
        sa.Column("reversed_at", sa.TIMESTAMP(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("id", name="pk_invoices"),
        sa.UniqueConstraint("tenant_id", "unit_id", "id", name="uq_invoices_unit_id"),
        sa.CheckConstraint(
            "(reversed_by IS NULL) = (reversed_at IS NULL)", name="ck_invoices_reversal_complete"
        ),
    )
    op.create_index(
        "uq_invoices_active_access_key",
        "invoices",
        ["tenant_id", "access_key"],
        unique=True,
        postgresql_where=sa.text("reversed_at IS NULL"),
    )
    op.create_index(
        "ix_invoices_unit_received", "invoices", ["tenant_id", "unit_id", "received_at", "id"]
    )
    op.create_table(
        "supplier_item_links",
        sa.Column("tenant_id", sa.Text(), nullable=False),
        sa.Column("unit_id", sa.Text(), nullable=False),
        sa.Column("supplier_tax_id", sa.Text(), nullable=False),
        sa.Column("item_code", sa.Text(), nullable=False),
        sa.Column("item_unit", sa.Text(), nullable=False),
        sa.Column("ingredient_id", sa.Text(), nullable=False),
        sa.Column("factor", sa.Numeric(12, 6), nullable=False),
        sa.PrimaryKeyConstraint(
            "tenant_id",
            "unit_id",
            "supplier_tax_id",
            "item_code",
            "item_unit",
            name="pk_supplier_item_links",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "ingredient_id"],
            ["ingredients.tenant_id", "ingredients.id"],
            name="fk_supplier_item_links_ingredient",
            ondelete="CASCADE",
        ),
        sa.CheckConstraint("factor > 0", name="ck_supplier_item_links_factor_positive"),
    )

    op.add_column("stock_entries", sa.Column("invoice_id", sa.Text(), nullable=True))
    op.add_column("stock_entries", sa.Column("invoice_item", sa.Integer(), nullable=True))
    op.create_foreign_key(
        "fk_stock_entries_invoice",
        "stock_entries",
        "invoices",
        ["tenant_id", "unit_id", "invoice_id"],
        ["tenant_id", "unit_id", "id"],
        ondelete="RESTRICT",
    )
    op.create_index(
        "uq_stock_entries_invoice_item",
        "stock_entries",
        ["invoice_id", "invoice_item"],
        unique=True,
        postgresql_where=sa.text("invoice_id IS NOT NULL"),
    )
    op.drop_constraint(_KIND, "stock_entries", type_="check")
    op.create_check_constraint(
        _KIND, "stock_entries", "kind IN ('receipt', 'loss', 'count', 'reversal', 'invoice')"
    )
    op.drop_constraint(_DELTA, "stock_entries", type_="check")
    op.create_check_constraint(
        _DELTA,
        "stock_entries",
        "CASE kind WHEN 'receipt' THEN delta > 0 WHEN 'invoice' THEN delta > 0 "
        "WHEN 'loss' THEN delta < 0 "
        "WHEN 'count' THEN balance_after >= 0 ELSE delta <> 0 END",
    )
    op.create_check_constraint(
        "ck_stock_entries_invoice_iff_kind",
        "stock_entries",
        "(kind = 'invoice') = (invoice_id IS NOT NULL) "
        "AND (invoice_id IS NULL) = (invoice_item IS NULL)",
    )


def downgrade() -> None:
    op.drop_constraint("ck_stock_entries_invoice_iff_kind", "stock_entries", type_="check")
    op.drop_constraint(_DELTA, "stock_entries", type_="check")
    op.create_check_constraint(
        _DELTA,
        "stock_entries",
        "CASE kind WHEN 'receipt' THEN delta > 0 WHEN 'loss' THEN delta < 0 "
        "WHEN 'count' THEN balance_after >= 0 ELSE delta <> 0 END",
    )
    op.drop_constraint(_KIND, "stock_entries", type_="check")
    op.create_check_constraint(
        _KIND, "stock_entries", "kind IN ('receipt', 'loss', 'count', 'reversal')"
    )
    op.drop_index("uq_stock_entries_invoice_item", table_name="stock_entries")
    op.drop_constraint("fk_stock_entries_invoice", "stock_entries", type_="foreignkey")
    op.drop_column("stock_entries", "invoice_item")
    op.drop_column("stock_entries", "invoice_id")
    op.drop_table("supplier_item_links")
    op.drop_table("invoices")
