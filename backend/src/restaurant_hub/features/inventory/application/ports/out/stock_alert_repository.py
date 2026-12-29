"""Port de saída: quem pediu o e-mail de reposição de cada unidade.

Guarda só quem ligou; quem não está aqui não recebe nada, e é assim que o aviso nasce desligado.

**As leis** (suíte de contrato, contra o fake e o Postgres):

- **L-SA1** — `save` liga ou desliga o aviso de uma conta numa unidade; repetir não muda nada.
- **L-SA2** — `list_subscribers` traz só as contas da unidade do restaurante pedido.
"""

from typing import Protocol

from restaurant_hub.features.inventory.domain.value_objects.identifiers import TenantId, UnitId


class StockAlertRepository(Protocol):
    """Persistência de quem recebe o aviso."""

    def save(self, tenant_id: TenantId, unit_id: UnitId, user_id: str, *, enabled: bool) -> None:
        """Liga ou desliga o aviso da conta (L-SA1)."""
        ...

    def list_subscribers(self, tenant_id: TenantId, unit_id: UnitId) -> frozenset[str]:
        """As contas com o aviso ligado na unidade (L-SA2)."""
        ...
