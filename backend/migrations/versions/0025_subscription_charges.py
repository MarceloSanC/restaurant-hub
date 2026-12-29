"""billing — as cobranças pedidas ao provedor de pagamento (Stage 13.3, ADR 13.3.0001).

Cria `subscription_charges`, o schema de `features/billing/adapters/out/postgres/tables.py`.
Escrita à mão. Não muda as tabelas que já existem e não preenche nada: sem provedor configurado, a
tabela fica vazia.

Revision ID: 0025
Revises: 0024
Create Date: 2026-12-28
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0025"
down_revision: str | None = "0024"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "subscription_charges",
        sa.Column("reference", sa.Text(), nullable=False),
        sa.Column("tenant_id", sa.Text(), nullable=False),
        sa.Column("requested_by", sa.Text(), nullable=False),
        sa.Column("payer_reference", sa.Text(), nullable=False),
        sa.Column("method", sa.Text(), nullable=False),
        sa.Column("amount", sa.Numeric(9, 2), nullable=False),
        sa.Column("due_on", sa.Date(), nullable=False),
        sa.Column("created_at", sa.TIMESTAMP(timezone=True), nullable=False),
        sa.Column("provider_reference", sa.Text(), nullable=True),
        sa.Column("paid_period_starts_on", sa.Date(), nullable=True),
        sa.Column("closed_at", sa.TIMESTAMP(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("reference", name="pk_subscription_charges"),
        sa.UniqueConstraint(
            "provider_reference", name="uq_subscription_charges_provider_reference"
        ),
        sa.UniqueConstraint(
            "tenant_id", "paid_period_starts_on", name="uq_subscription_charges_paid_period"
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "paid_period_starts_on"],
            ["subscription_payments.tenant_id", "subscription_payments.period_starts_on"],
            name="fk_subscription_charges_payment",
            ondelete="RESTRICT",
        ),
        sa.CheckConstraint("amount > 0", name="ck_subscription_charges_amount_positive"),
        sa.CheckConstraint(
            "method IN ('credit_card', 'pix', 'boleto')", name="ck_subscription_charges_method"
        ),
    )
    op.create_index(
        "uq_subscription_charges_one_pending",
        "subscription_charges",
        ["tenant_id"],
        unique=True,
        postgresql_where=sa.text("paid_period_starts_on IS NULL AND closed_at IS NULL"),
    )


def downgrade() -> None:
    op.drop_table("subscription_charges")
