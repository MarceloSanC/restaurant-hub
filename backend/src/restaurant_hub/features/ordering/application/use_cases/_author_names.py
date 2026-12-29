"""O nome do atendente nos pedidos de uma leitura (issue #437, ADR 0.0.0039 §5)."""

from collections.abc import Sequence
from dataclasses import replace

from restaurant_hub.features.ordering.application.dtos.results import (
    OrderResult,
    to_order_result,
)
from restaurant_hub.features.ordering.application.ports.out.author_names import AuthorNames
from restaurant_hub.features.ordering.domain.entities.order import Order
from restaurant_hub.features.ordering.domain.value_objects.identifiers import TenantId


def named_orders(
    tenant_id: TenantId, orders: Sequence[Order], authors: AuthorNames
) -> tuple[OrderResult, ...]:
    """Os pedidos, na mesma ordem, com o nome de cada atendente numa leitura só."""
    page = [to_order_result(order) for order in orders]
    names = authors.names_of(
        tenant_id, frozenset(order.author_id for order in page if order.author_id is not None)
    )
    return tuple(
        replace(
            order,
            author_name=None if order.author_id is None else names.get(order.author_id),
        )
        for order in page
    )
