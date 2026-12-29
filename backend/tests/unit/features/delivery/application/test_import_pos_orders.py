"""Trazer os pedidos do PDV: o que vira entrega, o que fica de fora e o que o cancelamento faz."""

import dataclasses
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from typing import Any

import pytest

from restaurant_hub.features.delivery.application.dtos.commands import (
    CompleteDeliveryCommand,
    DispatchDeliveryCommand,
    FailDeliveryCommand,
    UpdateDeliveryCommand,
)
from restaurant_hub.features.delivery.application.dtos.pos_import import (
    ImportPosOrdersCommand,
    PosOrdersImportResult,
    SkippedOrderReason,
)
from restaurant_hub.features.delivery.application.errors import (
    InvalidImportDayError,
    PosUnavailableError,
)
from restaurant_hub.features.delivery.application.ports.out.pos_order_reader import (
    PosOrder,
    PosOrderState,
)
from restaurant_hub.features.delivery.domain.value_objects.delivery_status import (
    DeliveryStatus,
    NotDeliveredReason,
)
from restaurant_hub.features.delivery.domain.value_objects.identifiers import (
    CourierId,
    DeliveryId,
)
from tests.unit.features.delivery.application.support import DETAILS, NOW, World
from tests.unit.features.delivery.domain.support import T1, U1

pytestmark = pytest.mark.unit

# 28/12 às 18h30 em São Paulo; `NOW` é 19h do mesmo dia.
_AT = datetime(2026, 12, 28, 21, 30, tzinfo=UTC)
_TODAY, _YESTERDAY = date(2026, 12, 28), date(2026, 12, 27)
_ORDER = PosOrder(
    order_id="p1",
    ordered_at=_AT,
    scheduled_for=None,
    state=PosOrderState.OPEN,
    amount=Decimal("58.90"),
    customer_name="Maria Souza",
    customer_phone="(11) 98888-7777",
    address="Rua das Flores, 10, Centro",
    note="Portão azul",
)


def _order(order_id: str = "p1", **changes: Any) -> PosOrder:  # noqa: ANN401 — campos do pedido
    return dataclasses.replace(_ORDER, order_id=order_id, **changes)


def _import(world: World, *orders: PosOrder, day: date | None = None) -> PosOrdersImportResult:
    world.pos.orders = list(orders)
    result: PosOrdersImportResult = world.use_cases()["import_pos_orders"].execute(
        ImportPosOrdersCommand(world.actor, T1, U1, day)
    )
    return result


def _id(result: PosOrdersImportResult) -> DeliveryId:
    return DeliveryId(result.imported[0].delivery_id)


def _status(world: World, id_: DeliveryId) -> DeliveryStatus:
    found = world.deliveries.find_by_id(T1, U1, id_)
    assert found is not None
    return found.status


def _dispatch(world: World, id_: DeliveryId) -> None:
    world.use_cases()["dispatch_delivery"].execute(
        DispatchDeliveryCommand(world.actor, T1, U1, id_, CourierId("c1"), 1)
    )


def test_o_pedido_vira_uma_entrega_pendente_digitada_agora(world: World) -> None:
    result = _import(world, _order())

    (created,) = result.imported
    assert created.customer is not None
    assert (created.customer.name, created.customer.address, created.customer.phone) == (
        "Maria Souza",
        "Rua das Flores, 10, Centro",
        "(11) 98888-7777",
    )
    assert (created.amount_due, created.note) == (Decimal("58.90"), "Portão azul")
    assert (created.status, created.version) == (DeliveryStatus.PENDING, 1)
    # O prazo de guarda e o dia da lista correm daqui, e não do pedido.
    assert created.created_at == NOW
    assert (result.day, result.cancelled, result.skipped) == (_TODAY, (), ())


def test_a_lista_do_dia_fica_na_ordem_do_pdv(world: World) -> None:
    result = _import(world, *(_order(f"p{n}") for n in range(4)))

    moments = [item.created_at for item in result.imported]
    assert moments == sorted(set(moments))
    assert moments[-1] - NOW < timedelta(milliseconds=1)


def test_trazer_de_novo_nao_duplica_nem_desfaz_a_edicao(world: World) -> None:
    id_ = _id(_import(world, _order()))
    world.use_cases()["update_delivery"].execute(
        UpdateDeliveryCommand(world.actor, T1, U1, id_, DETAILS, 1)
    )

    # No PDV o pedido também mudou, e perdeu o endereço: nem assim ele volta ou aparece de fora.
    again = _import(world, _order(address=None, amount=Decimal("1")))

    assert (again.imported, again.skipped) == ((), ())
    kept = world.deliveries.find_by_id(T1, U1, id_)
    assert kept is not None
    assert kept.customer is not None
    assert (kept.customer.name, kept.amount_due.value) == ("Ana", Decimal("12.50"))


