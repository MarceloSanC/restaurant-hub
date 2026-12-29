"""Port de saída: autenticação e autorização, ditas no vocabulário de pos.

O padrão dos ADRs 3.7.0001 e 4.3.0002 com port próprio: todo use case autoriza o alvo do seu
command **antes de qualquer outra instrução**, e nenhum módulo daqui importa identity — quem
traduz é `adapters/out/identity/local_access_guard.py`.

**Uma permissão**, `manage_sales`, por unidade: ver o faturamento e importar a venda
(ADR 10.1.0003).

**As leis** (contra o fake e contra o adapter):

- **L-PG1 — a recusa sai crua**, sem tradução: as faixas 401 e 403 são as de identity.
- **L-PG2 — o escopo devolvido é o alvo pedido**, nunca vazio; ator de outro restaurante é
  negado.
- **L-PG3 — uma autorização por alvo**: unidade ou permissão autorizada não autoriza outra.
- **L-PG4 — o sujeito vem do token**: `user_id` é o do ator autenticado.
- **L-PG5 — tenant omitido é o do ator**; ator sem tenant é negado.
"""

from dataclasses import dataclass
from typing import Final, Protocol

from restaurant_hub.features.pos.domain.value_objects.identifiers import TenantId, UnitId

# Credencial já verificada, opaca aqui: pos não lê papel nem vínculo.
Actor = object

# A permissão, como **valor**: o enum é de identity.
PERMISSION_MANAGE_SALES: Final = "manage_sales"


@dataclass(frozen=True)
class AuthorizedScope:
    """O que a autorização sobre uma unidade concedeu."""

    tenant_id: TenantId
    unit_id: UnitId
    user_id: str


class AccessGuard(Protocol):
    """Autentica a credencial e autoriza o ator sobre a unidade, ou levanta."""

    def authenticate(self, request: object) -> Actor:
        """Verifica a credencial da requisição e devolve o ator (L-PG1)."""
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
            Exception: a recusa do implementador, sem tradução (L-PG1).
        """
        ...
