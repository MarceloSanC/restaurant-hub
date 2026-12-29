"""Fake in-memory de `PosCredentialRepository`; obedece L-CR1 a L-CR5 (suíte de contrato)."""

from dataclasses import dataclass, field
from datetime import datetime

from restaurant_hub.features.pos.application.errors import (
    CredentialEncryptionNotConfiguredError,
    CredentialUnreadableError,
)
from restaurant_hub.features.pos.application.ports.out.pos_credential_repository import (
    PosCredentialRepository,
)
from restaurant_hub.features.pos.domain.value_objects.identifiers import TenantId
from restaurant_hub.features.pos.domain.value_objects.pos_credentials import PosCredentials


@dataclass(frozen=True)
class StoredCredentials:
    """A linha: com que chave do servidor foi gravada, por quem e quando."""

    key_id: str
    credentials: PosCredentials
    saved_by: str
    saved_at: datetime


@dataclass
class InMemoryPosCredentialRepository:
    """As chaves em memória.

    Attributes:
        server_keys: os ids das chaves do servidor; a primeira cifra, e vazio é não configurado.
    """

    server_keys: tuple[str, ...] = ("k1",)
    stored: dict[TenantId, StoredCredentials] = field(default_factory=dict)

    def save(
        self,
        tenant_id: TenantId,
        credentials: PosCredentials,
        *,
        saved_by: str,
        saved_at: datetime,
    ) -> None:
        self._require_keys()
        self.stored[tenant_id] = StoredCredentials(
            self.server_keys[0], credentials, saved_by, saved_at
        )

    def find_credentials(self, tenant_id: TenantId) -> PosCredentials | None:
        row = self.stored.get(tenant_id)
        if row is None:
            return None
        self._require_keys()
        if row.key_id not in self.server_keys:
            raise CredentialUnreadableError
        return row.credentials

    def find_saved_at(self, tenant_id: TenantId) -> datetime | None:
        row = self.stored.get(tenant_id)
        return None if row is None else row.saved_at

    def delete(self, tenant_id: TenantId) -> None:
        self.stored.pop(tenant_id, None)

    def _require_keys(self) -> None:
        if not self.server_keys:
            raise CredentialEncryptionNotConfiguredError


_conforms: PosCredentialRepository = InMemoryPosCredentialRepository()
