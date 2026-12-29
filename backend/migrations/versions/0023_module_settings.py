"""identity — os módulos ligados por restaurante (Stage 13.6, ADR 13.6.0001).

Cria `module_settings`, uma linha por restaurante que já gravou. **Nenhum backfill**: quem não
tem linha recebe o default do código, que liga os módulos que já têm tela.

`modules` guarda a escolha por módulo (`{"timeclock": false, …}`), sem `CHECK` da lista: módulo
novo não pede migration.

Revision ID: 0023
Revises: 0022
Create Date: 2026-12-28
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0023"
down_revision: str | None = "0022"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "module_settings",
        sa.Column("restaurant_id", sa.Text(), nullable=False),
        sa.Column("modules", postgresql.JSONB(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.PrimaryKeyConstraint("restaurant_id", name="pk_module_settings"),
        sa.ForeignKeyConstraint(
            ["restaurant_id"], ["restaurants.id"], name="fk_module_settings_restaurant"
        ),
        sa.CheckConstraint("version >= 1", name="ck_module_settings_version_positive"),
    )


def downgrade() -> None:
    op.drop_table("module_settings")
