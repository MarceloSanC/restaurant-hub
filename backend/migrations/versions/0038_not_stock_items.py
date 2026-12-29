"""inventory — o item da nota que não é estoque (issue #445, ADR 9.4.0003).

Em `supplier_item_links`, o insumo e o fator passam a poder faltar, os dois juntos: a linha sem eles
é a marca "não é estoque". Cria `invoice_not_stock_items`, com os itens marcados de cada nota que
entrou. As ligações já gravadas não mudam.

O `downgrade` apaga as marcas, que o schema anterior não tem como guardar, e a lista de itens das
notas: esses itens voltam a pedir ligação na nota seguinte. O livro e o saldo não mudam.

Revision ID: 0038
Revises: 0037
Create Date: 2026-12-29
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0038"
down_revision: str | None = "0037"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_LINKED_OR_MARKED = "ck_supplier_item_links_linked_or_marked"


def upgrade() -> None:
    op.alter_column("supplier_item_links", "ingredient_id", nullable=True)
    op.alter_column("supplier_item_links", "factor", nullable=True)
    op.create_check_constraint(
        _LINKED_OR_MARKED,
        "supplier_item_links",
        "(ingredient_id IS NULL) = (factor IS NULL)",
    )
    op.create_table(
        "invoice_not_stock_items",
        sa.Column("tenant_id", sa.Text(), nullable=False),
        sa.Column("unit_id", sa.Text(), nullable=False),
        sa.Column("invoice_id", sa.Text(), nullable=False),
        sa.Column("item_number", sa.Integer(), nullable=False),
        sa.Column("item_code", sa.Text(), nullable=False),
        sa.Column("item_unit", sa.Text(), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("sold_quantity", sa.Numeric(), nullable=False),
        sa.Column("total", sa.Numeric(), nullable=False),
        sa.PrimaryKeyConstraint("invoice_id", "item_number", name="pk_invoice_not_stock_items"),
        sa.ForeignKeyConstraint(
            ["tenant_id", "unit_id", "invoice_id"],
            ["invoices.tenant_id", "invoices.unit_id", "invoices.id"],
            name="fk_invoice_not_stock_items_invoice",
            ondelete="RESTRICT",
        ),
        sa.CheckConstraint(
            "sold_quantity > 0", name="ck_invoice_not_stock_items_quantity_positive"
        ),
    )


def downgrade() -> None:
    op.drop_table("invoice_not_stock_items")
    op.drop_constraint(_LINKED_OR_MARKED, "supplier_item_links", type_="check")
    op.execute("DELETE FROM supplier_item_links WHERE ingredient_id IS NULL")
    op.alter_column("supplier_item_links", "factor", nullable=False)
    op.alter_column("supplier_item_links", "ingredient_id", nullable=False)
