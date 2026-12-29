"""`GetHubOverviewUseCase`: quem entra na conta, o que se lê de cada unidade e o período aceito."""

from datetime import timedelta

import pytest

from restaurant_hub.features.hub.domain.exceptions.errors import InvalidHubPeriodError
from restaurant_hub.features.hub.domain.value_objects.identifiers import (
    TenantId,
    UnitId,
)
from tests.fakes.features.hub.in_memory_access_guard import (
    FakeAuthorizationRejected,
)
from tests.unit.features.hub.application.support import CENTRO, DAY, MANAUS, NOW, T1, World

pytestmark = pytest.mark.unit


@pytest.fixture
def world() -> World:
    return World()


def test_a_unidade_geral_traz_uma_entrada_por_unidade_sem_misturar(world: World) -> None:
    result = world.run()

    assert (result.first_day, result.last_day) == (DAY, DAY)
    assert [entry.unit for entry in result.units] == [MANAUS, CENTRO]
    manaus, centro = result.units
    assert (centro.has_clock, centro.covered_until, centro.last_synced_at) == (
        True,
        NOW,
        NOW + timedelta(minutes=1),
    )
    assert (centro.panel.coverage[0].demanded_slots, centro.panel.coverage[0].filled_slots) == (
        2,
        1,
    )
    assert centro.panel.hours[0].worked_minutes == 425  # noqa: PLR2004
    # A que ninguém escalou nem sincronizou entra como desconhecida, e não some nem vira zero.
    assert (manaus.has_clock, manaus.covered_until, manaus.last_synced_at) == (False, None, None)
    assert manaus.panel.days_without_schedule == 1
    assert manaus.panel.coverage[0].demanded_slots is None


def test_o_gerente_soma_so_o_que_enxerga_e_a_unidade_pedida_vem_sozinha(world: World) -> None:
    assert [e.unit for e in world.run(world.manager).units] == [CENTRO]
    assert [e.unit for e in world.run(unit_id=MANAUS.unit_id).units] == [MANAUS]


def test_o_ponto_e_lido_com_o_ator_do_pedido(world: World) -> None:
    world.run(world.manager)

    assert world.attendance.actors == [world.manager]


@pytest.mark.parametrize("unit_id", ["u2", "de-outro-restaurante"])
def test_unidade_que_nao_se_enxerga_e_negada_antes_de_qualquer_leitura(
    world: World, unit_id: str
) -> None:
    with pytest.raises(FakeAuthorizationRejected):
        world.run(world.manager, UnitId(unit_id))

    assert world.reads() == []
    assert world.guard.calls == [f"authorize(view_hub, {unit_id})"]


def test_a_autorizacao_vem_antes_do_periodo(world: World) -> None:
    """Quem não pode não descobre nem que o período está errado."""
    with pytest.raises(FakeAuthorizationRejected):
        world.run(world.manager, MANAUS.unit_id, DAY, DAY - timedelta(1))


def test_restaurante_sem_unidade_responde_vazio_para_quem_o_alcanca_inteiro(world: World) -> None:
    owner = world.guard.issue("dona-nova", TenantId("t2"), whole_tenant=True)
    loose = world.guard.issue("gerente-sem-unidade", T1)

    assert world.run(owner).units == ()
    with pytest.raises(FakeAuthorizationRejected):
        world.run(loose)


def test_cada_unidade_da_geral_e_autorizada_e_uma_negada_nega_o_pedido(world: World) -> None:
    """Tirá-la em silêncio faria a soma de parte passar pela soma de tudo."""
    world.run()
    calls = list(world.guard.calls)
    world.guard.show(world.manager, MANAUS)  # enxerga, sem a permissão nela
    read_before = world.reads()

    with pytest.raises(FakeAuthorizationRejected):
        world.run(world.manager)

    assert calls == ["visible_units", "authorize(view_hub, u2)", "authorize(view_hub, u1)"]
    assert world.reads() == read_before


def test_periodo_invalido_nao_le_nada(world: World) -> None:
    with pytest.raises(InvalidHubPeriodError):
        world.run(first=DAY, last=DAY - timedelta(1))

    assert world.reads() == []


def test_o_periodo_inteiro_chega_ao_painel(world: World) -> None:
    result = world.run(last=DAY + timedelta(6))

    assert len(result.units[0].panel.coverage) == 7  # noqa: PLR2004
