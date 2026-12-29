"""delivery — entregadores e entregas próprias (Stage 12.2, ADR 12.1.0001).

Cria `couriers` e `deliveries`, o schema de `features/delivery/adapters/out/postgres/tables.py`.
Escrita à mão, com os conjuntos fechados congelados aqui: a migration descreve o schema do dia
em que foi aplicada.

As colunas do cliente são anuláveis por causa do prazo de guarda (ADR 12.1.0002).

Revision ID: 0018
Revises: 0017
Create Date: 2026-12-28
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0018"
down_revision: str | None = "0017"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "couriers",
        sa.Column("id", sa.Text(), nullable=False),
        sa.Column("tenant_id", sa.Text(), nullable=False),
        sa.Column("unit_id", sa.Text(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("phone", sa.Text(), nullable=False),
        sa.Column("active", sa.Boolean(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_couriers"),
        sa.UniqueConstraint("tenant_id", "unit_id", "id", name="uq_couriers_address"),
        sa.CheckConstraint("version >= 1", name="ck_couriers_version_positive"),
    )
    op.create_table(
        "deliveries",
        sa.Column("id", sa.Text(), nullable=False),
        sa.Column("tenant_id", sa.Text(), nullable=False),
        sa.Column("unit_id", sa.Text(), nullable=False),
        sa.Column("customer_name", sa.Text(), nullable=True),
        sa.Column("customer_address", sa.Text(), nullable=True),
        sa.Column("customer_phone", sa.Text(), nullable=True),
        sa.Column("amount_due", sa.Numeric(10, 2), nullable=False),
        sa.Column("note", sa.Text(), nullable=True),
        sa.Column("status", sa.Text(), nullable=False),
        sa.Column("courier_id", sa.Text(), nullable=True),
        sa.Column("not_delivered_reason", sa.Text(), nullable=True),
        sa.Column("created_at", sa.TIMESTAMP(timezone=True), nullable=False),
        sa.Column("dispatched_at", sa.TIMESTAMP(timezone=True), nullable=True),
        sa.Column("finished_at", sa.TIMESTAMP(timezone=True), nullable=True),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_deliveries"),
        sa.ForeignKeyConstraint(
            ["tenant_id", "unit_id", "courier_id"],
            ["couriers.tenant_id", "couriers.unit_id", "couriers.id"],
            name="fk_deliveries_courier",
            ondelete="RESTRICT",
        ),
        sa.CheckConstraint("version >= 1", name="ck_deliveries_version_positive"),
        sa.CheckConstraint("amount_due >= 0", name="ck_deliveries_amount_due_not_negative"),
        sa.CheckConstraint(
            "status IN ('pending', 'en_route', 'delivered', 'not_delivered')",
            name="ck_deliveries_status_known",
        ),
        sa.CheckConstraint(
            "not_delivered_reason IN ('customer_absent', 'address_not_found', "
            "'customer_refused', 'cancelled', 'other')",
            name="ck_deliveries_reason_known",
        ),
        sa.CheckConstraint(
            "(customer_name IS NULL) = (customer_address IS NULL) AND (customer_name IS NOT NULL "
            "OR (customer_phone IS NULL AND note IS NULL))",
            name="ck_deliveries_customer_whole_or_erased",
        ),
        sa.CheckConstraint(
            "(courier_id IS NULL) = (dispatched_at IS NULL)",
            name="ck_deliveries_courier_iff_dispatched",
        ),
        sa.CheckConstraint(
            "CASE status WHEN 'pending' THEN courier_id IS NULL "
            "WHEN 'not_delivered' THEN true ELSE courier_id IS NOT NULL END",
            name="ck_deliveries_courier_matches_status",
        ),
        sa.CheckConstraint(
            "(status IN ('delivered', 'not_delivered')) = (finished_at IS NOT NULL)",
            name="ck_deliveries_finished_iff_final",
        ),
        sa.CheckConstraint(
            "(status = 'not_delivered') = (not_delivered_reason IS NOT NULL)",
            name="ck_deliveries_reason_iff_not_delivered",
        ),
    )
    op.create_index(
        "ix_deliveries_unit_created", "deliveries", ["tenant_id", "unit_id", "created_at"]
    )


def downgrade() -> None:
    op.drop_table("deliveries")
    op.drop_table("couriers")
