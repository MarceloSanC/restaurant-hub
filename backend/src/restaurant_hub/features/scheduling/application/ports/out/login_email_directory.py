"""Port de saída: o e-mail de login de um registro de funcionário (Stage 4.6, ADR 4.6.0001).

O e-mail da publicação da escala vai ao **e-mail de login** ("schedule-publication e-mails
(Step 4) go to the login e-mail", ADR 3.1.0002): staff não guarda contato, e o vínculo do
registro com o login (`StaffMember.user_id`) é o que scheduling já lê. Este port traduz o
login em endereço; quem o serve é identity, dono da conta.

**Leis** (suíte `tests/contract/features/scheduling/test_login_email_directory_laws.py`):

- **L-LE1 — tenant.** Só conta do tenant pedido entra na resposta: um `user_id` de outro
  restaurante (ou sem restaurante) é omitido, como o desconhecido.
- **L-LE2 — lote.** Uma entrada por `user_id` pedido que é conta do tenant, com o e-mail
  dela; nada além dos pedidos.

Só lê. A falha da leitura sobe como é: quem decide o que fazer com ela é o use case.
"""

from collections.abc import Mapping
from typing import Protocol

from restaurant_hub.features.scheduling.domain.value_objects.identifiers import TenantId


class LoginEmailDirectory(Protocol):
    """O e-mail de login das contas pedidas."""

    def login_emails(self, tenant_id: TenantId, user_ids: frozenset[str]) -> Mapping[str, str]:
        """`user_id` → e-mail, das contas do tenant entre as pedidas (L-LE1, L-LE2)."""
        ...
