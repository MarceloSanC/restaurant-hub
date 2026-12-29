"""Use case: o que a equipe tem de ver ou fazer no caixa (Stage 11.5)."""

from restaurant_hub.features.ordering.application.dtos.queries import ListTillOrdersQuery
from restaurant_hub.features.ordering.application.dtos.results import (
    TillOrderResult,
    to_till_order_result,
)
from restaurant_hub.features.ordering.application.ports.out.access_guard import (
    PERMISSION_OPERATE_ORDERING,
    AccessGuard,
)
from restaurant_hub.features.ordering.application.ports.out.dining_table_repository import (
    DiningTableRepository,
)
from restaurant_hub.features.ordering.application.ports.out.order_repository import OrderRepository
from restaurant_hub.features.ordering.application.ports.out.product_codes import ProductCodes
from restaurant_hub.features.ordering.application.ports.out.till_submission_repository import (
    TillSubmissionRepository,
)
from restaurant_hub.features.ordering.domain.value_objects.order_status import OrderStatus
from restaurant_hub.shared.application.ports.out.clock import Clock


class ListTillOrdersUseCase:
    """Os pedidos que não estão no caixa como deviam, com o que digitar."""

    def __init__(  # noqa: PLR0913 — os três repositórios, os códigos, a hora e o guard
        self,
        submissions: TillSubmissionRepository,
        orders: OrderRepository,
        tables: DiningTableRepository,
        product_codes: ProductCodes,
        clock: Clock,
        guard: AccessGuard,
    ) -> None:
        self._submissions = submissions
        self._orders = orders
        self._tables = tables
        self._product_codes = product_codes
        self._clock = clock
        self._guard = guard

    def execute(self, query: ListTillOrdersQuery) -> tuple[TillOrderResult, ...]:
        """Na ordem em que os pedidos foram feitos; vazia sem PDV ligado ou sem pendência."""
        # Autorização do alvo antes de tudo (ADR 0.0.0020).
        self._guard.authorize(
            query.actor,
            PERMISSION_OPERATE_ORDERING,
            tenant_id=query.tenant_id,
            unit_id=query.unit_id,
        )
        now = self._clock.now()
        submissions = {
            submission.order_id: submission
            for submission in self._submissions.list_open(query.tenant_id, query.unit_id, now)
        }
        if not submissions:
            return ()
        orders = self._orders.list_by_ids(query.tenant_id, query.unit_id, frozenset(submissions))
        names = {
            table.id: table.name
            for table in self._tables.list_by_unit(query.tenant_id, query.unit_id)
        }
        codes = self._product_codes.read(
            query.tenant_id, frozenset(item.product_id for order in orders for item in order.items)
        )
        return tuple(
            to_till_order_result(submissions[order.id], order, names[order.table_id], codes)
            for order in orders
            # O pedido pode ter sido cancelado entre as duas leituras.
            if submissions[order.id].needs_attention(
                cancelled=order.status is OrderStatus.CANCELLED, now=now
            )
        )
