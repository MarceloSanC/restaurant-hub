"""delivery — que pedido do PDV virou que entrega (Stage 12.5, ADR 12.5.0001).

Cria `delivery_pos_orders`, vazia: a entrega digitada não tem linha aqui. A chave primária impede o
mesmo pedido de virar duas entregas na unidade, também contra escritor que contorne o lock. Não
guarda dado do cliente; a linha fica quando ele é apagado, para o pedido não voltar.

Revision ID: 0034
Revises: 0030
Create Date: 2026-12-29
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0034"
down_revision: str | None = "0030"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "delivery_pos_orders",
        sa.Column("tenant_id", sa.Text(), nullable=False),
        sa.Column("unit_id", sa.Text(), nullable=False),
        sa.Column("order_id", sa.Text(), nullable=False),
        sa.Column("delivery_id", sa.Text(), nullable=False),
        sa.Column("cancellation_seen", sa.Boolean(), nullable=False),
        sa.PrimaryKeyConstraint("tenant_id", "unit_id", "order_id", name="pk_delivery_pos_orders"),
        sa.UniqueConstraint("delivery_id", name="uq_delivery_pos_orders_delivery"),
        sa.ForeignKeyConstraint(
            ["tenant_id", "unit_id", "delivery_id"],
            ["deliveries.tenant_id", "deliveries.unit_id", "deliveries.id"],
            name="fk_delivery_pos_orders_delivery",
            ondelete="RESTRICT",
        ),
        sa.CheckConstraint("order_id <> ''", name="ck_delivery_pos_orders_order_id_not_empty"),
    )


def downgrade() -> None:
    op.drop_table("delivery_pos_orders")
