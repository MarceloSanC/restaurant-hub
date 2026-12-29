"""As leis de `DeliveryRepository` (L-DE1 a L-DE4, L-DE6 e L-DE7), contra o fake e o Postgres.

A L-DE5 é do adapter: `tests/integration/features/delivery/adapters/out/postgres/`.
"""

import dataclasses
from datetime import datetime, timedelta
from decimal import Decimal

import pytest

from restaurant_hub.features.delivery.application.errors import (
    DeliveryNotFoundError,
    DeliveryVersionConflictError,
)
from restaurant_hub.features.delivery.domain.entities.delivery import Delivery
from restaurant_hub.features.delivery.domain.value_objects.amount_due import AmountDue
from restaurant_hub.features.delivery.domain.value_objects.customer import Customer
from restaurant_hub.features.delivery.domain.value_objects.delivery_status import (
    NotDeliveredReason,
)
from restaurant_hub.features.delivery.domain.value_objects.identifiers import DeliveryId
from tests.contract.features.delivery.conftest import World
from tests.unit.features.delivery.domain.support import (
    CREATED,
    ENDED,
    LEFT,
    T1,
    T2,
    U1,
    U2,
    courier,
    delivery,
)

pytestmark = pytest.mark.contract

_TICK = timedelta(microseconds=1)


def _stored(world: World, id_: str = "d1") -> Delivery:
    found = world.deliveries.find_by_id(T1, U1, DeliveryId(id_))
    assert found is not None
    return found


def _same(left: Delivery, right: Delivery) -> bool:
    return dataclasses.asdict(left) == dataclasses.asdict(right)


def test_cada_estado_volta_como_foi_gravado(world: World) -> None:
    world.couriers.add(courier())
    pending = delivery()
    world.deliveries.add(pending)
    assert _same(_stored(world), pending)

    en_route = pending.dispatch(courier(), LEFT)
    world.deliveries.update(en_route)
    assert _same(_stored(world), en_route)

    delivered = en_route.complete(ENDED)
    world.deliveries.update(delivered)
    assert _same(_stored(world), delivered)


def test_a_chave_do_envio_grava_uma_vez_e_sobrevive_ao_dado_apagado(world: World) -> None:
    """L-DE7."""
    world.deliveries.add(delivery(), "k1")
    world.deliveries.erase_customer_data(CREATED)

    repeated = world.deliveries.add(delivery("d2"), "k1")

    assert (repeated.id, repeated.customer, repeated.version) == ("d1", None, 2)
    assert world.deliveries.find_by_id(T1, U1, DeliveryId("d2")) is None


def test_a_chave_e_da_unidade_e_sem_chave_sempre_grava(world: World) -> None:
    """L-DE7."""
    world.deliveries.add(delivery(), "k1")

    for other, key in (
        (delivery("d2", unit=U2), "k1"),
        (delivery("d3", tenant=T2), "k1"),
        (delivery("d4"), "k2"),
        (delivery("d5"), None),
        (delivery("d6"), None),
    ):
        assert world.deliveries.add(other, key).id == other.id
        assert world.deliveries.find_by_id(other.tenant_id, other.unit_id, other.id) is not None


@pytest.mark.parametrize("reason", NotDeliveredReason)
def test_cada_motivo_volta_como_foi_gravado(world: World, reason: NotDeliveredReason) -> None:
    world.deliveries.add(delivery())
    failed = delivery().fail(reason, ENDED)

    world.deliveries.update(failed)

    assert _same(_stored(world), failed)


def test_telefone_e_observacao_sao_opcionais_e_o_valor_volta_exato(world: World) -> None:
    bare = dataclasses.replace(
        delivery(),
        customer=Customer("Ana", "Rua B, 2", None),
        note=None,
        amount_due=AmountDue(Decimal("0.10")),
    )
    world.deliveries.add(bare)

    assert _same(_stored(world), bare)


def test_a_entrega_so_existe_na_unidade_dela(world: World) -> None:
    """L-DE1."""
    world.deliveries.add(delivery())

    for tenant, unit in ((T1, U2), (T2, U1)):
        elsewhere = delivery(tenant=tenant, unit=unit).fail(NotDeliveredReason.OTHER, ENDED)
        assert world.deliveries.find_by_id(tenant, unit, DeliveryId("d1")) is None
        assert world.deliveries.list_created_between(tenant, unit, CREATED, CREATED + _TICK) == ()
        with pytest.raises(DeliveryNotFoundError):
            world.deliveries.update(elsewhere)
    assert _same(_stored(world), delivery())


