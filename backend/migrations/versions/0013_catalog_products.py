"""catalog — os produtos vendidos do restaurante (Stage 9.1, ADR 9.1.0001).

Cria `products`, a primeira tabela do BC. Sem FK para `restaurants` (ADR 3.3.0002) e sem
default de servidor. Escrita à mão, como as anteriores.

**Numeração:** `0013` foi reservada para esta Stage, sobre a `0011`; a `0012` é de outra
branch da mesma onda, e quem integra as duas reencadeia.

Revision ID: 0013
Revises: 0011
Create Date: 2026-12-28
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0013"
down_revision: str | None = "0011"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "products",
        sa.Column("id", sa.Text(), nullable=False),
        sa.Column("tenant_id", sa.Text(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("group_name", sa.Text(), nullable=True),
        sa.Column("pos_code", sa.Text(), nullable=True),
        sa.Column("active", sa.Boolean(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_products"),
        sa.UniqueConstraint("tenant_id", "pos_code", name="uq_products_tenant_pos_code"),
        sa.CheckConstraint("version >= 1", name="ck_products_version_positive"),
    )


def downgrade() -> None:
    op.drop_table("products")
