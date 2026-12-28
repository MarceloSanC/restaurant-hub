"""Port de saída: autenticação e autorização de acesso, no **vocabulário de catalog**.

O padrão dos ADRs 3.7.0001 (staff) e 4.3.0002 (scheduling) com port próprio: todo use case o
recebe por construtor e autoriza o alvo do command **antes de qualquer outra instrução** (ADR
0.0.0020). Quem o traduz para identity é `adapters/out/identity/local_access_guard.py`.

**O alvo é sempre o restaurante**, sem unidade: o produto é do restaurante, e a permissão é
tenant-wide (ADR 3.4.0008). Por isso só existe `authorize_tenant`; a operação por unidade
entra com a Stage que tiver dado por unidade (o cardápio, 11.3).

**As leis** (provadas contra o fake e contra o adapter):

- **L-CG1 — a recusa sai crua.** O implementador não traduz a exceção de identity.
- **L-CG2 — alvo pedido confirmado.** Com o tenant pedido, o escopo traz exatamente ele;
  ator de outro tenant é negado.
- **L-CG3 — o sujeito vem do token**, nunca do pedido.
- **L-CG4 — tenant omitido é o do ator.** Ator sem tenant (`platform_admin`) é negado, nunca
  coagido para `""`.
- **L-CG5 — só permissão tenant-wide.** Outra é `ValueError`, defeito de quem chama: sem
  unidade no pedido, uma permissão por unidade passaria para quem não a tem ali.
"""

from dataclasses import dataclass
from typing import Final, Protocol

from restaurant_hub.features.catalog.domain.value_objects.identifiers import TenantId

# Credencial **já verificada**, opaca para catalog (ADR 3.4.0001).
Actor = object

# A permissão de catalog, como **valor**. O membro do enum e o mapa de papéis são de identity.
# Uma só, para ler e editar: RH e funcionário não têm acesso ao cadastro (ADR 9.1.0002).
PERMISSION_MANAGE_PRODUCTS: Final = "manage_products"

TENANT_WIDE_PERMISSIONS: Final = frozenset({PERMISSION_MANAGE_PRODUCTS})


@dataclass(frozen=True)
class AuthorizedTenantScope:
    """O escopo que a autorização concedeu sobre o restaurante inteiro.

    Attributes:
        tenant_id: o restaurante autorizado — o pedido, confirmado, ou o do ator.
        user_id: o sujeito autenticado (L-CG3).
    """

    tenant_id: TenantId
    user_id: str


class AccessGuard(Protocol):
    """Autentica a credencial e autoriza o ator sobre o restaurante, ou levanta."""

    def authenticate(self, request: object) -> Actor:
        """Verifica a credencial da requisição e devolve o ator (L-CG1)."""
        ...

    def authorize_tenant(
        self,
        actor: Actor,
        permission: str,
        *,
        tenant_id: str | None = None,
    ) -> AuthorizedTenantScope:
        """Autoriza `actor` a exercer `permission` sobre o restaurante.

        Args:
            actor: a credencial verificada, opaca.
            permission: uma de `TENANT_WIDE_PERMISSIONS`, como valor.
            tenant_id: o restaurante alvo, confirmado contra o token. Ausente, é o do ator.

        Raises:
            ValueError: permissão fora de `TENANT_WIDE_PERMISSIONS` (L-CG5).
            Exception: a exceção do implementador, sem tradução (L-CG1).
        """
        ...
