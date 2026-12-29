"""billing — o cadastro público e a contagem de tentativas (Stage 13.5, ADRs 13.5.0001 e 13.5.0002).

Cria `signups` e `signup_attempts`, o schema de
`features/billing/adapters/out/postgres/tables.py`. Escrita à mão. Nenhuma linha é criada.

O `downgrade` apaga o registro de quem aceitou os termos.

Revision ID: 0024
Revises: 0019
Create Date: 2026-12-28
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0024"
down_revision: str | None = "0019"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "signups",
        sa.Column("tenant_id", sa.Text(), nullable=False),
        sa.Column("restaurant_name", sa.Text(), nullable=False),
        sa.Column("owner_name", sa.Text(), nullable=False),
        sa.Column("owner_email", sa.Text(), nullable=False),
        sa.Column("terms_version", sa.Text(), nullable=False),
        sa.Column("accepted_at", sa.TIMESTAMP(timezone=True), nullable=False),
        sa.Column("link_fingerprint", sa.Text(), nullable=False),
        sa.Column("expires_at", sa.TIMESTAMP(timezone=True), nullable=False),
        sa.Column("confirmed_at", sa.TIMESTAMP(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("tenant_id", name="pk_signups"),
        sa.UniqueConstraint("link_fingerprint", name="uq_signups_link_fingerprint"),
    )
    op.create_table(
        "signup_attempts",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=True), nullable=False),
        sa.Column("kind", sa.Text(), nullable=False),
        sa.Column("subject", sa.Text(), nullable=False),
        sa.Column("attempted_at", sa.TIMESTAMP(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_signup_attempts"),
        sa.CheckConstraint("kind IN ('origin', 'email')", name="ck_signup_attempts_kind_known"),
    )
    op.create_index("ix_signup_attempts_subject", "signup_attempts", ["kind", "subject"])


def downgrade() -> None:
    op.drop_table("signup_attempts")
    op.drop_table("signups")
