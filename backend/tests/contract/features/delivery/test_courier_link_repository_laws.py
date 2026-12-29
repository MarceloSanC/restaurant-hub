"""As leis de `CourierLinkRepository` (L-CL1 a L-CL3), contra o fake e contra o Postgres."""

import dataclasses

import pytest

from restaurant_hub.features.delivery.domain.entities.courier_link import CourierLink
from restaurant_hub.features.delivery.domain.value_objects.identifiers import (
    CourierId,
    RunId,
    TenantId,
    UnitId,
)
from tests.contract.features.delivery.conftest import World
from tests.unit.features.delivery.domain.support import (
    CREATED,
    ENDED,
    T1,
    T2,
    U1,
    U2,
    courier,
    delivery,
    run,
)

pytestmark = pytest.mark.contract

_R1, _R2 = RunId("r1"), RunId("r2")
_A, _B, _C = "a" * 64, "b" * 64, "c" * 64


@pytest.fixture(autouse=True)
def seeded(world: World) -> None:
    """Uma saída em cada um de dois restaurantes."""
    world.couriers.add(courier())
    world.couriers.add(courier("c2", tenant=T2))
    world.deliveries.add(delivery("d1"))
    world.deliveries.add(delivery("d2", tenant=T2))
    world.runs.add(run("d1"), [delivery("d1").include_in_run()])
    world.runs.add(
        run("d2", id_="r2", by=courier("c2", tenant=T2)),
        [delivery("d2", tenant=T2).include_in_run()],
    )


def _link(world: World, fingerprint: str) -> CourierLink:
    found = world.runs.find_by_id(T1, U1, _R1)
    assert found is not None
    return CourierLink.issue(found, fingerprint, CREATED)


def _other(world: World) -> CourierLink:
    found = world.runs.find_by_id(T2, U1, _R2)
    assert found is not None
    return CourierLink.issue(found, _C, CREATED)


def test_o_link_volta_como_foi_gravado(world: World) -> None:
    link = _link(world, _A)
    world.links.save(link)

    assert world.links.find_by_run(T1, U1, _R1) == link
    assert world.links.find_by_fingerprint(_A) == link


def test_o_novo_toma_o_lugar_do_anterior_e_so_dele(world: World) -> None:
    """L-CL1."""
    world.links.save(_link(world, _A))
    world.links.save(_other(world))
    swapped = dataclasses.replace(_link(world, _B), courier_id=CourierId("c9"), issued_at=ENDED)

    world.links.save(swapped)

    assert world.links.find_by_fingerprint(_A) is None
    assert world.links.find_by_fingerprint(_B) == swapped
    assert world.links.find_by_run(T1, U1, _R1) == swapped
    assert world.links.find_by_fingerprint(_C) == _other(world)


@pytest.mark.parametrize(("tenant", "unit"), [(T2, U1), (T1, U2)])
def test_ler_e_apagar_pela_saida_e_da_unidade(world: World, tenant: TenantId, unit: UnitId) -> None:
    """L-CL2."""
    link = _link(world, _A)
    world.links.save(link)

    assert world.links.find_by_run(tenant, unit, _R1) is None
    world.links.delete(tenant, unit, _R1)
    assert world.links.find_by_run(T1, U1, _R1) == link


def test_apagado_o_link_nao_e_mais_achado_e_apagar_de_novo_nao_falha(world: World) -> None:
    """L-CL2."""
    world.links.save(_link(world, _A))
    world.links.save(_other(world))

    for _ in range(2):
        world.links.delete(T1, U1, _R1)

    assert world.links.find_by_run(T1, U1, _R1) is None
    assert world.links.find_by_fingerprint(_A) is None
    assert world.links.find_by_run(T2, U1, _R2) == _other(world)


def test_a_impressao_digital_diz_de_que_restaurante_e(world: World) -> None:
    """L-CL3."""
    world.links.save(_link(world, _A))
    world.links.save(_other(world))

    found = [world.links.find_by_fingerprint(digest) for digest in (_A, _C, _B)]

    assert [None if x is None else (x.tenant_id, x.run_id) for x in found] == [
        (T1, _R1),
        (T2, _R2),
        None,
    ]
