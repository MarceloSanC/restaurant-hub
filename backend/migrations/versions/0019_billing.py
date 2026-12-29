"""billing — a assinatura e os períodos pagos (Stage 13.2, ADRs 13.1.0001 e 13.1.0002).

Cria `subscriptions` e `subscription_payments`, o schema de
`features/billing/adapters/out/postgres/tables.py`. Escrita à mão.

**Nenhuma linha é criada para os restaurantes que já existem**, de propósito: restaurante sem
linha está em teste sem prazo.

Revision ID: 0019
Revises: 0017
Create Date: 2026-12-28
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0019"
down_revision: str | None = "0017"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "subscriptions",
        sa.Column("tenant_id", sa.Text(), nullable=False),
        sa.Column("trial_ends_on", sa.Date(), nullable=True),
        sa.Column("paid_through", sa.Date(), nullable=True),
        sa.Column("billing_day", sa.SmallInteger(), nullable=True),
        sa.Column("cancelled_on", sa.Date(), nullable=True),
        sa.PrimaryKeyConstraint("tenant_id", name="pk_subscriptions"),
        sa.CheckConstraint(
            "(paid_through IS NULL) = (billing_day IS NULL)",
            name="ck_subscriptions_billing_day_iff_paid",
        ),
        sa.CheckConstraint(
            "billing_day BETWEEN 1 AND 31", name="ck_subscriptions_billing_day_range"
        ),
    )
    op.create_table(
        "subscription_payments",
        sa.Column("tenant_id", sa.Text(), nullable=False),
        sa.Column("period_starts_on", sa.Date(), nullable=False),
        sa.Column("period_ends_on", sa.Date(), nullable=False),
        sa.Column("amount", sa.Numeric(9, 2), nullable=False),
        sa.Column("received_on", sa.Date(), nullable=False),
        sa.Column("recorded_by", sa.Text(), nullable=False),
        sa.Column("recorded_at", sa.TIMESTAMP(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("tenant_id", "period_starts_on", name="pk_subscription_payments"),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["subscriptions.tenant_id"],
            name="fk_subscription_payments_subscription",
            ondelete="RESTRICT",
        ),
        sa.CheckConstraint("amount > 0", name="ck_subscription_payments_amount_positive"),
        sa.CheckConstraint(
            "period_ends_on >= period_starts_on", name="ck_subscription_payments_period_order"
        ),
    )


def downgrade() -> None:
    op.drop_table("subscription_payments")
    op.drop_table("subscriptions")
