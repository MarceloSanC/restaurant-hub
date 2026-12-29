"""delivery — a chave do envio ao criar entregador e entrega (issue #437, ADR 12.1.0001).

Acrescenta `request_key` em `couriers` e em `deliveries`, nula no que já está gravado e no que
chega sem chave, e a unicidade dela por unidade: é o que impede o envio repetido de criar outro,
também quando os dois chegam juntos. Os índices são parciais, porque a maioria não tem chave.

Revision ID: 0037
Revises: 0036
Create Date: 2026-12-29
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0037"
down_revision: str | None = "0036"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_TABLES = ("couriers", "deliveries")


def upgrade() -> None:
    for table in _TABLES:
        op.add_column(table, sa.Column("request_key", sa.Text(), nullable=True))
        op.create_index(
            f"uq_{table}_request",
            table,
            ["tenant_id", "unit_id", "request_key"],
            unique=True,
            postgresql_where=sa.text("request_key IS NOT NULL"),
        )


def downgrade() -> None:
    for table in reversed(_TABLES):
        op.drop_index(f"uq_{table}_request", table_name=table)
        op.drop_column(table, "request_key")
