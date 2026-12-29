"""As leis L-MN1…L-MN5 do `MenuRepository`, contra o fake e contra o Postgres."""

from decimal import Decimal

import pytest

from restaurant_hub.features.catalog.adapters.out.postgres.menu_repository import (
    PostgresMenuRepository,
)
from restaurant_hub.features.catalog.application.errors import (
    MenuItemVersionConflictError,
    ProductNotFoundError,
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
from tests.contract.features.catalog.conftest import PRODUCT_IMPLEMENTATIONS, Cardapio
from tests.fakes.features.catalog.in_memory_menu_repository import InMemoryMenuRepository

pytestmark = pytest.mark.contract

T1, T2 = TenantId("t1"), TenantId("t2")
U1, U2 = UnitId("u1"), UnitId("u2")
P1, P2 = ProductId("p1"), ProductId("p2")


def _item(
    product_id: ProductId = P1, *, tenant: TenantId = T1, preco: str = "10", version: int = 1
) -> MenuItem:
    return MenuItem(
        product_id, tenant, Price(Decimal(preco)), "Com pirão\n", 7, on_menu=True, version=version
    )


def _campos(item: MenuItem | None) -> tuple[object, ...]:
    """Todos os campos: a igualdade da entidade é só pelo endereço."""
    assert item is not None
    return (
        item.product_id,
        item.tenant_id,
        str(item.price.amount) if item.price is not None else None,
        item.description,
        item.position,
        item.on_menu,
        item.version,
    )


def _esgotados(cardapio: Cardapio, tenant: TenantId, unit: UnitId) -> set[str]:
    return {ln.product.id for ln in cardapio.menu.list_lines(tenant, unit) if ln.sold_out}


@pytest.fixture
def cardapio(cardapio_vazio: Cardapio) -> Cardapio:
    """`p1` e `p2` de t1 e `x1` de t2, sem nenhum dado de cardápio."""
    for id, tenant in ((P1, T1), (P2, T1), (ProductId("x1"), T2)):
        cardapio_vazio.products.add(Product(id, tenant, f"Produto {id}"))
    return cardapio_vazio


def test_a_fixture_nao_troca_uma_pela_outra(
    cardapio: Cardapio, request: pytest.FixtureRequest
) -> None:
    esperado = {"fake": InMemoryMenuRepository, "postgres": PostgresMenuRepository}
    parametro = next(p for p in PRODUCT_IMPLEMENTATIONS if f"[{p}]" in request.node.name)
    assert type(cardapio.menu) is esperado[parametro]


# --- L-MN1 -----------------------------------------------------------------


def test_l_mn1_nenhuma_leitura_cruza_restaurante(cardapio: Cardapio) -> None:
    cardapio.menu.save(_item())
    cardapio.menu.set_sold_out(T1, U1, P1, sold_out=True)
    assert cardapio.menu.find_item(T2, P1) is None
    assert cardapio.menu.list_items(T2, frozenset({P1})) == ()
    assert cardapio.menu.list_lines(T2, U1) == ()


@pytest.mark.parametrize("alvo", [ProductId("x1"), ProductId("nao-existe")])
def test_l_mn1_gravar_sobre_produto_que_nao_e_do_tenant_e_recusado(
    cardapio: Cardapio, alvo: ProductId
) -> None:
    with pytest.raises(ProductNotFoundError, match=alvo):
        cardapio.menu.save(_item(alvo))
    with pytest.raises(ProductNotFoundError, match=alvo):
        cardapio.menu.set_sold_out(T1, U1, alvo, sold_out=True)
    cardapio.menu.set_sold_out(T1, U1, alvo, sold_out=False)
    assert cardapio.menu.list_lines(T1, U1) == cardapio.menu.list_lines(T2, U1) == ()


# --- L-MN2 -----------------------------------------------------------------


def test_l_mn2_a_primeira_gravacao_e_as_seguintes_sobem_de_uma_em_uma(cardapio: Cardapio) -> None:
    assert cardapio.menu.find_item(T1, P1) is None
    primeiro = _item()
    cardapio.menu.save(primeiro)
    assert _campos(cardapio.menu.find_item(T1, P1)) == _campos(primeiro)
    segundo = primeiro.edit(price=None, description=None, position=0, on_menu=False)
    cardapio.menu.save(segundo)
    assert _campos(cardapio.menu.find_item(T1, P1)) == _campos(segundo)
    assert cardapio.menu.find_item(T1, P2) is None


@pytest.mark.parametrize(
    ("gravada", "nova", "conflito"),
    [(0, 2, (1, 0)), (1, 1, (0, 1)), (1, 3, (2, 1)), (2, 2, (1, 2))],
    ids=["nunca-gravado", "primeira-de-novo", "adiantada", "velha"],
)
def test_l_mn2_versao_que_nao_e_a_anterior_e_recusada_e_nada_muda(
    cardapio: Cardapio, gravada: int, nova: int, conflito: tuple[int, int]
) -> None:
    for version in range(1, gravada + 1):
        cardapio.menu.save(_item(version=version))
    with pytest.raises(MenuItemVersionConflictError) as recusa:
        cardapio.menu.save(_item(preco="99", version=nova))
    assert (recusa.value.expected_version, recusa.value.current_version) == conflito
    atual = cardapio.menu.find_item(T1, P1)
    assert (atual is None) if gravada == 0 else (_campos(atual) == _campos(_item(version=gravada)))


# --- L-MN3 -----------------------------------------------------------------


@pytest.mark.parametrize("preco", ["0", "0.01", "0.10", "12.5", "99999.99"])
def test_l_mn3_o_preco_volta_exato_com_duas_casas(cardapio: Cardapio, preco: str) -> None:
    cardapio.menu.save(_item(preco=preco))
    escrito = f"{Decimal(preco):.2f}"
    lido = cardapio.menu.find_item(T1, P1)
    (da_linha,) = cardapio.menu.list_lines(T1, U1)
    for item in (lido, da_linha.item):
        assert item is not None
        assert item.price is not None
        assert str(item.price.amount) == escrito


# --- L-MN4 -----------------------------------------------------------------


def test_l_mn4_esgotado_e_so_do_par_unidade_e_produto(cardapio: Cardapio) -> None:
    cardapio.menu.save(_item(P1))
    cardapio.menu.save(_item(P2))
    cardapio.menu.set_sold_out(T1, U1, P1, sold_out=True)
    assert (_esgotados(cardapio, T1, U1), _esgotados(cardapio, T1, U2)) == ({"p1"}, set())

    cardapio.menu.set_sold_out(T1, U2, P1, sold_out=True)
    cardapio.menu.set_sold_out(T1, U1, P2, sold_out=True)
    cardapio.menu.set_sold_out(T1, U1, P1, sold_out=False)
    assert (_esgotados(cardapio, T1, U1), _esgotados(cardapio, T1, U2)) == ({"p2"}, {"p1"})


@pytest.mark.parametrize("sold_out", [True, False])
def test_l_mn4_repetir_o_mesmo_estado_nao_muda_nem_falha(
    cardapio: Cardapio, sold_out: bool
) -> None:
    cardapio.menu.save(_item())
    for _ in range(2):
        cardapio.menu.set_sold_out(T1, U1, P1, sold_out=sold_out)
    assert _esgotados(cardapio, T1, U1) == ({"p1"} if sold_out else set())
    assert len(cardapio.menu.list_lines(T1, U1)) == 1


def test_l_mn4_o_esgotado_nao_depende_do_item_nem_o_muda(cardapio: Cardapio) -> None:
    cardapio.menu.set_sold_out(T1, U1, P1, sold_out=True)
    assert cardapio.menu.find_item(T1, P1) is None
    cardapio.menu.save(_item())
    assert _esgotados(cardapio, T1, U1) == {"p1"}
    assert _campos(cardapio.menu.find_item(T1, P1)) == _campos(_item())


# --- L-MN5 -----------------------------------------------------------------


def test_l_mn5_as_linhas_trazem_o_que_tem_item_sem_filtrar(cardapio: Cardapio) -> None:
    produto = Product(ProductId("p3"), T1, "Fora", "Pratos", PosCode("003"), active=False)
    cardapio.products.add(produto)
    sem_preco = MenuItem(produto.id, T1, version=1)
    cardapio.menu.save(sem_preco)
    cardapio.menu.save(_item())
    linhas = {ln.product.id: ln for ln in cardapio.menu.list_lines(T1, U1)}
    assert set(linhas) == {"p1", "p3"}
    lido = linhas[produto.id]
    assert (lido.product.name, lido.product.group, lido.product.pos_code) == (
        "Fora",
        "Pratos",
        PosCode("003"),
    )
    assert (lido.product.active, lido.product.version, lido.sold_out) == (False, 1, False)
    assert _campos(lido.item) == _campos(sem_preco)
    assert _campos(linhas[P1].item) == _campos(_item())


def test_as_linhas_nao_confundem_a_versao_do_item_com_a_do_produto(cardapio: Cardapio) -> None:
    lido = cardapio.products.find_by_id(T1, P1)
    assert lido is not None
    cardapio.products.update(lido.edit(name="Novo", group=None, pos_code=None, active=True))
    for version in (1, 2, 3):
        cardapio.menu.save(_item(version=version))
    (linha,) = cardapio.menu.list_lines(T1, U1)
    assert (linha.product.version, linha.item.version) == (2, 3)


def test_list_items_traz_os_gravados_entre_os_pedidos(cardapio: Cardapio) -> None:
    cardapio.menu.save(_item(P1))
    cardapio.menu.save(_item(P2))
    achados = cardapio.menu.list_items(T1, frozenset({P2, ProductId("nada")}))
    assert [_campos(i) for i in achados] == [_campos(_item(P2))]
    assert cardapio.menu.list_items(T1, frozenset()) == ()
