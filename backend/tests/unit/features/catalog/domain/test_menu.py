"""O preço, o item de cardápio e a regra do que aparece no cardápio de uma unidade."""

import dataclasses
from decimal import Decimal
from typing import Any

import pytest

from restaurant_hub.features.catalog.domain.entities.menu_item import (
    MAX_MENU_DESCRIPTION_LENGTH,
    MAX_MENU_POSITION,
    MenuItem,
)
from restaurant_hub.features.catalog.domain.entities.product import Product
from restaurant_hub.features.catalog.domain.exceptions.errors import (
    InvalidIdentifierError,
    InvalidMenuDescriptionError,
    InvalidMenuItemVersionError,
    InvalidMenuPositionError,
    InvalidPriceError,
)
from restaurant_hub.features.catalog.domain.services.menu import (
    MenuGroup,
    MenuLine,
    OfferedProduct,
    build_menu,
)
from restaurant_hub.features.catalog.domain.value_objects.identifiers import ProductId, TenantId
from restaurant_hub.features.catalog.domain.value_objects.pos_code import PosCode
from restaurant_hub.features.catalog.domain.value_objects.price import MAX_PRICE, Price

pytestmark = pytest.mark.unit

_T1 = TenantId("t1")
_DEZ = Price(Decimal(10))


# --- preço -----------------------------------------------------------------


@pytest.mark.parametrize(
    ("digitado", "escrito"),
    [
        ("0", "0.00"),
        ("-0", "0.00"),
        ("0.01", "0.01"),
        ("12.5", "12.50"),
        ("12.500", "12.50"),
        ("99999.99", "99999.99"),
    ],
)
def test_o_preco_e_exato_e_escrito_com_duas_casas(digitado: str, escrito: str) -> None:
    assert str(Price(Decimal(digitado)).amount) == escrito


@pytest.mark.parametrize(
    ("digitado", "motivo"),
    [
        ("-0.01", "negativo"),
        ("0.001", "2 casas"),
        ("12.505", "2 casas"),
        ("100000", "máximo"),
        ("1E+500", "máximo"),
        ("NaN", "não é um número"),
        ("Infinity", "não é um número"),
        ("-Infinity", "não é um número"),
    ],
)
def test_preco_invalido_e_recusado_e_nunca_arredondado(digitado: str, motivo: str) -> None:
    with pytest.raises(InvalidPriceError, match=motivo):
        Price(Decimal(digitado))


def test_o_teto_do_preco_e_aceito() -> None:
    assert Price(MAX_PRICE).amount == MAX_PRICE


# --- item ------------------------------------------------------------------


def _item(product_id: str = "p1", **campos: object) -> MenuItem:
    base = MenuItem(product_id=ProductId(product_id), tenant_id=_T1, price=_DEZ, on_menu=True)
    return dataclasses.replace(base, **campos)  # type: ignore[arg-type]


def test_o_item_nunca_gravado_esta_fora_do_cardapio_e_sem_preco() -> None:
    item = MenuItem(product_id=ProductId("p1"), tenant_id=_T1)
    assert (item.price, item.description, item.position, item.on_menu, item.version) == (
        None,
        None,
        0,
        False,
        0,
    )


def test_editar_substitui_tudo_e_sobe_a_versao() -> None:
    original = _item(description="Com pirão", position=3, version=4)
    editado = original.edit(price=None, description=None, position=0, on_menu=False)
    assert (editado.product_id, editado.tenant_id) == ("p1", "t1")
    assert (editado.price, editado.description, editado.position, editado.on_menu) == (
        None,
        None,
        0,
        False,
    )
    assert (original.version, editado.version) == (4, 5)


@pytest.mark.parametrize(
    ("campos", "erro"),
    [
        ({"product_id": " "}, InvalidIdentifierError),
        ({"tenant_id": ""}, InvalidIdentifierError),
        ({"description": ""}, InvalidMenuDescriptionError),
        ({"description": "a\x00"}, InvalidMenuDescriptionError),
        (
            {"description": "x" * (MAX_MENU_DESCRIPTION_LENGTH + 1)},
            InvalidMenuDescriptionError,
        ),
        ({"position": -1}, InvalidMenuPositionError),
        ({"position": MAX_MENU_POSITION + 1}, InvalidMenuPositionError),
        ({"version": -1}, InvalidMenuItemVersionError),
    ],
)
def test_item_invalido_e_recusado(campos: dict[str, Any], erro: type[Exception]) -> None:
    with pytest.raises(erro):
        _item(**campos)


