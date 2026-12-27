"""Adapter de saída: o `LoginEmailDirectory` de scheduling sobre a leitura de conta de identity.

**Não importa identity.** Recebe por construtor o chamável `user_id → conta | None`, ligado
pelo `composition_root` sobre `UserRepository.find_by_id` — a mesma forma do
`LocalAccessGuard`, que recebe `authenticate_request` pronto. A conta é lida pela **forma**
(`LoginAccount`: `email.value` e `tenant_id`), que a entidade de identity já tem; nenhum tipo
de identity é nomeado aqui. A fachada de identity não tem hoje leitura do e-mail de uma
conta, e a Stage 4.6 não a cria (ADR 4.6.0001 §4): o chamável é a costura, e trocá-lo por um
método da fachada muda só o `composition_root` e este construtor.

O que este módulo decide são as leis do port:

- **L-LE1 — tenant.** Conta de outro restaurante, ou sem restaurante (`platform_admin`), é
  omitida — o vínculo de staff já é do tenant, e esta é a segunda barreira.
- **L-LE2 — lote.** Uma consulta por `user_id` pedido; conta desconhecida é omitida.

Sem `try/except`: a falha da leitura sobe crua, e o use case decide (ADR 4.6.0001 §3).
"""

from collections.abc import Callable, Mapping
from typing import Protocol

from restaurant_hub.features.scheduling.domain.value_objects.identifiers import TenantId


class _EmailAddress(Protocol):
    @property
    def value(self) -> str: ...


class LoginAccount(Protocol):
    """A forma da conta que este adapter lê: o e-mail normalizado e o restaurante dela."""

    @property
    def email(self) -> _EmailAddress: ...

    @property
    def tenant_id(self) -> str | None: ...


class LocalLoginEmailDirectory:
    """Implementação in-process do `LoginEmailDirectory`, sobre a leitura de conta."""

    def __init__(self, find_account: Callable[[str], LoginAccount | None]) -> None:
        self._find_account = find_account

    def login_emails(self, tenant_id: TenantId, user_ids: frozenset[str]) -> Mapping[str, str]:
        emails: dict[str, str] = {}
        for user_id in sorted(user_ids):
            account = self._find_account(user_id)
            if account is not None and account.tenant_id == tenant_id:
                emails[user_id] = account.email.value
        return emails
