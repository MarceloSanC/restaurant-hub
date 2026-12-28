"""inventory — insumos e o livro de lançamentos (Stage 9.2, ADR 9.2.0001).

Cria `ingredients` e `stock_entries`, o schema de
`features/inventory/adapters/out/postgres/tables.py`. Escrita à mão, com os conjuntos
fechados congelados aqui: a migration descreve o schema do dia em que foi aplicada.

**Tipo novo de lançamento** (nota de compra na 9.4, venda na 9.6) troca
`ck_stock_entries_kind_known` e `ck_stock_entries_delta_matches_kind` na migration da Stage
que o cria.

**Numeração:** `0014`, reservada pela orquestração; `down_revision` aponta para a última desta
branch e é reencadeado na integração.

Revision ID: 0014
Revises: 0011
Create Date: 2026-12-28
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0014"
down_revision: str | None = "0011"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_QUANTITY = sa.Numeric(20, 3)


def upgrade() -> None:
    op.create_table(
        "ingredients",
        sa.Column("id", sa.Text(), nullable=False),
        sa.Column("tenant_id", sa.Text(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("measure", sa.Text(), nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_ingredients"),
        sa.UniqueConstraint("tenant_id", "id", name="uq_ingredients_tenant_id"),
        sa.UniqueConstraint("tenant_id", "name", name="uq_ingredients_tenant_name"),
        sa.CheckConstraint(
            "measure IN ('kg', 'g', 'l', 'ml', 'piece')", name="ck_ingredients_measure_known"
        ),
    )
    op.create_table(
        "stock_entries",
        sa.Column("tenant_id", sa.Text(), nullable=False),
        sa.Column("unit_id", sa.Text(), nullable=False),
        sa.Column("ingredient_id", sa.Text(), nullable=False),
        sa.Column("number", sa.Integer(), nullable=False),
        sa.Column("kind", sa.Text(), nullable=False),
        sa.Column("delta", _QUANTITY, nullable=False),
        sa.Column("balance_after", _QUANTITY, nullable=False),
        sa.Column("recorded_by", sa.Text(), nullable=False),
        sa.Column("recorded_at", sa.TIMESTAMP(timezone=True), nullable=False),
        sa.Column("note", sa.Text(), nullable=True),
        sa.Column("reverses", sa.Integer(), nullable=True),
        sa.PrimaryKeyConstraint(
            "tenant_id", "unit_id", "ingredient_id", "number", name="pk_stock_entries"
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "ingredient_id"],
            ["ingredients.tenant_id", "ingredients.id"],
            name="fk_stock_entries_ingredient",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "unit_id", "ingredient_id", "reverses"],
            [
                "stock_entries.tenant_id",
                "stock_entries.unit_id",
                "stock_entries.ingredient_id",
                "stock_entries.number",
            ],
            name="fk_stock_entries_reverses",
            ondelete="RESTRICT",
        ),
        sa.UniqueConstraint(
            "tenant_id", "unit_id", "ingredient_id", "reverses", name="uq_stock_entries_reverses"
        ),
        sa.CheckConstraint(
            "kind IN ('receipt', 'loss', 'count', 'reversal')", name="ck_stock_entries_kind_known"
        ),
        sa.CheckConstraint("number >= 1", name="ck_stock_entries_number_positive"),
        sa.CheckConstraint(
            "number > 1 OR balance_after = delta", name="ck_stock_entries_first_from_zero"
        ),
        sa.CheckConstraint(
            "(kind = 'reversal') = (reverses IS NOT NULL)",
            name="ck_stock_entries_reverses_iff_reversal",
        ),
        sa.CheckConstraint(
            "CASE kind WHEN 'receipt' THEN delta > 0 WHEN 'loss' THEN delta < 0 "
            "WHEN 'count' THEN balance_after >= 0 ELSE delta <> 0 END",
            name="ck_stock_entries_delta_matches_kind",
        ),
    )


def downgrade() -> None:
    op.drop_table("stock_entries")
    op.drop_table("ingredients")