@pytest.mark.parametrize(
    ("changes", "reason"),
    [
        ({"address": None}, SkippedOrderReason.ADDRESS_MISSING),
        ({"address": "R" * 301}, SkippedOrderReason.ADDRESS_TOO_LONG),
        ({"customer_name": None}, SkippedOrderReason.CUSTOMER_NAME_MISSING),
        ({"state": PosOrderState.AWAITING_PAYMENT}, SkippedOrderReason.AWAITING_PAYMENT),
        ({"amount": Decimal("100000000")}, SkippedOrderReason.INVALID_DATA),
    ],
)
def test_o_que_nao_serve_volta_com_o_motivo_e_os_outros_entram(
    world: World, changes: dict[str, Any], reason: SkippedOrderReason
) -> None:
    result = _import(world, _order("p1", **changes), _order("p2"))

    assert [(s.order_id, s.ordered_at, s.reason) for s in result.skipped] == [("p1", _AT, reason)]
    assert len(result.imported) == 1
    # Corrigido no PDV, entra na próxima vez.
    fixed = _import(world, _order("p1"), _order("p2"))
    assert (len(fixed.imported), fixed.skipped) == (1, ())


def test_o_telefone_torto_nao_impede_a_entrega(world: World) -> None:
    result = _import(world, _order("p1", customer_phone="ramal"), _order("p2", customer_phone=None))

    assert [i.customer.phone for i in result.imported if i.customer] == [None, None]


def test_a_hora_combinada_entra_na_observacao_no_relogio_da_unidade(world: World) -> None:
    at = datetime(2026, 12, 29, 0, 15, tzinfo=UTC)
    result = _import(
        world,
        _order("p1", scheduled_for=at),
        _order("p2", scheduled_for=at, note=None),
        _order("p3", note=None),
        _order("p4", note="x" * 501, customer_name="n" * 121),
    )

    first, second, third, fourth = (item.note for item in result.imported)
    assert first == "Agendado para 28/12 às 21:15. Portão azul"
    assert second == "Agendado para 28/12 às 21:15"
    assert third is None
    assert fourth == "x" * 499 + "…"
    assert result.imported[3].customer is not None
    assert result.imported[3].customer.name == "n" * 119 + "…"


def test_cancelada_antes_de_sair_encerra_a_pendente_uma_vez(world: World) -> None:
    id_ = _id(_import(world, _order()))
    gone = _order(state=PosOrderState.CANCELLED)

    result = _import(world, gone)

    assert [(d.delivery_id, d.not_delivered_reason) for d in result.cancelled] == [
        (id_, NotDeliveredReason.CANCELLED)
    ]
    assert _status(world, id_) is DeliveryStatus.NOT_DELIVERED
    again = _import(world, gone)
    assert (again.cancelled, again.cancelled_after_leaving) == ((), ())


@pytest.mark.parametrize("delivered", [False, True])
def test_cancelada_depois_de_sair_avisa_e_nao_mexe(world: World, delivered: bool) -> None:
    id_ = _id(_import(world, _order()))
    _dispatch(world, id_)
    if delivered:
        world.use_cases()["complete_delivery"].execute(
            CompleteDeliveryCommand(world.actor, T1, U1, id_, 2)
        )
    before = world.deliveries.find_by_id(T1, U1, id_)
    assert before is not None

    result = _import(world, _order(state=PosOrderState.CANCELLED))

    assert result.cancelled == ()
    assert [d.delivery_id for d in result.cancelled_after_leaving] == [id_]
    after = world.deliveries.find_by_id(T1, U1, id_)
    assert after is not None
    assert (after.status, after.version) == (before.status, before.version)


def test_a_que_ja_foi_encerrada_aqui_sem_entregar_nao_vira_aviso(world: World) -> None:
    id_ = _id(_import(world, _order()))
    world.use_cases()["fail_delivery"].execute(
        FailDeliveryCommand(world.actor, T1, U1, id_, NotDeliveredReason.OTHER, 1)
    )

    result = _import(world, _order(state=PosOrderState.CANCELLED))

    assert (result.cancelled, result.cancelled_after_leaving) == ((), ())


def test_o_pedido_que_ja_chega_cancelado_e_ignorado(world: World) -> None:
    result = _import(world, _order(state=PosOrderState.CANCELLED, address=None))

    assert (result.imported, result.cancelled, result.skipped) == ((), (), ())


def test_ontem_vale_e_o_dia_e_o_do_relogio_da_unidade(world: World) -> None:
    # 23h50 do dia 27 em São Paulo, já dia 28 em UTC.
    late = _order("p1", ordered_at=datetime(2026, 12, 28, 2, 50, tzinfo=UTC))

    assert _import(world, late, day=_TODAY).imported == ()
    result = _import(world, late, day=_YESTERDAY)

    assert (result.day, len(result.imported)) == (_YESTERDAY, 1)


@pytest.mark.parametrize("day", [date(2026, 12, 26), date(2026, 12, 29), date.max, date.min])
def test_outro_dia_e_recusado_sem_consultar_o_pdv(world: World, day: date) -> None:
    world.pos.failure = AssertionError("consultou o PDV")

    with pytest.raises(InvalidImportDayError):
        _import(world, day=day)


def test_o_pdv_fora_do_ar_nao_grava_nada(world: World) -> None:
    world.pos.failure = PosUnavailableError("fora do ar")

    with pytest.raises(PosUnavailableError):
        _import(world, _order())

    assert world.pos_orders.list_known(T1, U1, ["p1"]) == frozenset()


def test_nada_do_cliente_aparece_no_repr(world: World) -> None:
    result = _import(world, _order("p1"), _order("p2", address=None))

    shown = repr(result) + repr(_order())
    for secret in ("Maria", "Flores", "98888", "Portão"):
        assert secret not in shown


@pytest.fixture
def world() -> World:
    return World()
