"""Adapter de saída: o `LoginEmailDirectory` de scheduling sobre a fachada de identity.

Importa **um** módulo de identity, `identity.application.facade`, pelo par já nomeado no
contrato `bc-independence` (`scheduling.adapters.out.identity.* -> identity.application.facade`,
ADR 4.5.0003) — o mesmo do `LocalAccessGuard`. Desde a issue #322 lê o e-mail por
`IdentityFacade.login_emails`; até ali recebia do `composition_root` um chamável montado
sobre `UserRepository.find_by_id` e lia a conta pela forma, o contorno que o ADR 4.6.0001 §4
registrou enquanto identity não podia ser tocado.

As leis do port (L-LE1 tenant, L-LE2 lote) são cumpridas por identity, dono da conta: a
fachada omite a conta desconhecida, a de outro restaurante e a sem restaurante, e responde
só pelos ids pedidos. Este adapter repassa o tenant e o lote e devolve o mapa; a suíte de
contrato confere as duas leis sobre ele, com a fachada real por baixo.

Sem `try/except`: a falha da leitura sobe crua, e o use case decide (ADR 4.6.0001 §3).
"""

from collections.abc import Mapping

from restaurant_hub.features.identity.application.facade import IdentityFacade
from restaurant_hub.features.scheduling.domain.value_objects.identifiers import TenantId


class LocalLoginEmailDirectory:
    """Implementação in-process do `LoginEmailDirectory`, sobre a `IdentityFacade`."""

    def __init__(self, identity: IdentityFacade) -> None:
        self._identity = identity

    def login_emails(self, tenant_id: TenantId, user_ids: frozenset[str]) -> Mapping[str, str]:
        return self._identity.login_emails(tenant_id=tenant_id, user_ids=user_ids)