def test_a_busca_por_ids_traz_so_as_da_unidade(world: World) -> None:
    """L-DE1."""
    for id_ in ("d1", "d2", "d3"):
        world.deliveries.add(delivery(id_))
    world.deliveries.add(delivery("x1", unit=U2))
    world.deliveries.add(delivery("x2", tenant=T2))
    asked = [DeliveryId(id_) for id_ in ("d3", "d1", "x1", "x2", "nada")]

    assert {d.id for d in world.deliveries.list_by_ids(T1, U1, asked)} == {"d1", "d3"}
    assert world.deliveries.list_by_ids(T1, U1, []) == ()


def test_a_segunda_mudanca_sobre_a_mesma_versao_e_recusada(world: World) -> None:
    """L-DE2 — e a mudança não toca a entrega vizinha."""
    world.couriers.add(courier())
    world.deliveries.add(delivery())
    world.deliveries.add(delivery("d2"))
    winner = delivery().dispatch(courier(), LEFT)
    world.deliveries.update(winner)

    with pytest.raises(DeliveryVersionConflictError):
        world.deliveries.update(delivery().fail(NotDeliveredReason.CANCELLED, ENDED))

    assert _same(_stored(world), winner)
    assert _same(_stored(world, "d2"), delivery("d2"))


def test_a_lista_e_o_intervalo_semiaberto_por_criacao_e_id(world: World) -> None:
    """L-DE3."""
    end = CREATED + timedelta(hours=1)
    for id_, created_at in (
        ("before", CREATED - _TICK),
        ("b", CREATED),
        ("B", CREATED),
        ("last", end - _TICK),
        ("end", end),
    ):
        world.deliveries.add(delivery(id_, created_at=created_at))

    listed = world.deliveries.list_created_between(T1, U1, CREATED, end)

    assert [d.id for d in listed] == ["B", "b", "last"]


def test_apagar_leva_cliente_e_observacao_ate_o_instante(world: World) -> None:
    """L-DE4 — todo estado e restaurante; o resto da entrega fica e a versão sobe."""
    world.couriers.add(courier())
    en_route = delivery("old").dispatch(courier(), LEFT)
    world.deliveries.add(en_route)
    world.deliveries.add(delivery("other-tenant", tenant=T2))
    world.deliveries.add(delivery("new", created_at=CREATED + _TICK))

    assert _erase(world, CREATED) == len(("old", "other-tenant"))

    assert _same(
        _stored(world, "old"),
        dataclasses.replace(en_route, customer=None, note=None, version=en_route.version + 1),
    )
    other = world.deliveries.find_by_id(T2, U1, DeliveryId("other-tenant"))
    assert other is not None
    assert (other.customer, other.note) == (None, None)
    assert _same(_stored(world, "new"), delivery("new", created_at=CREATED + _TICK))


def test_apagar_de_novo_nao_muda_nada(world: World) -> None:
    """L-DE4."""
    world.deliveries.add(delivery())
    _erase(world, CREATED)
    erased = _stored(world)

    assert _erase(world, CREATED) == 0
    assert _same(_stored(world), erased)


def test_quem_leu_antes_de_apagar_nao_regrava_o_cliente(world: World) -> None:
    """L-DE4 com L-DE2 — a versão subiu, então a mudança lida antes é recusada."""
    world.deliveries.add(delivery())
    stale = delivery().fail(NotDeliveredReason.OTHER, ENDED)
    _erase(world, CREATED)

    with pytest.raises(DeliveryVersionConflictError):
        world.deliveries.update(stale)

    assert _stored(world).customer is None


def _erase(world: World, until: datetime) -> int:
    return world.deliveries.erase_customer_data(until)


def test_o_que_ficou_aberto_antes_do_instante_as_mais_recentes_e_o_total(world: World) -> None:
    """L-DE6."""
    world.couriers.add(courier())
    for id_, created_at in (
        ("oldest", CREATED - 2 * _TICK),
        ("b", CREATED - _TICK),
        ("B", CREATED - _TICK),
        ("now", CREATED),
    ):
        world.deliveries.add(delivery(id_, created_at=created_at))
    world.deliveries.add(
        delivery("route", created_at=CREATED - 3 * _TICK).dispatch(courier(), LEFT)
    )
    world.deliveries.add(
        delivery("closed", created_at=CREATED - _TICK).fail(NotDeliveredReason.OTHER, ENDED)
    )
    world.deliveries.add(delivery("x1", unit=U2, created_at=CREATED - _TICK))
    world.deliveries.add(delivery("x2", tenant=T2, created_at=CREATED - _TICK))

    def listed(before: datetime, limit: int) -> tuple[list[str], int]:
        found, total = world.deliveries.list_open_created_before(T1, U1, before, limit)
        return [d.id for d in found], total

    assert listed(CREATED, 9) == (["route", "oldest", "B", "b"], 4)
    assert listed(CREATED, 3) == (["oldest", "B", "b"], 4)
    assert listed(CREATED - 3 * _TICK, 9) == ([], 0)
