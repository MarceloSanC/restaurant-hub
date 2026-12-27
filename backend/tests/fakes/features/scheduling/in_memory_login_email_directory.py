"""Fake do port `LoginEmailDirectory` (Stage 4.6) — as contas por `user_id`, em memória.

Cumpre L-LE1 e L-LE2 pela suíte de contrato. `fail_with` existe porque a regra que o use
case segue quando a leitura falha (a publicação fica, o e-mail não sai) só se testa com um
diretório que falha sob demanda.
"""

from collections.abc import Mapping

from restaurant_hub.features.scheduling.application.ports.out.login_email_directory import (
    LoginEmailDirectory,
)
from restaurant_hub.features.scheduling.domain.value_objects.identifiers import TenantId


class InMemoryLoginEmailDirectory:
    """Contas `user_id → (tenant, e-mail)`; registra as consultas."""

    def __init__(self) -> None:
        self._accounts: dict[str, tuple[str | None, str]] = {}
        self.calls: list[tuple[str, frozenset[str]]] = []
        self.fail_with: Exception | None = None

    def add_account(self, user_id: str, email: str, *, tenant_id: str | None) -> None:
        """Grava (ou substitui) a conta."""
        self._accounts[user_id] = (tenant_id, email)

    def login_emails(self, tenant_id: TenantId, user_ids: frozenset[str]) -> Mapping[str, str]:
        self.calls.append((tenant_id, user_ids))
        if self.fail_with is not None:
            raise self.fail_with
        return {
            user_id: email
            for user_id in user_ids
            if (conta := self._accounts.get(user_id)) is not None
            for tenant, email in (conta,)
            if tenant == tenant_id
        }


_conforms: LoginEmailDirectory = InMemoryLoginEmailDirectory()
