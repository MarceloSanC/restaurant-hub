"""inventory — a ficha técnica dos produtos (Stage 9.5, ADR 9.5.0001).

Cria `recipes` e `recipe_items`, como em
`features/inventory/adapters/out/postgres/tables.py`. `product_id` é de catalog e não tem FK
(ADR 3.3.0002). Escrita à mão, como as anteriores.

Revision ID: 0022
Revises: 0021
Create Date: 2026-12-28
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0022"
down_revision: str | None = "0021"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "recipes",
        sa.Column("tenant_id", sa.Text(), nullable=False),
        sa.Column("product_id", sa.Text(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.PrimaryKeyConstraint("tenant_id", "product_id", name="pk_recipes"),
        sa.CheckConstraint("version >= 1", name="ck_recipes_version_positive"),
    )
    op.create_table(
        "recipe_items",
        sa.Column("tenant_id", sa.Text(), nullable=False),
        sa.Column("product_id", sa.Text(), nullable=False),
        sa.Column("ingredient_id", sa.Text(), nullable=False),
        sa.Column("quantity", sa.Numeric(20, 3), nullable=False),
        sa.PrimaryKeyConstraint("tenant_id", "product_id", "ingredient_id", name="pk_recipe_items"),
        sa.ForeignKeyConstraint(
            ["tenant_id", "product_id"],
            ["recipes.tenant_id", "recipes.product_id"],
            name="fk_recipe_items_recipe",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "ingredient_id"],
            ["ingredients.tenant_id", "ingredients.id"],
            name="fk_recipe_items_ingredient",
            ondelete="RESTRICT",
        ),
        sa.CheckConstraint("quantity > 0", name="ck_recipe_items_quantity_positive"),
    )
    op.create_index("ix_recipe_items_ingredient", "recipe_items", ["tenant_id", "ingredient_id"])


def downgrade() -> None:
    op.drop_table("recipe_items")
    op.drop_table("recipes")
