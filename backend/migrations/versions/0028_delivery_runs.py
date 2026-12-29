"""delivery — saídas com paradas em ordem (Stage 12.3, ADR 12.3.0001).

Cria `delivery_runs` e `delivery_run_stops`, e a chave `uq_deliveries_address`, que a FK composta
das paradas referencia. O schema é o de `features/delivery/adapters/out/postgres/tables.py`, com os
conjuntos fechados congelados aqui.

**Sem backfill**: a entrega que já estava em rota segue sem saída e termina pelas rotas dela.

Revision ID: 0028
Revises: 0027
Create Date: 2026-12-28
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0028"
down_revision: str | None = "0027"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_unique_constraint(
        "uq_deliveries_address", "deliveries", ["tenant_id", "unit_id", "id"]
    )
    op.create_table(
        "delivery_runs",
        sa.Column("id", sa.Text(), nullable=False),
        sa.Column("tenant_id", sa.Text(), nullable=False),
        sa.Column("unit_id", sa.Text(), nullable=False),
        sa.Column("courier_id", sa.Text(), nullable=False),
        sa.Column("status", sa.Text(), nullable=False),
        sa.Column("created_at", sa.TIMESTAMP(timezone=True), nullable=False),
        sa.Column("departed_at", sa.TIMESTAMP(timezone=True), nullable=True),
        sa.Column("finished_at", sa.TIMESTAMP(timezone=True), nullable=True),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_delivery_runs"),
        sa.UniqueConstraint("tenant_id", "unit_id", "id", name="uq_delivery_runs_address"),
        sa.ForeignKeyConstraint(
            ["tenant_id", "unit_id", "courier_id"],
            ["couriers.tenant_id", "couriers.unit_id", "couriers.id"],
            name="fk_delivery_runs_courier",
            ondelete="RESTRICT",
        ),
        sa.CheckConstraint("version >= 1", name="ck_delivery_runs_version_positive"),
        sa.CheckConstraint(
            "status IN ('planned', 'en_route', 'finished', 'cancelled')",
            name="ck_delivery_runs_status_known",
        ),
        sa.CheckConstraint(
            "(status IN ('en_route', 'finished')) = (departed_at IS NOT NULL)",
            name="ck_delivery_runs_departed_iff_left",
        ),
        sa.CheckConstraint(
            "(status IN ('finished', 'cancelled')) = (finished_at IS NOT NULL)",
            name="ck_delivery_runs_finished_iff_closed",
        ),
    )
    op.create_index(
        "ix_delivery_runs_unit_created", "delivery_runs", ["tenant_id", "unit_id", "created_at"]
    )
    op.create_table(
        "delivery_run_stops",
        sa.Column("tenant_id", sa.Text(), nullable=False),
        sa.Column("unit_id", sa.Text(), nullable=False),
        sa.Column("run_id", sa.Text(), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("delivery_id", sa.Text(), nullable=False),
        sa.Column("active", sa.Boolean(), nullable=False),
        sa.Column("outcome", sa.Text(), nullable=True),
        sa.Column("not_delivered_reason", sa.Text(), nullable=True),
        sa.Column("finished_at", sa.TIMESTAMP(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("run_id", "position", name="pk_delivery_run_stops"),
        sa.UniqueConstraint("run_id", "delivery_id", name="uq_delivery_run_stops_delivery"),
        sa.ForeignKeyConstraint(
            ["tenant_id", "unit_id", "run_id"],
            ["delivery_runs.tenant_id", "delivery_runs.unit_id", "delivery_runs.id"],
            name="fk_delivery_run_stops_run",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "unit_id", "delivery_id"],
            ["deliveries.tenant_id", "deliveries.unit_id", "deliveries.id"],
            name="fk_delivery_run_stops_delivery",
            ondelete="RESTRICT",
        ),
        sa.CheckConstraint("position >= 1", name="ck_delivery_run_stops_position_positive"),
        sa.CheckConstraint(
            "outcome IN ('delivered', 'not_delivered')",
            name="ck_delivery_run_stops_outcome_known",
        ),
        sa.CheckConstraint(
            "not_delivered_reason IN ('customer_absent', 'address_not_found', "
            "'customer_refused', 'cancelled', 'other')",
            name="ck_delivery_run_stops_reason_known",
        ),
        sa.CheckConstraint(
            "(outcome IS NULL) = (finished_at IS NULL)",
            name="ck_delivery_run_stops_finished_iff_outcome",
        ),
        sa.CheckConstraint(
            "(outcome IS NOT DISTINCT FROM 'not_delivered') = (not_delivered_reason IS NOT NULL)",
            name="ck_delivery_run_stops_reason_iff_not_delivered",
        ),
    )
    op.create_index(
        "uq_delivery_run_stops_active_delivery",
        "delivery_run_stops",
        ["delivery_id"],
        unique=True,
        postgresql_where=sa.text("active"),
    )


def downgrade() -> None:
    op.drop_table("delivery_run_stops")
    op.drop_table("delivery_runs")
    op.drop_constraint("uq_deliveries_address", "deliveries", type_="unique")
