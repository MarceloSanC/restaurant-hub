"""As leis da `CatalogReadFacade` que os outros BCs consomem, sobre o fake e sobre o Postgres.

O consumidor do cardápio serve o **cliente final** sem login (Stage 11.4): o que ele não deve
ver não sai da fachada. As leituras de produto (Stage 9.1) seguem como eram.
"""

import dataclasses
from decimal import Decimal

import pytest

from restaurant_hub.features.catalog.application.facade import (
    CatalogMenuGroup,
    CatalogMenuProduct,
    CatalogProduct,
    CatalogReadFacade,
)
from restaurant_hub.features.catalog.domain.entities.menu_item import MenuItem
from restaurant_hub.features.catalog.domain.entities.product import Product
from restaurant_hub.features.catalog.domain.value_objects.identifiers import (
    ProductId,
    TenantId,
    UnitId,
)
from restaurant_hub.features.catalog.domain.value_objects.pos_code import PosCode
from restaurant_hub.features.catalog.domain.value_objects.price import Price
from tests.contract.features.catalog.conftest import Cardapio

pytestmark = pytest.mark.contract

T1, T2 = TenantId("t1"), TenantId("t2")
_CODIGO = "PDV-SECRETO"


def _por(  # noqa: PLR0913 — um parâmetro por dado que muda o que aparece
    cardapio: Cardapio,
    id: str,
    *,
    tenant: TenantId = T1,
    group: str | None = None,
    active: bool = True,
    on_menu: bool = True,
    preco: str | None = "10",
    position: int = 0,
) -> None:
    codigo = PosCode(f"{_CODIGO}-{id}")
    cardapio.products.add(Product(ProductId(id), tenant, f"N {id}", group, codigo, active))
    price = Price(Decimal(preco)) if preco is not None else None
    cardapio.menu.save(
        MenuItem(ProductId(id), tenant, price, f"D {id}", position, on_menu, version=1)
    )


@pytest.fixture
def fachada(cardapio_vazio: Cardapio) -> CatalogReadFacade:
    _por(cardapio_vazio, "moqueca", group="Pratos", preco="89.9", position=2)
    _por(cardapio_vazio, "suco", group="Bebidas", preco="0", position=1)
    _por(cardapio_vazio, "peixada", group="Pratos", position=3)
    _por(cardapio_vazio, "inativo", active=False)
    _por(cardapio_vazio, "fora", on_menu=False)
    _por(cardapio_vazio, "sem-preco", preco=None)
    _por(cardapio_vazio, "alheio", tenant=T2)
    cardapio_vazio.products.add(Product(ProductId("sem-item"), T1, "Sem item"))
    cardapio_vazio.menu.set_sold_out(T1, UnitId("u1"), ProductId("moqueca"), sold_out=True)
    return CatalogReadFacade(cardapio_vazio.products, cardapio_vazio.menu)


def test_o_cardapio_e_so_o_que_esta_a_venda_agrupado_e_ordenado(
    fachada: CatalogReadFacade,
) -> None:
    assert fachada.read_unit_menu("t1", "u1") == (
        CatalogMenuGroup(
            "Bebidas",
            (CatalogMenuProduct("suco", "N suco", "D suco", Decimal("0.00"), sold_out=False),),
        ),
        CatalogMenuGroup(
            "Pratos",
            (
                CatalogMenuProduct(
                    "moqueca", "N moqueca", "D moqueca", Decimal("89.90"), sold_out=True
                ),
                CatalogMenuProduct(
                    "peixada", "N peixada", "D peixada", Decimal("10.00"), sold_out=False
                ),
            ),
        ),
    )


def test_o_esgotado_de_uma_unidade_nao_aparece_na_outra(fachada: CatalogReadFacade) -> None:
    grupos = fachada.read_unit_menu("t1", "u2")
    assert [p.product_id for g in grupos for p in g.products] == ["suco", "moqueca", "peixada"]
    assert not any(p.sold_out for g in grupos for p in g.products)


def test_o_cardapio_nao_cruza_restaurante(fachada: CatalogReadFacade) -> None:
    (grupo,) = fachada.read_unit_menu("t2", "u1")
    assert [(p.product_id, p.sold_out) for p in grupo.products] == [("alheio", False)]
    assert fachada.read_unit_menu("t3", "u1") == ()


def test_o_cliente_nao_ve_dado_interno(fachada: CatalogReadFacade) -> None:
    """Nem no valor nem na forma: campo novo no cardápio público é decisão, não descuido."""
    texto = repr(fachada.read_unit_menu("t1", "u1"))
    for proibido in (_CODIGO, "inativo", "fora", "sem-preco", "sem-item", "t1"):
        assert proibido not in texto
    assert {f.name for f in dataclasses.fields(CatalogMenuProduct)} == {
        "product_id",
        "name",
        "description",
        "price",
        "sold_out",
    }
    assert {f.name for f in dataclasses.fields(CatalogMenuGroup)} == {"name", "products"}


def test_as_leituras_de_produto_seguem_trazendo_o_codigo_e_o_desativado(
    fachada: CatalogReadFacade,
) -> None:
    """O que a Stage 9.1 prometeu à ficha técnica e à baixa pela venda."""
    inativo = CatalogProduct("inativo", "N inativo", active=False, pos_code=f"{_CODIGO}-inativo")
    sem_item = CatalogProduct("sem-item", "Sem item", active=True, pos_code=None)
    pedidos = frozenset({"inativo", "sem-item", "alheio", "nao-existe"})
    assert fachada.list_products("t1", pedidos) == (inativo, sem_item)
    codigos = frozenset({f"{_CODIGO}-inativo", f"{_CODIGO}-alheio", "", "x" * 500})
    assert fachada.list_products_by_pos_codes("t1", codigos) == (inativo,)
