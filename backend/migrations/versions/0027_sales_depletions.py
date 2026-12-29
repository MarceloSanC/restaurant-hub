"""inventory — baixa do estoque pela venda do dia (Stage 9.6, ADR 9.6.0001).

Cria `sales_depletions` e põe no livro o tipo `sale`, com as colunas que apontam o dia vendido e a
revisão da baixa. Cria também o índice da última contagem de cada insumo. Escrita à mão, com os
conjuntos fechados congelados aqui.

O `downgrade` **falha** se houver lançamento de venda: o schema anterior não tem como guardá-lo, e
apagar linha do livro mudaria o saldo.

Revision ID: 0027
Revises: 0026
Create Date: 2026-12-28
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0027"
down_revision: str | None = "0026"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_KIND = "ck_stock_entries_kind_known"
_DELTA = "ck_stock_entries_delta_matches_kind"


def upgrade() -> None:
    op.create_table(
        "sales_depletions",
        sa.Column("tenant_id", sa.Text(), nullable=False),
        sa.Column("unit_id", sa.Text(), nullable=False),
        sa.Column("day", sa.Date(), nullable=False),
        sa.Column("revision", sa.Integer(), nullable=False),
        sa.Column("first_depleted_at", sa.TIMESTAMP(timezone=True), nullable=False),
        sa.Column("depleted_by", sa.Text(), nullable=False),
        sa.Column("depleted_at", sa.TIMESTAMP(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("tenant_id", "unit_id", "day", name="pk_sales_depletions"),
        sa.CheckConstraint("revision >= 1", name="ck_sales_depletions_revision_positive"),
    )

    op.add_column("stock_entries", sa.Column("sales_day", sa.Date(), nullable=True))
    op.add_column("stock_entries", sa.Column("sales_revision", sa.Integer(), nullable=True))
    op.create_foreign_key(
        "fk_stock_entries_sales_day",
        "stock_entries",
        "sales_depletions",
        ["tenant_id", "unit_id", "sales_day"],
        ["tenant_id", "unit_id", "day"],
        ondelete="RESTRICT",
    )
    op.create_index(
        "uq_stock_entries_sales_day",
        "stock_entries",
        ["tenant_id", "unit_id", "sales_day", "ingredient_id", "sales_revision"],
        unique=True,
        postgresql_where=sa.text("sales_day IS NOT NULL"),
    )
    op.create_index(
        "ix_stock_entries_counts",
        "stock_entries",
        ["tenant_id", "unit_id", "ingredient_id", "recorded_at"],
        postgresql_where=sa.text("kind = 'count'"),
    )
    op.drop_constraint(_KIND, "stock_entries", type_="check")
    op.create_check_constraint(
        _KIND,
        "stock_entries",
        "kind IN ('receipt', 'loss', 'count', 'reversal', 'invoice', 'sale')",
    )
    op.drop_constraint(_DELTA, "stock_entries", type_="check")
    op.create_check_constraint(
        _DELTA,
        "stock_entries",
        "CASE kind WHEN 'receipt' THEN delta > 0 WHEN 'invoice' THEN delta > 0 "
        "WHEN 'loss' THEN delta < 0 WHEN 'sale' THEN delta < 0 "
        "WHEN 'count' THEN balance_after >= 0 ELSE delta <> 0 END",
    )
    op.create_check_constraint(
        "ck_stock_entries_sales_day_iff_kind",
        "stock_entries",
        "(kind = 'sale') = (sales_day IS NOT NULL) "
        "AND (sales_day IS NULL) = (sales_revision IS NULL)",
    )


def downgrade() -> None:
    op.drop_constraint("ck_stock_entries_sales_day_iff_kind", "stock_entries", type_="check")
    op.drop_constraint(_DELTA, "stock_entries", type_="check")
    op.create_check_constraint(
        _DELTA,
        "stock_entries",
        "CASE kind WHEN 'receipt' THEN delta > 0 WHEN 'invoice' THEN delta > 0 "
        "WHEN 'loss' THEN delta < 0 "
        "WHEN 'count' THEN balance_after >= 0 ELSE delta <> 0 END",
    )
    op.drop_constraint(_KIND, "stock_entries", type_="check")
    op.create_check_constraint(
        _KIND, "stock_entries", "kind IN ('receipt', 'loss', 'count', 'reversal', 'invoice')"
    )
    op.drop_index("ix_stock_entries_counts", table_name="stock_entries")
    op.drop_index("uq_stock_entries_sales_day", table_name="stock_entries")
    op.drop_constraint("fk_stock_entries_sales_day", "stock_entries", type_="foreignkey")
    op.drop_column("stock_entries", "sales_revision")
    op.drop_column("stock_entries", "sales_day")
    op.drop_table("sales_depletions")
