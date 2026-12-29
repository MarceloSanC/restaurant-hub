"""ordering — a chave do envio do cliente (Stage 11.4, ADR 11.4.0001 §3).

Acrescenta `orders.request_key`, nula nos pedidos já gravados e nos do atendente, e a unicidade
dela por atendimento: é o que impede o envio repetido de virar outro pedido, também contra
escritor que contorne o lock. Nulo não conflita com nulo.

Revision ID: 0030
Revises: 0029
Create Date: 2026-12-28
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0030"
down_revision: str | None = "0029"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("orders", sa.Column("request_key", sa.Text(), nullable=True))
    op.create_unique_constraint(
        "uq_orders_service_request", "orders", ["service_id", "request_key"]
    )


def downgrade() -> None:
    op.drop_constraint("uq_orders_service_request", "orders", type_="unique")
    op.drop_column("orders", "request_key")
