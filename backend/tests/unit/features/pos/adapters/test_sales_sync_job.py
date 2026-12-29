"""O trabalho de `sync-sales`: uma parte por unidade, cada uma com o ator do seu restaurante."""

import pytest

from restaurant_hub.features.pos.adapters.inbound.cli.sales_sync_job import SalesSyncJob
from restaurant_hub.features.pos.application.errors import SalesFeedUnavailableError
from restaurant_hub.features.pos.application.ports.out.access_guard import (
    PERMISSION_MANAGE_SALES,
)
from restaurant_hub.features.pos.application.ports.out.shop_link_repository import ShopLink
from tests.contract.features.pos.support import NOW, T1, T2, U1, U2, sales_day, sold
from tests.unit.features.pos.application.support import KEYS, World

pytestmark = pytest.mark.unit


@pytest.fixture
def world() -> World:
    """`t1` com a unidade ligada, e `t2` com outra."""
    world = World()
    world.credentials.save(T2, KEYS, saved_by="caio", saved_at=NOW)
    world.links.save(T2, ShopLink(U2, "loja-2", "Praia", "caio", NOW))
    world.guard.grant(PERMISSION_MANAGE_SALES, tenant_id=T2, unit_id=U2)
    world.timezones.zones[T2, U2] = "America/Sao_Paulo"
    return world


def _job(world: World, issued: list[str]) -> SalesSyncJob:
    def issue(tenant_id: str) -> object:
        issued.append(tenant_id)
        return world.guard.issue(f"sistema-{tenant_id}", tenant_id)

    use_cases = world.use_cases()
    return SalesSyncJob(use_cases["list_linked_units"], use_cases["sync_recent_sales"], issue)


def test_uma_parte_por_unidade_com_o_ator_do_restaurante_dela(world: World) -> None:
    issued: list[str] = []
    world.sales.replace_days(T1, U1, [sales_day(NOW.date().replace(day=27), sold("1"))])

    done = [(name, work()) for name, work in _job(world, issued).parts()]

    assert done == [
        ("restaurante t1, unidade u1", "6 dia(s) gravado(s), 1 mantido(s) do arquivo"),
        ("restaurante t2, unidade u2", "7 dia(s) gravado(s), 0 mantido(s) do arquivo"),
    ]
    assert issued == ["t1", "t2"]
    assert {(tenant, unit) for tenant, unit, _ in world.sales.stored} == {(T1, U1), (T2, U2)}


def test_a_unidade_que_perdeu_a_chave_nao_e_falha(world: World) -> None:
    parts = dict(_job(world, []).parts())
    world.credentials.delete(T1)
    world.links.delete(T2, U2)

    assert {work() for work in parts.values()} == {"sem ligação com o PDV, nada a buscar"}


def test_a_falha_do_pdv_sobe_para_o_comando(world: World) -> None:
    world.feed.failure = SalesFeedUnavailableError("fora do ar")

    for _, work in _job(world, []).parts():
        with pytest.raises(SalesFeedUnavailableError):
            work()
