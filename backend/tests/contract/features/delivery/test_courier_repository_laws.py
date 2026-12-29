"""As leis de `CourierRepository` (L-CO1 a L-CO4), contra o fake e contra o Postgres."""

import dataclasses

import pytest

from restaurant_hub.features.delivery.application.errors import (
    CourierNotFoundError,
    CourierVersionConflictError,
)
from restaurant_hub.features.delivery.domain.entities.courier import Courier
from restaurant_hub.features.delivery.domain.value_objects.identifiers import CourierId
from restaurant_hub.features.delivery.domain.value_objects.phone import Phone
from tests.contract.features.delivery.conftest import World
from tests.unit.features.delivery.domain.support import T1, T2, U1, U2, courier

pytestmark = pytest.mark.contract


def _edited(original: Courier) -> Courier:
    return original.edit(name="Beto", phone=Phone("11 90000-1111"), active=False)


def test_le_de_volta_o_que_gravou(world: World) -> None:
    world.couriers.add(courier())

    found = world.couriers.find_by_id(T1, U1, CourierId("c1"))

    assert found is not None
    assert dataclasses.asdict(found) == dataclasses.asdict(courier())


def test_a_chave_do_envio_grava_uma_vez_e_devolve_como_esta_agora(world: World) -> None:
    """L-CO4."""
    assert world.couriers.add(courier(), "k1").id == "c1"
    world.couriers.update(_edited(courier()))

    repeated = world.couriers.add(courier("c2", name="Rui"), "k1")

    assert (repeated.id, repeated.name, repeated.version) == ("c1", "Beto", 2)
    assert world.couriers.find_by_id(T1, U1, CourierId("c2")) is None


def test_a_chave_e_da_unidade_e_sem_chave_sempre_grava(world: World) -> None:
    """L-CO4."""
    world.couriers.add(courier(), "k1")

    for other, key in (
        (courier("c2", unit=U2), "k1"),
        (courier("c3", tenant=T2), "k1"),
        (courier("c4"), "k2"),
        (courier("c5"), None),
        (courier("c6"), None),
    ):
        assert world.couriers.add(other, key).id == other.id
        assert world.couriers.find_by_id(other.tenant_id, other.unit_id, other.id) is not None


def test_o_entregador_so_existe_na_unidade_dele(world: World) -> None:
    """L-CO1."""
    world.couriers.add(courier())

    for tenant, unit in ((T1, U2), (T2, U1)):
        assert world.couriers.find_by_id(tenant, unit, CourierId("c1")) is None
        assert world.couriers.list_by_unit(tenant, unit, include_inactive=True) == ()
        with pytest.raises(CourierNotFoundError):
            world.couriers.update(_edited(courier(tenant=tenant, unit=unit)))
    unchanged = world.couriers.find_by_id(T1, U1, CourierId("c1"))
    assert unchanged is not None
    assert unchanged.name == "João"


def test_a_edicao_grava_sobre_a_versao_anterior(world: World) -> None:
    """L-CO2 — e só a linha dela."""
    world.couriers.add(courier())
    world.couriers.add(courier("c2", name="Rui"))
    edited = _edited(courier())

    world.couriers.update(edited)

    found = world.couriers.find_by_id(T1, U1, CourierId("c1"))
    assert found is not None
    assert dataclasses.asdict(found) == dataclasses.asdict(edited)
    other = world.couriers.find_by_id(T1, U1, CourierId("c2"))
    assert other is not None
    assert (other.name, other.version) == ("Rui", 1)


def test_a_segunda_edicao_sobre_a_mesma_versao_e_recusada(world: World) -> None:
    """L-CO2."""
    world.couriers.add(courier())
    world.couriers.update(_edited(courier()))

    with pytest.raises(CourierVersionConflictError):
        world.couriers.update(
            courier().edit(name="Outro", phone=Phone("11 90000-2222"), active=True)
        )

    found = world.couriers.find_by_id(T1, U1, CourierId("c1"))
    assert found is not None
    assert (found.name, found.version) == ("Beto", 2)


def test_a_lista_vem_por_nome_em_codepoint_e_id(world: World) -> None:
    """L-CO3 — `Zeca` antes de `ana`, e `Ágata` depois das duas: a colação é `C`."""
    for id_, name in (("c4", "Ágata"), ("c3", "ana"), ("c2", "Zeca"), ("c1", "Zeca")):
        world.couriers.add(courier(id_, name=name))
    world.couriers.add(courier("c0", name="Bia", active=False))

    active = world.couriers.list_by_unit(T1, U1, include_inactive=False)
    everyone = world.couriers.list_by_unit(T1, U1, include_inactive=True)

    assert [c.id for c in active] == ["c1", "c2", "c3", "c4"]
    assert [c.id for c in everyone] == ["c0", "c1", "c2", "c3", "c4"]
