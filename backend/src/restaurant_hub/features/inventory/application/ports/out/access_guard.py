"""Port de saída: autenticação e autorização, ditas no vocabulário de inventory.

O padrão dos ADRs 3.7.0001 e 4.3.0002 com port próprio: todo use case autoriza o alvo do seu
command **antes de qualquer outra instrução**, e nenhum módulo daqui importa identity — quem
traduz é `adapters/out/identity/local_access_guard.py`.

**Três permissões** (ADR 9.2.0002; ADR 9.5.0001 para a última):

- `manage_stock`, **por unidade**: ver saldo e histórico, lançar, contar, cadastrar insumo e
  apagar o que não tem lançamento; dar entrada em nota, estorná-la e ligar item de fornecedor;
  baixar, refazer e consultar a venda do dia;
- `manage_tenant`, do **restaurante inteiro**: renomear insumo, porque o nome aparece no
  estoque de todas as unidades;
- `manage_products`, do **restaurante inteiro**: ler e gravar a ficha técnica do produto.

**As leis** (contra o fake e contra o adapter):

- **L-IG1 — a recusa sai crua**, sem tradução: as faixas 401 e 403 são as de identity.
- **L-IG2 — o escopo devolvido é o alvo pedido**, nunca vazio; ator de outro restaurante é
  negado.
- **L-IG3 — uma autorização por alvo**: unidade ou permissão autorizada não autoriza outra.
- **L-IG4 — o sujeito vem do token**: `user_id` é o do ator autenticado.
- **L-IG5 — tenant omitido é o do ator**; ator sem tenant é negado.
- **L-IG6 — `authorize_tenant` só aceita permissão de `TENANT_WIDE_PERMISSIONS`**
  (`ValueError`, defeito de quem chama): sem unidade, uma permissão por unidade passaria
  para o dono sem conferir a unidade.
"""

from dataclasses import dataclass
from typing import Final, Protocol

from restaurant_hub.features.inventory.domain.value_objects.identifiers import TenantId, UnitId

# Credencial já verificada, opaca aqui: inventory não lê papel nem vínculo.
Actor = object

# As permissões, como **valores**: o enum é de identity.
PERMISSION_MANAGE_STOCK: Final = "manage_stock"
PERMISSION_MANAGE_TENANT: Final = "manage_tenant"
PERMISSION_MANAGE_PRODUCTS: Final = "manage_products"

TENANT_WIDE_PERMISSIONS: Final = frozenset({PERMISSION_MANAGE_TENANT, PERMISSION_MANAGE_PRODUCTS})


@dataclass(frozen=True)
class AuthorizedScope:
    """O que a autorização sobre uma unidade concedeu."""

    tenant_id: TenantId
    unit_id: UnitId
    user_id: str


@dataclass(frozen=True)
class AuthorizedTenantScope:
    """O que a autorização sobre o restaurante inteiro concedeu."""

    tenant_id: TenantId
    user_id: str


class AccessGuard(Protocol):
    """Autentica a credencial e autoriza o ator sobre o alvo, ou levanta."""

    def authenticate(self, request: object) -> Actor:
        """Verifica a credencial da requisição e devolve o ator (L-IG1)."""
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
            Exception: a recusa do implementador, sem tradução (L-IG1).
        """
        ...

    def authorize_tenant(
        self,
        actor: Actor,
        permission: str,
        *,
        tenant_id: str | None = None,
    ) -> AuthorizedTenantScope:
        """Autoriza `actor` a exercer a permissão sobre o restaurante inteiro (L-IG6).

        Raises:
            ValueError: permissão fora de `TENANT_WIDE_PERMISSIONS`.
            Exception: a recusa do implementador, sem tradução (L-IG1).
        """
        ...
