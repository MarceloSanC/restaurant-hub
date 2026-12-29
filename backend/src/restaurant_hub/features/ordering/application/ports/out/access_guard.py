"""Port de saída: autenticação e autorização, ditas no vocabulário de ordering.

O padrão dos ADRs 3.7.0001 e 4.3.0002 com port próprio: todo use case autoriza o alvo do seu
command **antes de qualquer outra instrução**, e nenhum módulo daqui importa identity — quem
traduz é `adapters/out/identity/local_access_guard.py`.

**Duas permissões, as duas por unidade** (ADR 11.1.0002):

- `operate_ordering`: ver as mesas, abrir e encerrar atendimento, lançar pedido e tocar a fila da
  cozinha — todo papel do restaurante, nas unidades de que é membro;
- `manage_tables`: cadastrar e editar mesa e trocar o código dela — dono e gerente.

**As leis** (contra o fake e contra o adapter):

- **L-OG1 — a recusa sai crua**, sem tradução: as faixas 401 e 403 são as de identity.
- **L-OG2 — o escopo devolvido é o alvo pedido**, nunca vazio; ator de outro restaurante é
  negado.
- **L-OG3 — uma autorização por alvo**: unidade ou permissão autorizada não autoriza outra.
- **L-OG4 — o sujeito vem do token**: `user_id` é o do ator autenticado.
- **L-OG5 — tenant omitido é o do ator**; ator sem tenant é negado.
"""

from dataclasses import dataclass
from typing import Final, Protocol

from restaurant_hub.features.ordering.domain.value_objects.identifiers import TenantId, UnitId

# Credencial já verificada, opaca aqui: ordering não lê papel nem vínculo.
Actor = object

# As permissões, como **valores**: o enum é de identity.
PERMISSION_OPERATE_ORDERING: Final = "operate_ordering"
PERMISSION_MANAGE_TABLES: Final = "manage_tables"


@dataclass(frozen=True)
class AuthorizedScope:
    """O que a autorização sobre uma unidade concedeu."""

    tenant_id: TenantId
    unit_id: UnitId
    user_id: str


class AccessGuard(Protocol):
    """Autentica a credencial e autoriza o ator sobre o alvo, ou levanta."""

    def authenticate(self, request: object) -> Actor:
        """Verifica a credencial da requisição e devolve o ator (L-OG1)."""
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
            Exception: a recusa do implementador, sem tradução (L-OG1).
        """
        ...
