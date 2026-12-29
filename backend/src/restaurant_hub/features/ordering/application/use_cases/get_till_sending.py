"""Use case: se os pedidos de mesa da unidade vão sozinhos ao caixa (issue #453, pedido 444a).

A lista do caixa vem vazia nos dois casos, sem pendência e sem envio, e a equipe precisa saber se
tem de digitar cada pedido. A resposta é a mesma pergunta que se faz ao lançar o pedido (L-TL1).
"""

from restaurant_hub.features.ordering.application.dtos.queries import GetTillSendingQuery
from restaurant_hub.features.ordering.application.dtos.results import TillSendingResult
from restaurant_hub.features.ordering.application.ports.out.access_guard import (
    PERMISSION_OPERATE_ORDERING,
    AccessGuard,
)
from restaurant_hub.features.ordering.application.ports.out.till import Till


class GetTillSendingUseCase:
    """Diz se o pedido lançado agora entra na fila do caixa."""

    def __init__(self, till: Till, guard: AccessGuard) -> None:
        self._till = till
        self._guard = guard

    def execute(self, query: GetTillSendingQuery) -> TillSendingResult:
        """Só o sim ou não: por que não vai é da ligação com o PDV, que é do dono."""
        # Autorização do alvo antes de tudo (ADR 0.0.0020).
        self._guard.authorize(
            query.actor,
            PERMISSION_OPERATE_ORDERING,
            tenant_id=query.tenant_id,
            unit_id=query.unit_id,
        )
        return TillSendingResult(
            sends_orders=self._till.is_connected(query.tenant_id, query.unit_id)
        )
