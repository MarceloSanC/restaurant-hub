"""O pedido: estados, itens copiados, preço exato, autor e versão."""

import itertools
from datetime import datetime, timedelta
from decimal import Decimal
from typing import Any

import pytest

from restaurant_hub.features.ordering.domain.entities.order import Order, StatusChange
from restaurant_hub.features.ordering.domain.exceptions.errors import (
    InvalidIdentifierError,
    InvalidOrderError,
    InvalidOrderItemError,
    InvalidPriceError,
    InvalidStatusTransitionError,
)
from restaurant_hub.features.ordering.domain.value_objects.order_author import (
    AuthorKind,
    OrderAuthor,
)
from restaurant_hub.features.ordering.domain.value_objects.order_status import (
    PENDING_STATUSES,
    OrderStatus,
)
from restaurant_hub.features.ordering.domain.value_objects.price import Price
from tests.unit.features.ordering.domain.support import NOW, item, order

pytestmark = pytest.mark.unit

_LATER = NOW + timedelta(minutes=5)

# As passagens permitidas, transcritas do doc de domínio e não lidas do código.
_ALLOWED = {
    ("received", "preparing"),
    ("preparing", "ready"),
    ("ready", "delivered"),
    ("received", "cancelled"),
    ("preparing", "cancelled"),
    ("ready", "cancelled"),
}


def _in(status: OrderStatus, **changes: object) -> Order:
    if status is OrderStatus.RECEIVED:
        return order(**changes)
    return order(status=status, last_change=StatusChange("bia", NOW), version=2, **changes)


@pytest.mark.parametrize(("current", "target"), list(itertools.product(OrderStatus, OrderStatus)))
def test_toda_passagem_de_estado(current: OrderStatus, target: OrderStatus) -> None:
    before = _in(current)

    if (current.value, target.value) in _ALLOWED:
        after = before.move_to(target, by="caio", at=_LATER)
        assert (after.status, after.version) == (target, before.version + 1)
        assert after.last_change == StatusChange("caio", _LATER)
        assert (after.items, after.author, after.placed_at) == (
            before.items,
            before.author,
            before.placed_at,
        )
        return
    with pytest.raises(InvalidStatusTransitionError):
        before.move_to(target, by="caio", at=_LATER)


def test_pendente_e_o_que_ainda_nao_terminou() -> None:
    assert PENDING_STATUSES == (OrderStatus.RECEIVED, OrderStatus.PREPARING, OrderStatus.READY)


def test_total_e_exato_e_cancelado_nao_se_cobra() -> None:
    items = (
        item(unit_price=Price(Decimal("0.10")), quantity=3),
        item(unit_price=Price(Decimal("7.5"))),
    )

    assert str(order(items=items).total) == "7.80"
    assert str(order(items=items).amount_due) == "7.80"
    cancelled = _in(OrderStatus.CANCELLED, items=items)
    assert (str(cancelled.total), str(cancelled.amount_due)) == ("7.80", "0.00")


@pytest.mark.parametrize("raw", ["-0.01", "100000", "1.001", "0.000001", "NaN", "Infinity", "sNaN"])
def test_preco_invalido_e_recusado(raw: str) -> None:
    with pytest.raises(InvalidPriceError):
        Price(Decimal(raw))


@pytest.mark.parametrize(
    ("raw", "written"),
    [("0", "0.00"), ("-0", "0.00"), ("7.5", "7.50"), ("1.000", "1.00"), ("99999.99", "99999.99")],
)
def test_preco_sai_com_duas_casas(raw: str, written: str) -> None:
    assert str(Price(Decimal(raw)).amount) == written


@pytest.mark.parametrize(
    "changes",
    [
        {"product_id": ""},
        {"product_id": "p" * 201},
        {"name": " "},
        {"name": "x" * 121},
        {"name": "a\x00"},
        {"note": ""},
        {"note": "x" * 201},
        {"quantity": 0},
        {"quantity": 100},
    ],
)
def test_item_invalido_e_recusado(changes: dict[str, Any]) -> None:
    with pytest.raises(InvalidOrderItemError):
        item(**changes)


def test_os_limites_do_item_cabem() -> None:
    full = item(name="x" * 120, note="y" * 200, quantity=99, unit_price=Price(Decimal("0.01")))
    assert full.total == Decimal("0.99")


def test_autor_e_a_conta_do_atendente_ou_a_mesa_sem_conta() -> None:
    assert OrderAuthor.attendant("ana") == OrderAuthor(AuthorKind.ATTENDANT, "ana")
    assert OrderAuthor.table() == OrderAuthor(AuthorKind.TABLE)
    for kind, user_id in (
        (AuthorKind.TABLE, "ana"),
        (AuthorKind.ATTENDANT, None),
        (AuthorKind.ATTENDANT, " "),
    ):
        with pytest.raises(InvalidOrderError):
            OrderAuthor(kind, user_id)


@pytest.mark.parametrize(
    "changes",
    [
        {"items": ()},
        {"items": (item(),) * 51},
        {"placed_at": datetime(2026, 12, 28)},
        {"status": OrderStatus.READY, "version": 3},
        {"last_change": StatusChange("ana", NOW)},
        {"version": 2},
        {"status": OrderStatus.READY, "last_change": StatusChange("ana", NOW)},
    ],
)
def test_pedido_incoerente_e_recusado(changes: dict[str, Any]) -> None:
    with pytest.raises(InvalidOrderError):
        order(**changes)


def test_mudanca_de_estado_tem_autor_e_instante_com_fuso() -> None:
    with pytest.raises(InvalidOrderError):
        StatusChange(" ", NOW)
    with pytest.raises(InvalidOrderError):
        StatusChange("ana", datetime(2026, 12, 28))


@pytest.mark.parametrize("field", ["id", "tenant_id", "unit_id", "service_id", "table_id"])
def test_identificador_vazio_e_recusado(field: str) -> None:
    with pytest.raises(InvalidIdentifierError):
        order(**{field: ""})


def test_igualdade_por_identidade() -> None:
    assert order() == order(author=OrderAuthor.table())
    assert order() != order(id="o2")
    assert order() != "o1"
    assert len(order(items=(item(),) * 50).items) == 50  # noqa: PLR2004
    assert len({order(), order(author=OrderAuthor.table())}) == 1


def test_a_chave_do_envio_e_opcional_e_tem_limite() -> None:
    assert order().request_key is None
    assert order(request_key="k" * 64).request_key == "k" * 64
    for bad in ("", " ", "k" * 65, "a\x00"):
        with pytest.raises(InvalidOrderError):
            order(request_key=bad)
