"""Port de saída: autenticação e autorização, no vocabulário do hub.

O padrão dos outros BCs (ADR 3.7.0001). Uma permissão só, `view_hub`, **por unidade**
(ADR 8.2.0001): a Unidade Geral são várias autorizações, uma por unidade.

**As leis** (contra o fake e contra o adapter):

- **L-HG1 — a recusa sai crua**, sem tradução: as faixas 401 e 403 são as de identity.
- **L-HG2 — unidade que a pessoa não alcança é negada**, de outro restaurante ou inexistente
  inclusive.
- **L-HG3 — sem unidade, só passa quem alcança o restaurante inteiro** (o dono).
- **L-HG4 — o restaurante omitido é o do ator** (ADR 0.0.0005), e ator sem restaurante é negado.
"""

from dataclasses import dataclass
from typing import Final, Protocol

from restaurant_hub.features.hub.domain.value_objects.identifiers import TenantId

# Credencial já verificada, opaca aqui: o hub não lê papel nem vínculo.
Actor = object

# A permissão, como **valor**: o enum é de identity.
PERMISSION_VIEW_HUB: Final = "view_hub"


@dataclass(frozen=True)
class AuthorizedScope:
    """O restaurante em que a autorização foi concedida."""

    tenant_id: TenantId


class AccessGuard(Protocol):
    """Autentica a credencial e autoriza o ator sobre uma unidade, ou levanta."""

    def authenticate(self, request: object) -> Actor:
        """Verifica a credencial da requisição e devolve o ator (L-HG1)."""
        ...

    def authorize(
        self,
        actor: Actor,
        permission: str,
        *,
        tenant_id: str | None = None,
        unit_id: str | None,
    ) -> AuthorizedScope:
        """Autoriza `actor` na unidade ou, com `None`, no restaurante inteiro (L-HG2 a L-HG4).

        Raises:
            Exception: a recusa do implementador, sem tradução (L-HG1).
        """
        ...
