"""Adapter de saída: o `WritePermit` sobre a fachada de billing (ADR 13.4.0001)."""

from restaurant_hub.features.billing.application.facade import BillingWriteAccessFacade
from restaurant_hub.features.ordering.domain.value_objects.identifiers import TenantId


class LocalWritePermit:
    """A resposta de billing, a mesma que o ponto único da API usa para as rotas com login."""

    def __init__(self, facade: BillingWriteAccessFacade) -> None:
        self._facade = facade

    def accepts_writes(self, tenant_id: TenantId) -> bool:
        """`False` se o restaurante está suspenso ou cancelado, com o bloqueio ligado."""
        return self._facade.accepts_writes(tenant_id)
