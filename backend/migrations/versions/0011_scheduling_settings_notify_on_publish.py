"""scheduling — o aviso por e-mail ao publicar a escala (Stage 4.6, ADR 4.6.0001).

Acrescenta `scheduling_settings.notify_on_publish BOOLEAN NOT NULL`: a opção do restaurante
"sempre notificar alterações na escala". Ligada, publicar envia e-mail aos funcionários
afetados.

**Dados existentes.** A linha gravada antes desta Stage não tinha a opção, e o PUT da Stage
4.8 a ignorava: ela nasce desligada, o mesmo default do tenant que nunca gravou. A coluna
entra com default de servidor `false` só para preencher essas linhas, e o default sai na
mesma migration: a tabela continua sem default de servidor (o port não inventa valor,
`tables.py` regra 8).

Escrita à mão, como as anteriores.

**Numeração:** `0011`, sobre a `0010_sessions_acting_tenant` (issue #282), que
nasceu em paralelo sobre a `0009` e mergeou antes; esta foi reencadeada para o
Alembic ter um head só.

Revision ID: 0011
Revises: 0010
Create Date: 2026-12-14
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0011"
down_revision: str | None = "0010"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "scheduling_settings",
        sa.Column(
            "notify_on_publish", sa.Boolean(), nullable=False, server_default=sa.text("false")
        ),
    )
    op.alter_column("scheduling_settings", "notify_on_publish", server_default=None)


def downgrade() -> None:
    op.drop_column("scheduling_settings", "notify_on_publish")
