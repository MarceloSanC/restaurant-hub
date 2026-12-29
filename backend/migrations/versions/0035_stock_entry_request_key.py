"""inventory — a chave do envio na entrada e na perda de estoque (issue #426, ADR 9.2.0001).

Acrescenta `stock_entries.request_key`, nula nos lançamentos já gravados e nos que chegam sem
chave, e a unicidade dela por livro: é o que impede o envio repetido de virar outro lançamento,
também contra escritor que contorne o lock. O índice é parcial, porque a maioria não tem chave.

Revision ID: 0035
Revises: 0034
Create Date: 2026-12-29
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0035"
down_revision: str | None = "0034"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("stock_entries", sa.Column("request_key", sa.Text(), nullable=True))
    op.create_index(
        "uq_stock_entries_request",
        "stock_entries",
        ["tenant_id", "unit_id", "ingredient_id", "request_key"],
        unique=True,
        postgresql_where=sa.text("request_key IS NOT NULL"),
    )


def downgrade() -> None:
    op.drop_index("uq_stock_entries_request", table_name="stock_entries")
    op.drop_column("stock_entries", "request_key")
