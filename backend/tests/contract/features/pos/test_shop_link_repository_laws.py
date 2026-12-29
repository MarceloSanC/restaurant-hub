"""As leis L-SL1 a L-SL5, contra o fake e o Postgres."""

from collections.abc import Iterator
from datetime import timedelta

import pytest
from sqlalchemy import Engine

from restaurant_hub.features.pos.adapters.out.postgres.shop_link_repository import (
    PostgresShopLinkRepository,
)
from restaurant_hub.features.pos.application.errors import ShopAlreadyLinkedError
from restaurant_hub.features.pos.application.ports.out.shop_link_repository import (
    LinkedUnit,
    ShopLink,
    ShopLinkRepository,
)
from restaurant_hub.features.pos.domain.value_objects.identifiers import UnitId
from tests.conftest import truncar_tudo
from tests.contract.features.pos.support import NOW, T1, T2, U1, U2
from tests.fakes.features.pos.in_memory_shop_link_repository import InMemoryShopLinkRepository

pytestmark = pytest.mark.contract


@pytest.fixture(params=("fake", "postgres"))
def links(request: pytest.FixtureRequest) -> Iterator[ShopLinkRepository]:
    if request.param == "fake":
        yield InMemoryShopLinkRepository()
        return
    engine: Engine = request.getfixturevalue("engine")
    truncar_tudo(engine)
    yield PostgresShopLinkRepository(engine)


def _link(unit: UnitId, shop: str, by: str = "ana") -> ShopLink:
    return ShopLink(unit, shop, f"Loja {shop}", by, NOW)


def test_l_sl1_ligar_de_novo_troca_a_loja_da_unidade(links: ShopLinkRepository) -> None:
    assert links.find_link(T1, U1) is None
    links.save(T1, _link(U1, "a"))
    again = ShopLink(U1, "b", "Loja Nova", "bia", NOW + timedelta(hours=1))
    links.save(T1, again)

    assert links.find_link(T1, U1) == again
    assert links.list_links(T1) == (again,)
    # A loja que a unidade largou fica livre, e gravar a mesma ligação não é conflito.
    links.save(T1, _link(U2, "a"))
    links.save(T1, _link(U2, "a"))


def test_l_sl2_a_loja_de_outra_unidade_e_recusada_e_nada_muda(links: ShopLinkRepository) -> None:
    links.save(T1, _link(U1, "a"))
    links.save(T1, _link(U2, "b"))

    with pytest.raises(ShopAlreadyLinkedError):
        links.save(T1, _link(U2, "a"))

    assert links.list_links(T1) == (_link(U1, "a"), _link(U2, "b"))


def test_l_sl3_outro_restaurante_nao_ve_nem_apaga(links: ShopLinkRepository) -> None:
    links.save(T1, _link(U1, "a"))
    assert (links.find_link(T2, U1), links.list_links(T2)) == (None, ())
    links.save(T2, _link(U1, "a", by="caio"))

    links.delete(T1, U2)
    links.delete(T1, U1)
    links.delete(T1, U1)

    assert links.list_links(T1) == ()
    assert links.find_link(T2, U1) == _link(U1, "a", by="caio")


def test_l_sl4_a_lista_vem_por_codepoint_da_unidade(links: ShopLinkRepository) -> None:
    units = [UnitId(raw) for raw in ("b", "B", "é", "a", "1")]
    for unit in units:
        links.save(T1, _link(unit, f"loja-{unit}"))

    assert [link.unit_id for link in links.list_links(T1)] == ["1", "B", "a", "b", "é"]


def test_l_sl5_as_unidades_ligadas_de_todos_os_restaurantes(links: ShopLinkRepository) -> None:
    assert links.list_linked_units() == ()
    for tenant, unit in ((T2, U1), (T1, U2), (T1, UnitId("B"))):
        links.save(tenant, _link(unit, f"loja-{unit}"))

    assert links.list_linked_units() == (
        LinkedUnit(T1, UnitId("B")),
        LinkedUnit(T1, U2),
        LinkedUnit(T2, U1),
    )
