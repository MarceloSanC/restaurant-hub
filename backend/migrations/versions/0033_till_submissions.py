"""ordering — o envio de cada pedido ao caixa (Stage 11.5, ADR 11.5.0001).

Cria `till_submissions`, vazia: o pedido feito antes dela não vai ao PDV, e a unidade sem PDV
ligado não ganha linha. `uq_orders_unit_id` é a âncora da FK composta; `orders.id` já é único, então
nenhuma linha gravada a viola.

Revision ID: 0033
Revises: 0030
Create Date: 2026-12-29
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0033"
down_revision: str | None = "0030"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_unique_constraint("uq_orders_unit_id", "orders", ["tenant_id", "unit_id", "id"])
    op.create_table(
        "till_submissions",
        sa.Column("order_id", sa.Text(), nullable=False),
        sa.Column("tenant_id", sa.Text(), nullable=False),
        sa.Column("unit_id", sa.Text(), nullable=False),
        sa.Column("state", sa.Text(), nullable=False),
        sa.Column("due_at", sa.TIMESTAMP(timezone=True), nullable=True),
        sa.Column("expires_at", sa.TIMESTAMP(timezone=True), nullable=False),
        sa.Column("attempts", sa.Integer(), nullable=False),
        sa.Column("problem", sa.Text(), nullable=True),
        sa.Column("left_out", postgresql.ARRAY(sa.Integer()), nullable=False),
        sa.Column("till_order_id", sa.Text(), nullable=True),
        sa.Column("settled_task", sa.Text(), nullable=True),
        sa.Column("settled_by", sa.Text(), nullable=True),
        sa.Column("settled_at", sa.TIMESTAMP(timezone=True), nullable=True),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.PrimaryKeyConstraint("order_id", name="pk_till_submissions"),
        sa.ForeignKeyConstraint(
            ["tenant_id", "unit_id", "order_id"],
            ["orders.tenant_id", "orders.unit_id", "orders.id"],
            name="fk_till_submissions_order",
            ondelete="RESTRICT",
        ),
        sa.CheckConstraint(
            "state IN ('pending', 'sending', 'sent', 'uncertain', 'failed', 'by_hand', "
            "'withdrawn')",
            name="ck_till_submissions_state_known",
        ),
        sa.CheckConstraint(
            "problem IN ('unavailable', 'busy', 'keys_refused', 'not_connected', 'no_open_event', "
            "'refused', 'answer_lost', 'no_pos_code', 'late', 'held')",
            name="ck_till_submissions_problem_known",
        ),
        sa.CheckConstraint(
            "settled_task IN ('type_order', 'type_items', 'check_order', 'remove_order')",
            name="ck_till_submissions_task_known",
        ),
        sa.CheckConstraint(
            "(state IN ('pending', 'sending')) = (due_at IS NOT NULL)",
            name="ck_till_submissions_due",
        ),
        sa.CheckConstraint(
            "state NOT IN ('uncertain', 'failed') OR problem IS NOT NULL",
            name="ck_till_submissions_problem",
        ),
        sa.CheckConstraint(
            "(settled_task IS NULL) = (settled_by IS NULL) "
            "AND (settled_by IS NULL) = (settled_at IS NULL)",
            name="ck_till_submissions_settled_together",
        ),
        sa.CheckConstraint("attempts >= 0 AND version >= 1", name="ck_till_submissions_counts"),
    )
    op.create_index(
        "ix_till_submissions_due",
        "till_submissions",
        ["due_at"],
        postgresql_where=sa.text("due_at IS NOT NULL"),
    )
    op.create_index("ix_till_submissions_unit", "till_submissions", ["tenant_id", "unit_id"])


def downgrade() -> None:
    op.drop_table("till_submissions")
    op.drop_constraint("uq_orders_unit_id", "orders", type_="unique")
