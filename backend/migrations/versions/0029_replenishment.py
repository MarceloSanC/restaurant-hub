"""inventory — ponto de reposição e quem recebe o aviso (Stage 9.7, ADR 9.7.0001).

Cria `reorder_points` e `stock_alert_subscriptions`, como em
`features/inventory/adapters/out/postgres/tables.py`. Nenhum backfill: insumo sem ponto não gera
aviso, e o aviso nasce desligado para todos. `unit_id` e `user_id` são de identity e não têm FK
(ADR 3.3.0002). Escrita à mão, como as anteriores.

Revision ID: 0029
Revises: 0023
Create Date: 2026-12-28
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0029"
down_revision: str | None = "0023"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "reorder_points",
        sa.Column("tenant_id", sa.Text(), nullable=False),
        sa.Column("unit_id", sa.Text(), nullable=False),
        sa.Column("ingredient_id", sa.Text(), nullable=False),
        sa.Column("quantity", sa.Numeric(20, 3), nullable=False),
        sa.PrimaryKeyConstraint("tenant_id", "unit_id", "ingredient_id", name="pk_reorder_points"),
        sa.ForeignKeyConstraint(
            ["tenant_id", "ingredient_id"],
            ["ingredients.tenant_id", "ingredients.id"],
            name="fk_reorder_points_ingredient",
            ondelete="CASCADE",
        ),
        sa.CheckConstraint("quantity >= 0", name="ck_reorder_points_quantity_not_negative"),
    )
    op.create_table(
        "stock_alert_subscriptions",
        sa.Column("tenant_id", sa.Text(), nullable=False),
        sa.Column("unit_id", sa.Text(), nullable=False),
        sa.Column("user_id", sa.Text(), nullable=False),
        sa.PrimaryKeyConstraint(
            "tenant_id", "unit_id", "user_id", name="pk_stock_alert_subscriptions"
        ),
    )


def downgrade() -> None:
    op.drop_table("stock_alert_subscriptions")
    op.drop_table("reorder_points")
