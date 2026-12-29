"""Entregador e entrega: cadastro, transições e o que nenhuma operação produz."""

import dataclasses
from collections.abc import Callable
from decimal import Decimal
from typing import Any

import pytest

from restaurant_hub.features.delivery.domain.entities.delivery import Delivery
from restaurant_hub.features.delivery.domain.exceptions.errors import (
    CustomerDataErasedError,
    DeliveryAlreadyFinishedError,
    InactiveCourierError,
    InvalidCourierNameError,
    InvalidDeliveryNoteError,
    InvalidDeliveryRecordError,
    InvalidDeliveryTransitionError,
    InvalidIdentifierError,
)
from restaurant_hub.features.delivery.domain.value_objects.amount_due import AmountDue
from restaurant_hub.features.delivery.domain.value_objects.customer import Customer
from restaurant_hub.features.delivery.domain.value_objects.delivery_status import (
    DeliveryStatus,
    NotDeliveredReason,
)
from restaurant_hub.features.delivery.domain.value_objects.phone import Phone
from tests.unit.features.delivery.domain.support import (
    CUSTOMER,
    ENDED,
    LEFT,
    courier,
    delivery,
)

pytestmark = pytest.mark.unit

_ABSENT = NotDeliveredReason.CUSTOMER_ABSENT

_STATES: dict[DeliveryStatus, Callable[[], Delivery]] = {
    DeliveryStatus.PENDING: delivery,
    DeliveryStatus.EN_ROUTE: lambda: delivery().dispatch(courier(), LEFT),
    DeliveryStatus.DELIVERED: lambda: delivery().dispatch(courier(), LEFT).complete(ENDED),
    DeliveryStatus.NOT_DELIVERED: lambda: delivery().dispatch(courier(), LEFT).fail(_ABSENT, ENDED),
}
_MOVES: dict[DeliveryStatus, Callable[[Delivery], Delivery]] = {
    DeliveryStatus.EN_ROUTE: lambda d: d.dispatch(courier(), LEFT),
    DeliveryStatus.DELIVERED: lambda d: d.complete(ENDED),
    DeliveryStatus.NOT_DELIVERED: lambda d: d.fail(_ABSENT, ENDED),
    DeliveryStatus.PENDING: Delivery.include_in_run,
}
_LEGAL = {
    (DeliveryStatus.PENDING, DeliveryStatus.EN_ROUTE),
    (DeliveryStatus.PENDING, DeliveryStatus.NOT_DELIVERED),
    (DeliveryStatus.EN_ROUTE, DeliveryStatus.DELIVERED),
    (DeliveryStatus.EN_ROUTE, DeliveryStatus.NOT_DELIVERED),
    # Stage 12.3 — entrar numa saída, também de novo (ADR 12.3.0001).
    (DeliveryStatus.PENDING, DeliveryStatus.PENDING),
    (DeliveryStatus.NOT_DELIVERED, DeliveryStatus.PENDING),
}


# --- entregador ------------------------------------------------------------------------------


def test_editar_o_entregador_troca_o_cadastro_e_sobe_a_versao() -> None:
    edited = courier().edit(name="Jonas", phone=Phone("11 90000-0000"), active=False)

    assert (edited.id, edited.name, edited.phone.value) == ("c1", "Jonas", "11 90000-0000")
    assert (edited.active, edited.version) == (False, 2)


@pytest.mark.parametrize("name", ["", " ", "J\x00", "x" * 121])
def test_nome_de_entregador_invalido_e_recusado(name: str) -> None:
    with pytest.raises(InvalidCourierNameError):
        courier(name=name)


@pytest.mark.parametrize("field", ["id", "tenant_id", "unit_id"])
@pytest.mark.parametrize("bad", ["", " ", "a\x00"])
def test_identificador_invalido_e_recusado(field: str, bad: str) -> None:
    with pytest.raises(InvalidIdentifierError):
        dataclasses.replace(courier(), **{field: bad})  # type: ignore[arg-type]
    with pytest.raises(InvalidIdentifierError):
        dataclasses.replace(delivery(), **{field: bad})  # type: ignore[arg-type]


def test_a_igualdade_e_por_identidade() -> None:
    assert courier() == courier(name="Outro")
    assert courier() != courier("c2")
    assert courier() != "c1"
    assert delivery() == delivery().dispatch(courier(), LEFT)
    assert delivery() != delivery("d2")
    assert delivery() != "d1"
    assert len({courier(), courier(name="Outro")}) == 1
    assert len({delivery(), delivery("d2")}) == 2  # noqa: PLR2004


def test_o_repr_nao_mostra_dado_pessoal() -> None:
    for entity in (courier(), delivery()):
        shown = repr(entity)
        for secret in ("João", "97777", "Maria", "Flores", "98888", "Portão"):
            assert secret not in shown
        assert "u1" in shown


# --- transições ------------------------------------------------------------------------------


@pytest.mark.parametrize("target", list(_MOVES))
@pytest.mark.parametrize("current", list(DeliveryStatus))
def test_a_matriz_de_transicoes(current: DeliveryStatus, target: DeliveryStatus) -> None:
    before = _STATES[current]()
    assert before.status is current

    if (current, target) in _LEGAL:
        after = _MOVES[target](before)
        assert (after.status, after.version) == (target, before.version + 1)
        return
    with pytest.raises(InvalidDeliveryTransitionError, match=rf"'{current}'.*'{target}'"):
        _MOVES[target](before)


