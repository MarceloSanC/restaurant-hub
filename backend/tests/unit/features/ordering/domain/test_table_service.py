"""O atendimento: pedido só com ele aberto, e encerrar só sem pedido pendente."""

from datetime import datetime, timedelta
from typing import Any

import pytest

from restaurant_hub.features.ordering.domain.exceptions.errors import (
    InvalidIdentifierError,
    InvalidTableServiceError,
    PendingOrdersError,
    TableServiceClosedError,
)
from restaurant_hub.features.ordering.domain.value_objects.identifiers import OrderId
from restaurant_hub.features.ordering.domain.value_objects.order_author import OrderAuthor
from restaurant_hub.features.ordering.domain.value_objects.order_status import OrderStatus
from tests.unit.features.ordering.domain.support import NOW, item, service

pytestmark = pytest.mark.unit

_LATER = NOW + timedelta(hours=1)


def test_o_pedido_nasce_recebido_com_o_endereco_do_atendimento() -> None:
    placed = service().place_order(
        OrderId("o1"), author=OrderAuthor.table(), items=(item(),), at=_LATER
    )

    assert (placed.id, placed.tenant_id, placed.unit_id) == ("o1", "t1", "u1")
    assert (placed.service_id, placed.table_id) == ("s1", "m1")
    assert (placed.author, placed.placed_at) == (OrderAuthor.table(), _LATER)
    assert (placed.status, placed.version, placed.last_change) == (OrderStatus.RECEIVED, 1, None)


def test_encerrar_grava_quem_e_quando() -> None:
    closed = service().close(by="bia", at=_LATER, pending_orders=0)

    assert (closed.is_open, closed.closed_by, closed.closed_at) == (False, "bia", _LATER)
    assert (closed.opened_by, closed.opened_at) == ("ana", NOW)


def test_com_pedido_pendente_nao_se_encerra() -> None:
    with pytest.raises(PendingOrdersError, match="2") as excinfo:
        service().close(by="ana", at=_LATER, pending_orders=2)
    assert excinfo.value.pending == 2  # noqa: PLR2004


def test_encerrado_nao_recebe_pedido_nem_se_encerra_de_novo() -> None:
    closed = service(closed_by="bia", closed_at=_LATER)

    with pytest.raises(TableServiceClosedError):
        closed.place_order(OrderId("o1"), author=OrderAuthor.table(), items=(item(),), at=_LATER)
    with pytest.raises(TableServiceClosedError):
        closed.close(by="ana", at=_LATER, pending_orders=1)


@pytest.mark.parametrize(
    "changes",
    [
        {"opened_by": " "},
        {"opened_at": datetime(2026, 12, 28)},
        {"closed_by": "bia"},
        {"closed_at": NOW},
        {"closed_by": " ", "closed_at": NOW},
        {"closed_by": "bia", "closed_at": datetime(2026, 12, 28)},
    ],
)
def test_atendimento_incoerente_e_recusado(changes: dict[str, Any]) -> None:
    with pytest.raises(InvalidTableServiceError):
        service(**changes)


@pytest.mark.parametrize("field", ["id", "tenant_id", "unit_id", "table_id"])
def test_identificador_vazio_e_recusado(field: str) -> None:
    with pytest.raises(InvalidIdentifierError):
        service(**{field: ""})


def test_igualdade_por_identidade() -> None:
    assert service() == service(opened_by="bia")
    assert service() != service(id="s2")
    assert service() != "s1"
    assert len({service(), service(opened_by="bia")}) == 1
