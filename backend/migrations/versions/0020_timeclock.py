"""timeclock — fontes, marcações, vínculos e tolerâncias (Stage 7.4, ADR 7.4.0001).

Cria o schema de `features/timeclock/adapters/out/postgres/tables.py`. Escrita à mão e
congelada aqui: a migration descreve o schema do dia em que foi aplicada.

Revision ID: 0020
Revises: 0019
Create Date: 2026-12-28
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0020"
down_revision: str | None = "0019"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_NOT_A_CPF = "person_ref !~ '^[0-9]{11}$'"


def upgrade() -> None:
    op.create_table(
        "clock_sources",
        sa.Column("tenant_id", sa.Text(), nullable=False),
        sa.Column("id", sa.Text(), nullable=False),
        sa.Column("unit_id", sa.Text(), nullable=False),
        sa.Column("last_sequence", sa.Integer(), nullable=True),
        sa.Column("covered_until", sa.TIMESTAMP(timezone=True), nullable=True),
        sa.Column("last_synced_at", sa.TIMESTAMP(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("tenant_id", "id", name="pk_clock_sources"),
    )
    op.create_table(
        "time_records",
        sa.Column("tenant_id", sa.Text(), nullable=False),
        sa.Column("source_id", sa.Text(), nullable=False),
        sa.Column("sequence", sa.Integer(), nullable=False),
        sa.Column("punched_at", sa.TIMESTAMP(timezone=True), nullable=False),
        sa.Column("person_ref", sa.Text(), nullable=False),
        sa.PrimaryKeyConstraint("tenant_id", "source_id", "sequence", name="pk_time_records"),
        sa.ForeignKeyConstraint(
            ["tenant_id", "source_id"],
            ["clock_sources.tenant_id", "clock_sources.id"],
            name="fk_time_records_source",
            ondelete="RESTRICT",
        ),
        sa.CheckConstraint("sequence > 0", name="ck_time_records_sequence_positive"),
        sa.CheckConstraint(_NOT_A_CPF, name="ck_time_records_person_ref_not_cpf"),
    )
    op.create_index(
        "ix_time_records_punched_at", "time_records", ["tenant_id", "source_id", "punched_at"]
    )
    op.create_table(
        "clock_person_links",
        sa.Column("tenant_id", sa.Text(), nullable=False),
        sa.Column("unit_id", sa.Text(), nullable=False),
        sa.Column("person_ref", sa.Text(), nullable=False),
        sa.Column("employee_id", sa.Text(), nullable=False),
        sa.PrimaryKeyConstraint("tenant_id", "unit_id", "person_ref", name="pk_clock_person_links"),
        sa.UniqueConstraint(
            "tenant_id", "unit_id", "employee_id", name="uq_clock_person_links_employee"
        ),
        sa.CheckConstraint(_NOT_A_CPF, name="ck_clock_person_links_person_ref_not_cpf"),
    )
    op.create_table(
        "timeclock_settings",
        sa.Column("tenant_id", sa.Text(), nullable=False),
        sa.Column("late_minutes", sa.Integer(), nullable=False),
        sa.Column("early_leave_minutes", sa.Integer(), nullable=False),
        sa.PrimaryKeyConstraint("tenant_id", name="pk_timeclock_settings"),
        sa.CheckConstraint(
            "late_minutes BETWEEN 0 AND 120", name="ck_timeclock_settings_late_range"
        ),
        sa.CheckConstraint(
            "early_leave_minutes BETWEEN 0 AND 120", name="ck_timeclock_settings_early_leave_range"
        ),
    )


def downgrade() -> None:
    op.drop_table("timeclock_settings")
    op.drop_table("clock_person_links")
    op.drop_table("time_records")
    op.drop_table("clock_sources")
