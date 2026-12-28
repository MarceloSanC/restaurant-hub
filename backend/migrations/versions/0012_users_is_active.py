"""identity — desativar e reativar conta (issue #259, ADR 0.0.0036).

Acrescenta `users.is_active BOOLEAN NOT NULL`. Toda conta gravada nasce ativa, e o default de
servidor `true` fica: é o do domínio (`User.is_active`), como o fuso de `units`.

O `downgrade` tira a coluna, e com ela **quais contas estavam desativadas**: elas voltam a
entrar.

Escrita à mão, como as anteriores.

Revision ID: 0012
Revises: 0011
Create Date: 2026-12-28
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0012"
down_revision: str | None = "0011"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "users",
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
    )


def downgrade() -> None:
    op.drop_column("users", "is_active")
