"""Port de saída: a conta do dono e o restaurante, que são de identity (ADR 13.5.0001).

**As leis:**

- **L-OA1 — a consulta custa o mesmo com conta e sem conta**, e não traz dado da conta. Pendente
  e desativada contam como conta.
- **L-OA2 — restaurante e dono nascem juntos**, ou nenhum dos dois.
- **L-OA3 — o id e o e-mail só servem uma vez.** Repetir levanta `InvalidSignupLinkError`, a
  mesma recusa do link vencido.
"""

from dataclasses import dataclass
from typing import Protocol

from restaurant_hub.features.billing.domain.value_objects.identifiers import TenantId


@dataclass(frozen=True)
class OwnerEmail:
    """O e-mail normalizado, e se ele já tem conta em algum restaurante."""

    address: str
    has_account: bool


class OwnerAccounts(Protocol):
    """O que o cadastro pede a identity."""

    def check_email(self, raw: str) -> OwnerEmail:
        """Normaliza e consulta (L-OA1).

        Raises:
            InvalidSignupError: e-mail malformado.
        """
        ...

    def open_restaurant(
        self, tenant_id: TenantId, *, name: str, owner_email: str, owner_name: str
    ) -> str:
        """Cria o restaurante e o dono, e devolve o link em que ele define a senha (L-OA2).

        Raises:
            InvalidSignupLinkError: o restaurante ou a conta já existe (L-OA3).
        """
        ...
