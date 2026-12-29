"""catalog — dados de cardápio por produto e esgotado por unidade (Stage 11.3, ADR 11.3.0001).

Cria `menu_items` e `sold_out_products`, e a chave `(tenant_id, id)` de `products`, que as duas
referenciam: assim a linha de um restaurante não aponta para o produto de outro. Produto que já
existia fica sem linha em `menu_items`, isto é, fora do cardápio. `unit_id` é opaco, sem FK para
identity (ADR 3.3.0002).

Revision ID: 0021
Revises: 0020
Create Date: 2026-12-28
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0021"
down_revision: str | None = "0020"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_unique_constraint("uq_products_tenant_id", "products", ["tenant_id", "id"])
    op.create_table(
        "menu_items",
        sa.Column("tenant_id", sa.Text(), nullable=False),
        sa.Column("product_id", sa.Text(), nullable=False),
        sa.Column("price", sa.Numeric(10, 2), nullable=True),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("on_menu", sa.Boolean(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.PrimaryKeyConstraint("tenant_id", "product_id", name="pk_menu_items"),
        sa.ForeignKeyConstraint(
            ["tenant_id", "product_id"],
            ["products.tenant_id", "products.id"],
            name="fk_menu_items_product",
            ondelete="RESTRICT",
        ),
        sa.CheckConstraint("price >= 0", name="ck_menu_items_price_not_negative"),
        sa.CheckConstraint("version >= 1", name="ck_menu_items_version_positive"),
    )
    op.create_table(
        "sold_out_products",
        sa.Column("tenant_id", sa.Text(), nullable=False),
        sa.Column("unit_id", sa.Text(), nullable=False),
        sa.Column("product_id", sa.Text(), nullable=False),
        sa.PrimaryKeyConstraint("tenant_id", "unit_id", "product_id", name="pk_sold_out_products"),
        sa.ForeignKeyConstraint(
            ["tenant_id", "product_id"],
            ["products.tenant_id", "products.id"],
            name="fk_sold_out_products_product",
            ondelete="RESTRICT",
        ),
    )


def downgrade() -> None:
    op.drop_table("sold_out_products")
    op.drop_table("menu_items")
    op.drop_constraint("uq_products_tenant_id", "products", type_="unique")
