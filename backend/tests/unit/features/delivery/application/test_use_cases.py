"""Os use cases de delivery sobre os fakes."""

import dataclasses
from collections.abc import Callable
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from typing import Any

import pytest

from restaurant_hub.features.delivery.application.dtos.commands import (
    CompleteDeliveryCommand,
    CreateCourierCommand,
    CreateDeliveryCommand,
    DispatchDeliveryCommand,
    FailDeliveryCommand,
    UpdateCourierCommand,
    UpdateDeliveryCommand,
)
from restaurant_hub.features.delivery.application.dtos.queries import (
    ListCouriersQuery,
    ListDeliveriesQuery,
)
from restaurant_hub.features.delivery.application.dtos.results import (
    CustomerResult,
    DeliveryDayResult,
    DeliveryResult,
)
from restaurant_hub.features.delivery.application.errors import (
    CourierNotFoundError,
    CourierRequestReusedError,
    CourierVersionConflictError,
    DeliveryNotFoundError,
    DeliveryRequestReusedError,
    DeliveryVersionConflictError,
    InvalidDeliveryDayError,
    UnitTimezoneUnavailableError,
)
from restaurant_hub.features.delivery.application.use_cases._day import (
    MAX_OPEN_FROM_PREVIOUS_DAYS,
)
from restaurant_hub.features.delivery.application.use_cases.erase_customer_data import (
    EraseCustomerDataUseCase,
)
from restaurant_hub.features.delivery.domain.exceptions.errors import (
    DeliveryAlreadyFinishedError,
    InactiveCourierError,
    InvalidDeliveryTransitionError,
    InvalidPhoneError,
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
from tests.unit.features.delivery.domain.support import T1, U1, U2, courier, delivery

pytestmark = pytest.mark.unit

_C1, _D1 = CourierId("c1"), DeliveryId("d1")


@pytest.fixture
def world() -> World:
    return World()


def _at(world: World, instant: datetime) -> None:
    world.clock.advance(instant - world.clock.now())


def _run(world: World, name: str, command_type: Callable[..., object], *args: object) -> Any:  # noqa: ANN401 — o result de cada use case
    return world.use_cases()[name].execute(command_type(world.actor, T1, U1, *args))


def _dispatch(world: World, version: int = 1, courier_id: CourierId = _C1) -> DeliveryResult:
    result = _run(world, "dispatch_delivery", DispatchDeliveryCommand, _D1, courier_id, version)
    assert isinstance(result, DeliveryResult)
    return result


def _day(world: World, day: date | None) -> DeliveryDayResult:
    result = _run(world, "list_deliveries", ListDeliveriesQuery, day)
    assert isinstance(result, DeliveryDayResult)
    return result


# --- entregador ------------------------------------------------------------------------------


def test_cadastra_o_entregador_ativo_na_unidade(world: World) -> None:
    created = _run(world, "create_courier", CreateCourierCommand, "Bia", "11 90000-0000")

    assert (created.name, created.phone, created.active, created.version) == (
        "Bia",
        "11 90000-0000",
        True,
        1,
    )
    stored = world.couriers.find_by_id(T1, U1, CourierId(created.courier_id))
    assert stored is not None
    assert stored.name == "Bia"


def test_desativar_tira_da_lista_e_preserva_as_entregas_dele(world: World) -> None:
    """O terceiro critério da issue #355."""
    _dispatch(world)
    edited = _run(
        world, "update_courier", UpdateCourierCommand, _C1, "João", "11 97777-6666", False, 1
    )
    assert (edited.active, edited.version) == (False, 2)

    assert _run(world, "list_couriers", ListCouriersQuery, False) == ()
    assert _run(world, "list_couriers", ListCouriersQuery, True) == (edited,)
    (kept,) = _day(world, date(2026, 12, 28)).deliveries
    assert (kept.courier_id, kept.status) == ("c1", DeliveryStatus.EN_ROUTE)
    # O que já está com ele termina normalmente.
    done = _run(world, "complete_delivery", CompleteDeliveryCommand, _D1, 2)
    assert (done.status, done.courier_id) == (DeliveryStatus.DELIVERED, "c1")


def test_edicao_sobre_versao_velha_e_recusada(world: World) -> None:
    args = (_C1, "Jonas", "11 97777-6666", True, 1)
    _run(world, "update_courier", UpdateCourierCommand, *args)

    with pytest.raises(CourierVersionConflictError, match=r"esperada 1, atual 2"):
        _run(world, "update_courier", UpdateCourierCommand, *args)


def test_entregador_de_outra_unidade_nao_existe(world: World) -> None:
    world.couriers.add(courier("c2", unit=U2))

    with pytest.raises(CourierNotFoundError):
        _run(
            world,
            "update_courier",
            UpdateCourierCommand,
            CourierId("c2"),
            "X",
            "11 97777-6666",
            True,
            1,
        )
    with pytest.raises(CourierNotFoundError):
        _dispatch(world, courier_id=CourierId("c2"))


# --- entrega ---------------------------------------------------------------------------------


def test_digita_a_entrega_pendente_com_o_instante_do_relogio(world: World) -> None:
    created = _run(world, "create_delivery", CreateDeliveryCommand, DETAILS)

    assert created == DeliveryResult(
        delivery_id=created.delivery_id,
        status=DeliveryStatus.PENDING,
        customer=CustomerResult("Ana", "Rua B, 2", "11 90000-0000"),
        amount_due=Decimal("12.50"),
        note="Sem cebola",
        courier_id=None,
        not_delivered_reason=None,
        created_at=NOW,
        dispatched_at=None,
        finished_at=None,
        version=1,
    )
    assert created in _day(world, None).deliveries


def test_da_saida_ao_encerramento(world: World) -> None:
    sent = _dispatch(world)
    _at(world, NOW + timedelta(minutes=20))
    done = _run(world, "complete_delivery", CompleteDeliveryCommand, _D1, 2)

    assert (sent.status, sent.courier_id, sent.dispatched_at) == (
        DeliveryStatus.EN_ROUTE,
        "c1",
        NOW,
    )
    assert (done.status, done.finished_at, done.version) == (
        DeliveryStatus.DELIVERED,
        NOW + timedelta(minutes=20),
        3,
    )


def test_nao_entregue_leva_o_motivo(world: World) -> None:
    reason = NotDeliveredReason.ADDRESS_NOT_FOUND
    failed = _run(world, "fail_delivery", FailDeliveryCommand, _D1, reason, 1)

    assert (failed.status, failed.not_delivered_reason, failed.finished_at) == (
        DeliveryStatus.NOT_DELIVERED,
        reason,
        NOW,
    )


def test_corrige_os_dados(world: World) -> None:
    changed = _run(world, "update_delivery", UpdateDeliveryCommand, _D1, DETAILS, 1)

    assert changed.customer == CustomerResult("Ana", "Rua B, 2", "11 90000-0000")
    assert (changed.amount_due, changed.note, changed.version) == (
        Decimal("12.50"),
        "Sem cebola",
        2,
    )


def test_as_recusas_nao_gravam_nada(world: World) -> None:
    before = world.deliveries.find_by_id(T1, U1, _D1)
    with pytest.raises(InvalidDeliveryTransitionError):
        _run(world, "complete_delivery", CompleteDeliveryCommand, _D1, 1)
    world.couriers.add(courier("c9", active=False))
    with pytest.raises(InactiveCourierError):
        _dispatch(world, courier_id=CourierId("c9"))
    assert world.deliveries.find_by_id(T1, U1, _D1) is before

    _run(world, "fail_delivery", FailDeliveryCommand, _D1, NotDeliveredReason.OTHER, 1)
    with pytest.raises(DeliveryAlreadyFinishedError):
        _run(world, "update_delivery", UpdateDeliveryCommand, _D1, DETAILS, 2)
    with pytest.raises(InvalidDeliveryTransitionError):
        _run(world, "fail_delivery", FailDeliveryCommand, _D1, NotDeliveredReason.OTHER, 2)


_CHANGES: list[tuple[str, Callable[..., object], tuple[object, ...]]] = [
    ("update_delivery", UpdateDeliveryCommand, (DETAILS,)),
    ("dispatch_delivery", DispatchDeliveryCommand, (_C1,)),
    ("complete_delivery", CompleteDeliveryCommand, ()),
    ("fail_delivery", FailDeliveryCommand, (NotDeliveredReason.OTHER,)),
]


@pytest.mark.parametrize(("name", "command", "args"), _CHANGES)
def test_toda_mudanca_confere_a_unidade_e_a_versao(
    world: World, name: str, command: Callable[..., object], args: tuple[object, ...]
) -> None:
    world.deliveries.add(delivery("d2", unit=U2))

    with pytest.raises(DeliveryNotFoundError):
        _run(world, name, command, DeliveryId("d2"), *args, 1)
    with pytest.raises(DeliveryVersionConflictError, match=r"esperada 7, atual 1"):
        _run(world, name, command, _D1, *args, 7)


def test_repetir_o_envio_devolve_o_entregador_ja_cadastrado(world: World) -> None:
    pedido = ("Bia", "11 90000-0000", "k1")
    primeiro = _run(world, "create_courier", CreateCourierCommand, *pedido)

    assert _run(world, "create_courier", CreateCourierCommand, *pedido) == primeiro
    for nome, telefone in (("Bia Lima", "11 90000-0000"), ("Bia", "11 90000-0001")):
        with pytest.raises(CourierRequestReusedError):
            _run(world, "create_courier", CreateCourierCommand, nome, telefone, "k1")
    assert len(_run(world, "list_couriers", ListCouriersQuery, True)) == 2  # noqa: PLR2004

    # Editado depois, volta como está: o conteúdo do primeiro envio não fica guardado.
    editado = _run(
        world,
        "update_courier",
        UpdateCourierCommand,
        CourierId(primeiro.courier_id),
        "Bia Lima",
        "11 90000-0000",
        False,
        1,
    )
    assert _run(world, "create_courier", CreateCourierCommand, *pedido) == editado


def test_repetir_o_envio_devolve_a_entrega_ja_criada(world: World) -> None:
    primeira = _run(world, "create_delivery", CreateDeliveryCommand, DETAILS, "k1")
    antes = len(_day(world, None).deliveries)
    world.clock.advance(timedelta(minutes=1))

    # `12.50` e `12.5` são o mesmo valor, e o instante é o do primeiro envio.
    igual = dataclasses.replace(DETAILS, amount_due=Decimal("12.5"))
    assert _run(world, "create_delivery", CreateDeliveryCommand, igual, "k1") == primeira

    for mudanca in (
        {"customer_name": "Bia"},
        {"address": "Rua C, 3"},
        {"customer_phone": None},
        {"amount_due": Decimal(13)},
        {"note": None},
    ):
        outra: Any = dataclasses.replace(DETAILS, **mudanca)
        with pytest.raises(DeliveryRequestReusedError):
            _run(world, "create_delivery", CreateDeliveryCommand, outra, "k1")
    assert len(_day(world, None).deliveries) == antes

    cancelada = _run(
        world,
        "fail_delivery",
        FailDeliveryCommand,
        DeliveryId(primeira.delivery_id),
        NotDeliveredReason.CANCELLED,
        1,
    )
    assert _run(world, "create_delivery", CreateDeliveryCommand, DETAILS, "k1") == cancelada


def test_sem_chave_cada_envio_cria(world: World) -> None:
    ids = {
        _run(world, "create_delivery", CreateDeliveryCommand, DETAILS).delivery_id for _ in range(2)
    }

    assert len(ids) == 2  # noqa: PLR2004


def test_dado_invalido_e_recusado_sem_gravar(world: World) -> None:
    with pytest.raises(InvalidPhoneError):
        _run(world, "create_courier", CreateCourierCommand, "Bia", "123")

    assert len(_run(world, "list_couriers", ListCouriersQuery, True)) == 1


# --- lista do dia ----------------------------------------------------------------------------


def test_hoje_e_o_dia_do_relogio_da_unidade(world: World) -> None:
    """À 1h UTC do dia 29 ainda é dia 28 em São Paulo."""
    world.deliveries.add(delivery("d0", created_at=datetime(2026, 12, 28, 2, 59, tzinfo=UTC)))
    world.deliveries.add(delivery("d2", created_at=datetime(2026, 12, 29, 2, 59, tzinfo=UTC)))
    world.deliveries.add(delivery("d3", created_at=datetime(2026, 12, 29, 3, 0, tzinfo=UTC)))
    _at(world, datetime(2026, 12, 29, 1, tzinfo=UTC))

    today = _day(world, None)

    assert today.day == date(2026, 12, 28)
    assert [d.delivery_id for d in today.deliveries] == ["d1", "d2"]
    assert [d.delivery_id for d in _day(world, date(2026, 12, 27)).deliveries] == ["d0"]
    assert [d.delivery_id for d in _day(world, date(2026, 12, 29)).deliveries] == ["d3"]


def test_a_entrega_de_ontem_que_nao_terminou_vem_a_parte_na_lista_de_hoje(world: World) -> None:
    """Issue #440: a pendente e a em rota; a encerrada fica no dia dela."""
    _dispatch(world)
    for id_, minute in (("d2", 1), ("d3", 2)):
        created_at = NOW + timedelta(minutes=minute)
        world.deliveries.add(delivery(id_, created_at=created_at))
    _run(world, "fail_delivery", FailDeliveryCommand, DeliveryId("d3"), NotDeliveredReason.OTHER, 1)
    _at(world, datetime(2026, 12, 29, 3, 1, tzinfo=UTC))
    world.deliveries.add(delivery("d4", created_at=world.clock.now()))

    today = _day(world, None)

    assert [d.delivery_id for d in today.deliveries] == ["d4"]
    assert [d.delivery_id for d in today.open_from_previous_days] == ["d1", "d2"]
    assert today.open_from_previous_days_total == len(today.open_from_previous_days)
    yesterday = _day(world, date(2026, 12, 28))
    assert [d.delivery_id for d in yesterday.deliveries] == ["d1", "d2", "d3"]
    assert (yesterday.open_from_previous_days, yesterday.open_from_previous_days_total) == ((), 0)


def test_o_esquecido_ha_semanas_nao_enche_a_lista_nem_some_em_silencio(world: World) -> None:
    for number in range(MAX_OPEN_FROM_PREVIOUS_DAYS):
        created_at = NOW + timedelta(seconds=number + 1)
        world.deliveries.add(delivery(f"e{number:02}", created_at=created_at))
    _at(world, NOW + timedelta(days=40))

    today = _day(world, None)

    # `d1`, a mais antiga, ficou de fora, e o total a conta.
    shown = [d.delivery_id for d in today.open_from_previous_days]
    assert shown == [f"e{number:02}" for number in range(MAX_OPEN_FROM_PREVIOUS_DAYS)]
    assert today.open_from_previous_days_total == MAX_OPEN_FROM_PREVIOUS_DAYS + 1


def test_dia_impossivel_e_unidade_sem_fuso_sao_recusados(world: World) -> None:
    with pytest.raises(InvalidDeliveryDayError):
        _day(world, date.max)
    world.timezones.zones.clear()
    with pytest.raises(UnitTimezoneUnavailableError):
        _day(world, None)


# --- prazo de guarda --------------------------------------------------------------------------


def test_apaga_o_cliente_da_entrega_com_90_dias_e_so_dela(world: World) -> None:
    _dispatch(world)
    created = delivery().created_at
    world.deliveries.add(delivery("d2", created_at=created + timedelta(microseconds=1)))
    _at(world, created + timedelta(days=90))
    erase = EraseCustomerDataUseCase(world.deliveries, world.clock)

    assert erase.execute() == 1
    assert erase.execute() == 0

    erased, kept = _day(world, date(2026, 12, 28)).deliveries
    assert (erased.delivery_id, erased.customer, erased.note) == ("d1", None, None)
    assert (erased.status, erased.courier_id, erased.amount_due) == (
        DeliveryStatus.EN_ROUTE,
        "c1",
        Decimal("45.90"),
    )
    assert kept.customer is not None


def test_edicao_em_andamento_nao_traz_o_dado_de_volta(world: World) -> None:
    _at(world, NOW + timedelta(days=91))
    EraseCustomerDataUseCase(world.deliveries, world.clock).execute()

    with pytest.raises(DeliveryVersionConflictError):
        _run(world, "update_delivery", UpdateDeliveryCommand, _D1, DETAILS, 1)


def test_o_repr_do_resultado_nao_mostra_dado_pessoal(world: World) -> None:
    shown = repr(_day(world, None)) + repr(_run(world, "list_couriers", ListCouriersQuery, True))

    assert "d1" in shown
    assert "c1" in shown
    for secret in ("Maria", "Flores", "98888", "Portão", "João", "97777"):
        assert secret not in shown
