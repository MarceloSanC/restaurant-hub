"""scheduling — a versão da configuração de escala do restaurante (Stage 4.8, ADR 4.8.0001).

Acrescenta `scheduling_settings.version INTEGER NOT NULL` com a `CHECK`
`ck_scheduling_settings_version_positive` (`version >= 1`): a gravação da configuração passa a
ser otimista, como a da escala (ADR 4.1.0001), e a versão 0 é "nunca gravada" — sem linha.

**Dados existentes.** Até a Stage 4.8 nada escrevia nesta tabela pela aplicação; uma linha
semeada à mão nasce na versão 1. A coluna entra com default de servidor `1` só para preencher
essas linhas, e o default sai na mesma migration: a tabela continua sem default de servidor
(o port não inventa valor, `tables.py` regra 8).

Escrita à mão, como as anteriores.

Revision ID: 0009
Revises: 0008
Create Date: 2026-12-13
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0009"
down_revision: str | None = "0008"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "scheduling_settings",
        sa.Column("version", sa.Integer(), nullable=False, server_default=sa.text("1")),
    )
    op.alter_column("scheduling_settings", "version", server_default=None)
    op.create_check_constraint(
        "ck_scheduling_settings_version_positive", "scheduling_settings", "version >= 1"
    )


def downgrade() -> None:
    op.drop_constraint(
        "ck_scheduling_settings_version_positive", "scheduling_settings", type_="check"
    )
    op.drop_column("scheduling_settings", "version")
