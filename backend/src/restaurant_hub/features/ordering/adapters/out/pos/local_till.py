"""Adapter de saída: o `Till` sobre a fachada de pos (Stage 11.5, ADR 11.5.0001).

**A aresta ordering → pos** (ADR 0.0.0034): este pacote é o único de ordering que importa pos, e só
`pos.application.facade`, pelo par nomeado no contrato `bc-independence`.
"""

from restaurant_hub.features.ordering.application.ports.out.till import (
    TillAnswer,
    TillOrder,
    TillOutcome,
)
from restaurant_hub.features.ordering.domain.value_objects.identifiers import TenantId, UnitId
from restaurant_hub.features.ordering.domain.value_objects.till import TillProblem
from restaurant_hub.features.pos.application.facade import PosOrder, PosOrderFacade, PosOrderLine


class LocalTill:
    """O caixa da unidade, no mesmo processo."""

    def __init__(self, facade: PosOrderFacade) -> None:
        self._facade = facade

    def is_connected(self, tenant_id: TenantId, unit_id: UnitId) -> bool:
        """L-TL1."""
        return self._facade.takes_orders(tenant_id, unit_id)

    def send(self, tenant_id: TenantId, unit_id: UnitId, order: TillOrder) -> TillAnswer:
        """L-TL2 e L-TL3 — os valores dos dois conjuntos são os mesmos, e um teste os compara."""
        answer = self._facade.send_order(
            tenant_id,
            unit_id,
            PosOrder(
                reference=order.order_id,
                label=f"Mesa {order.table_name}",
                lines=tuple(
                    PosOrderLine(line.pos_code, line.unit_price, line.quantity)
                    for line in order.lines
                ),
            ),
        )
        return TillAnswer(
            outcome=TillOutcome(answer.outcome.value),
            till_order_id=answer.pos_order_id,
            problem=TillProblem(answer.problem.value) if answer.problem is not None else None,
        )
