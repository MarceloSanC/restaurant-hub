"""Port de saída: autenticação e autorização, no vocabulário de delivery.

O padrão dos ADRs 3.7.0001 e 4.3.0002 com port próprio: o use case autoriza o alvo do seu command
**antes de qualquer outra instrução** (ADR 0.0.0020), e quem traduz para identity é
`adapters/out/identity/local_access_guard.py`.

Uma permissão só, `manage_deliveries`, **por unidade** (ADR 12.2.0001). Nada aqui é do restaurante
inteiro, e por isso não existe `authorize_tenant`.

**As leis** (contra o fake e contra o adapter):

- **L-DG1 — a recusa sai crua**, sem tradução: as faixas 401 e 403 são as de identity.
- **L-DG2 — o escopo devolvido é o alvo pedido**, nunca vazio; ator de outro restaurante é negado.
- **L-DG3 — uma autorização por alvo**: unidade ou permissão autorizada não autoriza outra.
- **L-DG4 — o sujeito vem do token.**
- **L-DG5 — tenant omitido é o do ator**; ator sem tenant é negado.
"""

from dataclasses import dataclass
from typing import Final, Protocol

from restaurant_hub.features.delivery.domain.value_objects.identifiers import TenantId, UnitId

# Credencial já verificada, opaca aqui: delivery não lê papel nem vínculo.
Actor = object

# A permissão, como **valor**: o enum é de identity.
PERMISSION_MANAGE_DELIVERIES: Final = "manage_deliveries"


@dataclass(frozen=True)
class AuthorizedScope:
    """O que a autorização sobre uma unidade concedeu."""

    tenant_id: TenantId
    unit_id: UnitId
    user_id: str


class AccessGuard(Protocol):
    """Autentica a credencial e autoriza o ator sobre a unidade, ou levanta."""

    def authenticate(self, request: object) -> Actor:
        """Verifica a credencial da requisição e devolve o ator (L-DG1)."""
        ...

    def authorize(
        self,
        actor: Actor,
        permission: str,
        *,
        tenant_id: str | None = None,
        unit_id: str,
    ) -> AuthorizedScope:
        """Autoriza `actor` a exercer `permission` sobre a unidade.

        Raises:
            Exception: a recusa do implementador, sem tradução (L-DG1).
        """
        ...
