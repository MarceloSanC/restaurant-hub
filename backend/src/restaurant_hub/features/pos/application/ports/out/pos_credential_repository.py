"""Port de saída: as chaves do PDV de cada restaurante (Stage 10.3, ADR 10.3.0001).

**As leis** (suíte de contrato, contra o fake e o Postgres):

- **L-CR1 — cifrada ou nada**: sem chave de cifragem no servidor, gravar, ou abrir a que já está
  gravada, é `CredentialEncryptionNotConfiguredError`, e nada muda.
- **L-CR2 — uma por restaurante**: gravar de novo substitui o par inteiro e o instante.
- **L-CR3 — `find_saved_at` não abre a chave**: responde mesmo sem chave de cifragem.
- **L-CR4 — só o próprio restaurante** a lê, a troca e a apaga.
- **L-CR5 — a que não abre mais** é `CredentialUnreadableError`, e nunca um valor errado.
"""

from datetime import datetime
from typing import Protocol

from restaurant_hub.features.pos.domain.value_objects.identifiers import TenantId
from restaurant_hub.features.pos.domain.value_objects.pos_credentials import PosCredentials


class PosCredentialRepository(Protocol):
    """Guarda e devolve o par de chaves do restaurante."""

    def save(
        self,
        tenant_id: TenantId,
        credentials: PosCredentials,
        *,
        saved_by: str,
        saved_at: datetime,
    ) -> None:
        """Cifra e grava, no lugar da anterior (L-CR1, L-CR2)."""
        ...

    def find_credentials(self, tenant_id: TenantId) -> PosCredentials | None:
        """As chaves, abertas; `None` se o restaurante não as gravou (L-CR1, L-CR5)."""
        ...

    def find_saved_at(self, tenant_id: TenantId) -> datetime | None:
        """Quando foram gravadas, em UTC, ou `None` (L-CR3)."""
        ...

    def delete(self, tenant_id: TenantId) -> None:
        """Apaga as chaves, se houver."""
        ...
