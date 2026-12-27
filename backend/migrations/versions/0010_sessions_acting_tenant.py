"""identity — a coluna `acting_tenant_id` em `sessions` (issue #282, ADR 0.0.0029).

A sessão de acesso como dono: o `platform_admin` escolhe um restaurante e recebe um
par de tokens que age como dono nele. O refresh dessa sessão precisa reemitir o
**mesmo** acesso, e não um token de admin, então a sessão grava o restaurante.

- **Anulável, sem default**: toda sessão que já existe é normal, e nulo é
  exatamente "sessão normal". Nenhum backfill.
- **FK simples para `restaurants.id`**: o acesso é a um restaurante que existe. Não
  é composta com `users.tenant_id` porque o dono da sessão é um `platform_admin`,
  que não tem tenant (ADR 2.1.0002).
- **Sem índice**: nenhuma leitura varre por esta coluna; a sessão é achada pelo
  fingerprint.

Escrita à mão, como as anteriores.

**Numeração:** `0010`, sobre a `0009_scheduling_settings_version` (Stage 4.8), que
nasceu em paralelo sobre a `0008` e mergeou antes; esta foi reencadeada para o
Alembic ter um head só.

Revision ID: 0010
Revises: 0009
Create Date: 2026-12-12
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0010"
down_revision: str | None = "0009"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("sessions", sa.Column("acting_tenant_id", sa.Text(), nullable=True))
    op.create_foreign_key(
        "fk_sessions_acting_tenant",
        "sessions",
        "restaurants",
        ["acting_tenant_id"],
        ["id"],
    )


def downgrade() -> None:
    op.drop_constraint("fk_sessions_acting_tenant", "sessions", type_="foreignkey")
    op.drop_column("sessions", "acting_tenant_id")