def test_os_limites_do_item_sao_aceitos() -> None:
    item = _item(description="x" * MAX_MENU_DESCRIPTION_LENGTH, position=MAX_MENU_POSITION)
    assert item.position == MAX_MENU_POSITION


def test_o_item_e_igual_pelo_produto_e_pelo_restaurante() -> None:
    assert _item() == _item(version=3)
    assert len({_item(), _item(version=3)}) == 1
    assert _item() != _item("p2")
    assert _item() != _item(tenant_id=TenantId("t2"))
    assert _item() != "p1"


# --- cardápio --------------------------------------------------------------


def _linha(
    id: str,
    name: str = "Moqueca",
    *,
    group: str | None = None,
    active: bool = True,
    sold_out: bool = False,
    **item: object,
) -> MenuLine:
    produto = Product(ProductId(id), _T1, name, group, PosCode(f"cod-{id}"), active)
    return MenuLine(produto, _item(id, **item), sold_out)


def _forma(grupos: tuple[MenuGroup, ...]) -> list[tuple[str | None, list[str]]]:
    return [(g.name, [str(p.product_id) for p in g.products]) for g in grupos]


def test_so_aparece_o_ativo_no_cardapio_e_com_preco() -> None:
    linhas = [
        _linha("ok"),
        _linha("gratis", "Água", price=Price(Decimal(0))),
        _linha("inativo", active=False),
        _linha("fora", on_menu=False),
        _linha("sem-preco", price=None),
    ]
    # "Moqueca" antes de "Água": a ordem é por ponto de código (ADR 3.3.0003).
    assert _forma(build_menu(linhas)) == [(None, ["ok", "gratis"])]


def test_o_esgotado_aparece_marcado() -> None:
    grupos = build_menu([_linha("p1", sold_out=True, description="Com pirão")])
    assert grupos == (
        MenuGroup(
            None,
            (OfferedProduct(ProductId("p1"), "Moqueca", "Com pirão", _DEZ, sold_out=True),),
        ),
    )


def test_a_ordem_e_a_definida_com_empate_por_nome_e_depois_por_id() -> None:
    linhas = [
        _linha("p4", "A", position=2),
        _linha("p3", "B", position=1),
        _linha("p2", "A", position=1),
        _linha("p1", "B", position=1),
        _linha("p5", "Z", position=0),
    ]
    assert _forma(build_menu(linhas)) == [(None, ["p5", "p2", "p1", "p3", "p4"])]


def test_o_grupo_sai_inteiro_na_ordem_do_seu_primeiro_produto() -> None:
    linhas = [
        _linha("suco", "Suco", group="Bebidas", position=2),
        _linha("cafe", "Café", group="Bebidas", position=9),
        _linha("moqueca", group="Pratos", position=1),
        _linha("peixada", "Peixada", group="Pratos", position=5),
        _linha("couvert", "Couvert", position=3),
    ]
    assert _forma(build_menu(linhas)) == [
        ("Pratos", ["moqueca", "peixada"]),
        ("Bebidas", ["suco", "cafe"]),
        (None, ["couvert"]),
    ]


def test_grupo_sem_produto_a_venda_nao_aparece_nem_ordena() -> None:
    linhas = [
        _linha("a", group="Bebidas", position=0, on_menu=False),
        _linha("b", group="Pratos", position=1),
        _linha("c", group="Bebidas", position=2),
        _linha("d", group="Vinhos", active=False),
    ]
    assert _forma(build_menu(linhas)) == [("Pratos", ["b"]), ("Bebidas", ["c"])]
    assert build_menu([]) == ()


def test_o_que_o_cardapio_mostra_nao_tem_dado_interno() -> None:
    """A fachada pública sai daqui: campo novo é decisão, não descuido."""
    assert {f.name for f in dataclasses.fields(OfferedProduct)} == {
        "product_id",
        "name",
        "description",
        "price",
        "sold_out",
    }
