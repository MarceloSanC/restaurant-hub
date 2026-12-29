"""Adapter Postgres de `PosCredentialRepository` — L-CR1 a L-CR5 (ADR 10.3.0001).

A cifra acontece aqui, antes do banco: o valor em claro não vira parâmetro de consulta, e o Postgres
não o vê nem no log de comandos.
"""

from datetime import UTC, datetime

from sqlalchemy import Engine, select
from sqlalchemy.dialects.postgresql import insert

from restaurant_hub.features.pos.adapters.out.fernet.credential_cipher import (
    CredentialCipher,
    SealedCredentials,
)
from restaurant_hub.features.pos.adapters.out.postgres.tables import pos_credentials
from restaurant_hub.features.pos.domain.value_objects.identifiers import TenantId
from restaurant_hub.features.pos.domain.value_objects.pos_credentials import PosCredentials


class PostgresPosCredentialRepository:
    """Implementação PostgreSQL do port `PosCredentialRepository`."""

    def __init__(self, engine: Engine, cipher: CredentialCipher) -> None:
        self._engine = engine
        self._cipher = cipher

    def save(
        self,
        tenant_id: TenantId,
        credentials: PosCredentials,
        *,
        saved_by: str,
        saved_at: datetime,
    ) -> None:
        """L-CR1 e L-CR2 — cifra e só então abre a transação."""
        sealed = self._cipher.seal(tenant_id, credentials)
        row = {
            "key_id": sealed.key_id,
            "sealed": sealed.token,
            "saved_by": saved_by,
            "saved_at": saved_at,
        }
        with self._engine.begin() as connection:
            connection.execute(
                insert(pos_credentials)
                .values(tenant_id=tenant_id, **row)
                .on_conflict_do_update(index_elements=["tenant_id"], set_=row)
            )

    def find_credentials(self, tenant_id: TenantId) -> PosCredentials | None:
        """L-CR1, L-CR4 e L-CR5."""
        with self._engine.connect() as connection:
            row = connection.execute(
                select(pos_credentials.c.key_id, pos_credentials.c.sealed).where(
                    pos_credentials.c.tenant_id == tenant_id
                )
            ).one_or_none()
        if row is None:
            return None
        return self._cipher.open(tenant_id, SealedCredentials(row.key_id, row.sealed))

    def find_saved_at(self, tenant_id: TenantId) -> datetime | None:
        """L-CR3."""
        with self._engine.connect() as connection:
            saved_at = connection.scalar(
                select(pos_credentials.c.saved_at).where(pos_credentials.c.tenant_id == tenant_id)
            )
        return None if saved_at is None else saved_at.astimezone(UTC)

    def delete(self, tenant_id: TenantId) -> None:
        """Apaga a linha, se houver."""
        with self._engine.begin() as connection:
            connection.execute(
                pos_credentials.delete().where(pos_credentials.c.tenant_id == tenant_id)
            )
