"""identity — o nome da pessoa na conta (issue #437, ADR 0.0.0039).

Acrescenta `users.name`, nula: as contas já gravadas ficam sem nome, e nenhuma linha é preenchida
a partir do cadastro de funcionários, que é de outro bounded context.

O `downgrade` tira a coluna, e com ela os nomes.

Revision ID: 0036
Revises: 0035
Create Date: 2026-12-29
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0036"
down_revision: str | None = "0035"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("users", sa.Column("name", sa.Text(), nullable=True))


def downgrade() -> None:
    op.drop_column("users", "name")
