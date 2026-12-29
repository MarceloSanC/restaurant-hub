"""pos — a venda diária por unidade e produto do PDV (Stage 10.1, ADR 10.1.0001).

Cria `sales_days` e `sales_day_products`, o schema de
`features/pos/adapters/out/postgres/tables.py`. Escrita à mão, com o conjunto de origens congelado
aqui: a migration descreve o schema do dia em que foi aplicada.

Revision ID: 0016
Revises: 0015
Create Date: 2026-12-28
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0016"
down_revision: str | None = "0015"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "sales_days",
        sa.Column("tenant_id", sa.Text(), nullable=False),
        sa.Column("unit_id", sa.Text(), nullable=False),
        sa.Column("day", sa.Date(), nullable=False),
        sa.Column("source", sa.Text(), nullable=False),
        sa.Column("imported_by", sa.Text(), nullable=True),
        sa.Column("imported_at", sa.TIMESTAMP(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("tenant_id", "unit_id", "day", name="pk_sales_days"),
        sa.CheckConstraint("source IN ('file', 'sync')", name="ck_sales_days_source_known"),
        sa.CheckConstraint(
            "source <> 'file' OR imported_by IS NOT NULL", name="ck_sales_days_file_has_author"
        ),
    )
    op.create_table(
        "sales_day_products",
        sa.Column("tenant_id", sa.Text(), nullable=False),
        sa.Column("unit_id", sa.Text(), nullable=False),
        sa.Column("day", sa.Date(), nullable=False),
        sa.Column("product_code", sa.Text(), nullable=False),
        sa.Column("product_name", sa.Text(), nullable=False),
        sa.Column("quantity", sa.Numeric(12, 3), nullable=False),
        sa.Column("amount", sa.Numeric(14, 2), nullable=False),
        sa.PrimaryKeyConstraint(
            "tenant_id", "unit_id", "day", "product_code", name="pk_sales_day_products"
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "unit_id", "day"],
            ["sales_days.tenant_id", "sales_days.unit_id", "sales_days.day"],
            name="fk_sales_day_products_day",
            ondelete="CASCADE",
        ),
        sa.CheckConstraint("quantity > 0", name="ck_sales_day_products_quantity_positive"),
        sa.CheckConstraint("amount >= 0", name="ck_sales_day_products_amount_not_negative"),
    )


def downgrade() -> None:
    op.drop_table("sales_day_products")
    op.drop_table("sales_days")
