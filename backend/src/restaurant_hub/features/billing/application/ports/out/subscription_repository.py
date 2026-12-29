"""Port de saída: persistência da assinatura e dos pagamentos dela.

**As leis** (provadas pelo contrato contra o fake e contra o Postgres):

- **L-SU1 — a ausência é uma assinatura.** O restaurante sem nada gravado volta como
  `Subscription(tenant_id)`, em teste sem prazo (ADR 13.1.0001). Nenhuma leitura devolve
  "não existe".
- **L-SU2 — registrar pagamento é uma transação só.** `settle` recebe a assinatura e o
  pagamento já gravado do período, lidos **sob o lock** do restaurante, e o que ele devolve é
  gravado junto: os dois, ou nenhum.
- **L-SU3 — repetição não grava.** Com `already_recorded`, ou com `settle` levantando, nada
  muda.
- **L-SU4 — tudo é do restaurante pedido.** O pagamento de um não aparece nem age no outro.
"""

from collections.abc import Callable, Iterable, Mapping
from datetime import date
from typing import Protocol

from restaurant_hub.features.billing.domain.entities.payment import Payment
from restaurant_hub.features.billing.domain.entities.subscription import (
    Settlement,
    Subscription,
)
from restaurant_hub.features.billing.domain.value_objects.identifiers import TenantId


class SubscriptionRepository(Protocol):
    """As assinaturas dos restaurantes."""

    def find_by_tenant(self, tenant_id: TenantId) -> Subscription:
        """A assinatura do restaurante (L-SU1)."""
        ...

    def list_by_tenants(self, tenant_ids: Iterable[TenantId]) -> Mapping[TenantId, Subscription]:
        """A assinatura de cada restaurante pedido, sem faltar nenhum (L-SU1)."""
        ...

    def record_payment(
        self,
        tenant_id: TenantId,
        starts_on: date,
        settle: Callable[[Subscription, Payment | None], Settlement],
    ) -> Settlement:
        """Registra o pagamento do período que começa em `starts_on` (L-SU2, L-SU3).

        `settle` é pura e pode levantar; a exceção sobe como é.
        """
        ...
