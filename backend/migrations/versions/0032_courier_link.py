"""delivery — o link do entregador e por onde cada desfecho foi marcado (ADR 12.4.0001).

Cria `courier_links`, um link por saída, só com a impressão digital do valor, e acrescenta
`delivery_run_stops.settled_by`. O desfecho já gravado é da equipe: o link não existia.

O schema é o de `features/delivery/adapters/out/postgres/tables.py`, com os conjuntos fechados
congelados aqui.

Revision ID: 0032
Revises: 0030
Create Date: 2026-12-29
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0032"
down_revision: str | None = "0030"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("delivery_run_stops", sa.Column("settled_by", sa.Text(), nullable=True))
    op.execute("UPDATE delivery_run_stops SET settled_by = 'team' WHERE outcome IS NOT NULL")
    op.create_check_constraint(
        "ck_delivery_run_stops_settled_by_known",
        "delivery_run_stops",
        "settled_by IN ('team', 'courier_link')",
    )
    op.create_check_constraint(
        "ck_delivery_run_stops_settled_by_iff_outcome",
        "delivery_run_stops",
        "(outcome IS NULL) = (settled_by IS NULL)",
    )
    op.create_table(
        "courier_links",
        sa.Column("run_id", sa.Text(), nullable=False),
        sa.Column("tenant_id", sa.Text(), nullable=False),
        sa.Column("unit_id", sa.Text(), nullable=False),
        sa.Column("courier_id", sa.Text(), nullable=False),
        sa.Column("fingerprint", sa.Text(), nullable=False),
        sa.Column("issued_at", sa.TIMESTAMP(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("run_id", name="pk_courier_links"),
        sa.UniqueConstraint("fingerprint", name="uq_courier_links_fingerprint"),
        sa.ForeignKeyConstraint(
            ["tenant_id", "unit_id", "run_id"],
            ["delivery_runs.tenant_id", "delivery_runs.unit_id", "delivery_runs.id"],
            name="fk_courier_links_run",
            ondelete="RESTRICT",
        ),
        sa.CheckConstraint(
            "fingerprint ~ '^[0-9a-f]{64}$'", name="ck_courier_links_fingerprint_digest"
        ),
    )


def downgrade() -> None:
    op.drop_table("courier_links")
    op.drop_constraint(
        "ck_delivery_run_stops_settled_by_iff_outcome", "delivery_run_stops", type_="check"
    )
    op.drop_constraint(
        "ck_delivery_run_stops_settled_by_known", "delivery_run_stops", type_="check"
    )
    op.drop_column("delivery_run_stops", "settled_by")
