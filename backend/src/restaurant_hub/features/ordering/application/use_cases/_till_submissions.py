"""O envio que a equipe viu na lista do caixa, para os dois use cases que o mudam."""

from restaurant_hub.features.ordering.application.errors import (
    OrderNotFoundError,
    TillSubmissionConflictError,
    TillSubmissionNotFoundError,
)
from restaurant_hub.features.ordering.application.ports.out.order_repository import OrderRepository
from restaurant_hub.features.ordering.application.ports.out.till_submission_repository import (
    TillSubmissionRepository,
)
from restaurant_hub.features.ordering.domain.entities.till_submission import TillSubmission
from restaurant_hub.features.ordering.domain.value_objects.identifiers import (
    OrderId,
    TenantId,
    UnitId,
)
from restaurant_hub.features.ordering.domain.value_objects.order_status import OrderStatus


def seen_submission(  # noqa: PLR0913 — os dois repositórios, o endereço e a versão vista
    submissions: TillSubmissionRepository,
    orders: OrderRepository,
    tenant_id: TenantId,
    unit_id: UnitId,
    order_id: OrderId,
    expected_version: int,
) -> tuple[TillSubmission, bool]:
    """O envio na versão que a pessoa viu, e se o pedido está cancelado agora.

    Raises:
        TillSubmissionNotFoundError: a unidade não tem este pedido, ou ele não era de ir ao caixa.
        TillSubmissionConflictError: o envio andou depois que a pessoa o viu.
    """
    submission = submissions.find_by_order(tenant_id, unit_id, order_id)
    if submission is None:
        raise TillSubmissionNotFoundError(order_id)
    if submission.version != expected_version:
        raise TillSubmissionConflictError
    order = orders.find_by_id(tenant_id, unit_id, order_id)
    if order is None:  # o envio aponta para o pedido: só um dado corrompido chega aqui
        raise OrderNotFoundError(order_id)
    return submission, order.status is OrderStatus.CANCELLED
