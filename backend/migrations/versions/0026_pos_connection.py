"""pos — a ligação com o PDV: chaves cifradas e loja por unidade (Stage 10.3).

Cria `pos_credentials` (ADR 10.3.0001) e `pos_shop_links` (ADR 10.3.0002), o schema de
`features/pos/adapters/out/postgres/tables.py`. O `downgrade` apaga as chaves: o dono as grava de
novo.

Revision ID: 0026
Revises: 0016
Create Date: 2026-12-28
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0026"
down_revision: str | None = "0016"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "pos_credentials",
        sa.Column("tenant_id", sa.Text(), nullable=False),
        sa.Column("key_id", sa.Text(), nullable=False),
        sa.Column("sealed", sa.Text(), nullable=False),
        sa.Column("saved_by", sa.Text(), nullable=False),
        sa.Column("saved_at", sa.TIMESTAMP(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("tenant_id", name="pk_pos_credentials"),
    )
    op.create_table(
        "pos_shop_links",
        sa.Column("tenant_id", sa.Text(), nullable=False),
        sa.Column("unit_id", sa.Text(), nullable=False),
        sa.Column("shop_id", sa.Text(), nullable=False),
        sa.Column("shop_name", sa.Text(), nullable=False),
        sa.Column("linked_by", sa.Text(), nullable=False),
        sa.Column("linked_at", sa.TIMESTAMP(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("tenant_id", "unit_id", name="pk_pos_shop_links"),
        sa.UniqueConstraint("tenant_id", "shop_id", name="uq_pos_shop_links_shop"),
    )


def downgrade() -> None:
    op.drop_table("pos_shop_links")
    op.drop_table("pos_credentials")
