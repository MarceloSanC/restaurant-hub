"""Port de saída: autenticação e autorização de acesso, no vocabulário de billing.

O padrão dos outros BCs (ADRs 3.7.0001, 4.3.0002 e 9.1.0002): todo use case o recebe por
construtor e autoriza **antes de qualquer outra instrução** (ADR 0.0.0020). Quem o traduz para
identity é `adapters/out/identity/local_access_guard.py`.

São dois alvos. O dono lê a assinatura **do restaurante dele**; o admin da plataforma age
**sobre a plataforma**, e o restaurante é o recurso, nomeado no endereço (ADR 0.0.0005).

**As leis** (provadas contra o fake e contra o adapter):

- **L-BG1 — a recusa sai crua.** O implementador não traduz a exceção de identity.
- **L-BG2 — alvo pedido confirmado.** Ator de outro restaurante é negado.
- **L-BG3 — o sujeito vem do token**, nunca do pedido.
- **L-BG4 — tenant omitido é o do ator.** Ator sem tenant é negado, nunca coagido para `""`.
- **L-BG5 — só `manage_tenant` autoriza o restaurante**; outra permissão é `ValueError`,
  defeito de quem chama.
- **L-BG6 — a plataforma é só do admin em sessão própria.** O admin que entrou como dono de um
  restaurante (ADR 0.0.0029) age como dono: vê a assinatura dele e é negado aqui.
"""

from dataclasses import dataclass
from typing import Final, Protocol

from restaurant_hub.features.billing.domain.value_objects.identifiers import TenantId

# Credencial **já verificada**, opaca para billing (ADR 3.4.0001).
Actor = object

# As permissões como **valor**; o enum e o mapa de papéis são de identity. `manage_tenant` só o
# dono detém, e a cobrança do restaurante é assunto dele (ADR 13.2.0001).
PERMISSION_MANAGE_TENANT: Final = "manage_tenant"
PERMISSION_MANAGE_PLATFORM: Final = "manage_platform"


@dataclass(frozen=True)
class AuthorizedTenantScope:
    """O restaurante autorizado (o pedido, confirmado, ou o do ator) e o sujeito do token."""

    tenant_id: TenantId
    user_id: str


@dataclass(frozen=True)
class AuthorizedPlatformActor:
    """O admin da plataforma autenticado."""

    user_id: str


class AccessGuard(Protocol):
    """Autentica a credencial e autoriza o ator, ou levanta."""

    def authenticate(self, request: object) -> Actor:
        """Verifica a credencial da requisição e devolve o ator (L-BG1)."""
        ...

    def authorize_tenant(
        self,
        actor: Actor,
        permission: str,
        *,
        tenant_id: str | None = None,
    ) -> AuthorizedTenantScope:
        """Autoriza `actor` sobre o restaurante inteiro.

        Raises:
            ValueError: permissão diferente de `manage_tenant` (L-BG5).
            Exception: a exceção do implementador, sem tradução (L-BG1).
        """
        ...

    def authorize_platform(self, actor: Actor) -> AuthorizedPlatformActor:
        """Autoriza `actor` a agir sobre a plataforma (`manage_platform`, L-BG6).

        Raises:
            Exception: a exceção do implementador, sem tradução (L-BG1).
        """
        ...
