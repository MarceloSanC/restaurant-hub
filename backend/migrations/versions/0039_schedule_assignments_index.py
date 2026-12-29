"""scheduling — índice das alocações pela escala e pela demanda (issue #453, ADR 4.4.0001).

Só cria o índice. As colunas são as da chave estrangeira para `schedule_demands`: servem a leitura
das alocações de uma escala e o `CASCADE` da reescrita dela, que sem ele percorriam as alocações da
unidade inteira.

Revision ID: 0039
Revises: 0038
Create Date: 2026-12-29
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0039"
down_revision: str | None = "0038"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_INDEX = "ix_schedule_assignments_schedule_demand"


def upgrade() -> None:
    op.create_index(
        _INDEX, "schedule_assignments", ["tenant_id", "unit_id", "schedule_id", "demand_id"]
    )


def downgrade() -> None:
    op.drop_index(_INDEX, table_name="schedule_assignments")