def test_a_nova_tentativa_comeca_limpa_e_mantem_o_que_foi_digitado() -> None:
    failed = delivery().dispatch(courier(), LEFT).fail(_ABSENT, ENDED)

    again = failed.include_in_run()

    expected = dataclasses.replace(delivery(), version=failed.version + 1)
    assert dataclasses.asdict(again) == dataclasses.asdict(expected)


def test_sem_o_dado_do_cliente_a_entrega_nao_entra_em_saida_nem_sai() -> None:
    failed = delivery().fail(_ABSENT, ENDED)

    with pytest.raises(CustomerDataErasedError):
        dataclasses.replace(failed, customer=None, note=None).include_in_run()
    with pytest.raises(CustomerDataErasedError):
        dataclasses.replace(delivery(), customer=None, note=None).dispatch(courier(), LEFT)


def test_cada_transicao_grava_quem_quando_e_por_que() -> None:
    en_route = delivery().dispatch(courier(), LEFT)
    delivered = en_route.complete(ENDED)
    failed = en_route.fail(_ABSENT, ENDED)
    cancelled = delivery().fail(NotDeliveredReason.CANCELLED, ENDED)

    assert (en_route.courier_id, en_route.dispatched_at, en_route.finished_at) == ("c1", LEFT, None)
    assert (delivered.courier_id, delivered.dispatched_at, delivered.finished_at) == (
        "c1",
        LEFT,
        ENDED,
    )
    assert delivered.not_delivered_reason is None
    assert (failed.courier_id, failed.finished_at, failed.not_delivered_reason) == (
        "c1",
        ENDED,
        _ABSENT,
    )
    assert (cancelled.courier_id, cancelled.dispatched_at) == (None, None)
    assert cancelled.customer is CUSTOMER


def test_entregador_desativado_nao_recebe_entrega_nova() -> None:
    with pytest.raises(InactiveCourierError, match="c1"):
        delivery().dispatch(courier(active=False), LEFT)


# --- correção dos dados ----------------------------------------------------------------------

_OTHER = Customer("Ana", "Rua B, 2")


@pytest.mark.parametrize("current", list(DeliveryStatus))
def test_corrige_enquanto_nao_encerra(current: DeliveryStatus) -> None:
    before = _STATES[current]()

    if current.is_finished:
        with pytest.raises(DeliveryAlreadyFinishedError):
            before.edit(customer=_OTHER, amount_due=before.amount_due, note=None)
        return
    after = before.edit(customer=_OTHER, amount_due=AmountDue(Decimal(1)), note=None)
    assert (after.customer, after.amount_due.value, after.note) == (_OTHER, Decimal(1), None)
    assert (after.status, after.courier_id, after.version) == (
        current,
        before.courier_id,
        before.version + 1,
    )


@pytest.mark.parametrize("note", ["", " ", "a\x00", "x" * 501])
def test_observacao_invalida_e_recusada(note: str) -> None:
    with pytest.raises(InvalidDeliveryNoteError):
        dataclasses.replace(delivery(), note=note)


# --- o que nenhuma operação produz -------------------------------------------------------------


@pytest.mark.parametrize(
    ("current", "change"),
    [
        (DeliveryStatus.PENDING, {"version": 0}),
        (DeliveryStatus.PENDING, {"customer": None}),
        (DeliveryStatus.PENDING, {"courier_id": "c1"}),
        (DeliveryStatus.PENDING, {"courier_id": "c1", "dispatched_at": LEFT}),
        (DeliveryStatus.PENDING, {"finished_at": ENDED}),
        (DeliveryStatus.PENDING, {"not_delivered_reason": _ABSENT}),
        (DeliveryStatus.EN_ROUTE, {"courier_id": None, "dispatched_at": None}),
        (DeliveryStatus.EN_ROUTE, {"dispatched_at": None}),
        (DeliveryStatus.DELIVERED, {"finished_at": None}),
        (DeliveryStatus.DELIVERED, {"courier_id": None, "dispatched_at": None}),
        (DeliveryStatus.DELIVERED, {"not_delivered_reason": _ABSENT}),
        (DeliveryStatus.NOT_DELIVERED, {"not_delivered_reason": None}),
        (DeliveryStatus.NOT_DELIVERED, {"finished_at": None}),
    ],
)
def test_registro_inconsistente_e_recusado(current: DeliveryStatus, change: dict[str, Any]) -> None:
    with pytest.raises(InvalidDeliveryRecordError):
        dataclasses.replace(_STATES[current](), **change)


def test_versao_de_entregador_menor_que_1_e_recusada() -> None:
    with pytest.raises(InvalidDeliveryRecordError):
        dataclasses.replace(courier(), version=0)


def test_a_entrega_sem_o_cliente_apagado_continua_valida() -> None:
    """O que sobra depois do prazo de guarda (ADR 12.1.0002)."""
    erased = dataclasses.replace(_STATES[DeliveryStatus.DELIVERED](), customer=None, note=None)

    assert (erased.status, erased.amount_due.value) == (
        DeliveryStatus.DELIVERED,
        Decimal("45.90"),
    )
