"""Os use cases do cardápio sobre os fakes: editar, listar para editar, ver e marcar esgotado."""

import dataclasses
from decimal import Decimal

import pytest

from restaurant_hub.features.catalog.application.dtos.commands import (
    EditMenuItemCommand,
    SetSoldOutCommand,
)
from restaurant_hub.features.catalog.application.dtos.queries import (
    GetUnitMenuQuery,
    ListMenuItemsQuery,
)
from restaurant_hub.features.catalog.application.dtos.results import (
    MenuGroupResult,
    MenuItemResult,
    OfferedProductResult,
    ProductResult,
    UnitMenuResult,
)
from restaurant_hub.features.catalog.application.errors import (
    MenuItemVersionConflictError,
    ProductNotFoundError,
)
from restaurant_hub.features.catalog.domain.exceptions.errors import (
    InvalidMenuDescriptionError,
    InvalidMenuPositionError,
    InvalidPriceError,
)
from restaurant_hub.features.catalog.domain.value_objects.identifiers import ProductId, UnitId
from tests.unit.features.catalog.application.support import T1, U1, U2, World, edit_of

pytestmark = pytest.mark.unit


def _edicao(world: World, product: ProductResult, **campos: object) -> EditMenuItemCommand:
    base = EditMenuItemCommand(
        actor=world.owner,
        tenant_id=T1,
        product_id=ProductId(product.id),
        price=Decimal("89.9"),
        description="Com pirão",
        position=1,
        on_menu=True,
        expected_version=0,
    )
    return dataclasses.replace(base, **campos)  # type: ignore[arg-type]


def _esgotar(world: World, product_id: str, unit: UnitId = U1, *, sold_out: bool = True) -> None:
    world.sold_out.execute(
        SetSoldOutCommand(world.owner, T1, unit, ProductId(product_id), sold_out)
    )


def _cardapio(world: World, unit: UnitId = U1) -> UnitMenuResult:
    return world.unit_menu.execute(GetUnitMenuQuery(world.owner, T1, unit))


def _visiveis(world: World, unit: UnitId = U1) -> list[tuple[str, bool]]:
    return [(p.name, p.sold_out) for g in _cardapio(world, unit).groups for p in g.products]


def test_editar_grava_e_o_produto_aparece_no_cardapio() -> None:
    world = World()
    criado = world.created("Moqueca", group="Pratos", pos_code="001")
    assert _cardapio(world) == UnitMenuResult(())

    editado = world.edit_menu.execute(_edicao(world, criado))

    assert editado == MenuItemResult(
        product_id=criado.id,
        name="Moqueca",
        group="Pratos",
        active=True,
        price=Decimal("89.90"),
        description="Com pirão",
        position=1,
        on_menu=True,
        version=1,
    )
    assert _cardapio(world) == UnitMenuResult(
        (
            MenuGroupResult(
                "Pratos",
                (
                    OfferedProductResult(
                        criado.id, "Moqueca", "Com pirão", Decimal("89.90"), sold_out=False
                    ),
                ),
            ),
        )
    )


@pytest.mark.parametrize("campos", [{"price": None}, {"on_menu": False}])
def test_sem_preco_ou_fora_do_cardapio_e_gravado_e_nao_aparece(campos: dict[str, object]) -> None:
    world = World()
    editado = world.edit_menu.execute(_edicao(world, world.created("Moqueca"), **campos))
    assert editado.version == 1
    assert _visiveis(world) == []


def test_desativar_o_produto_o_tira_do_cardapio_e_reativar_o_devolve() -> None:
    world = World()
    criado = world.created("Moqueca")
    world.edit_menu.execute(_edicao(world, criado))
    inativo = world.update.execute(edit_of(world, criado, active=False))
    assert _visiveis(world) == []
    world.update.execute(edit_of(world, inativo, active=True))
    assert _visiveis(world) == [("Moqueca", False)]


@pytest.mark.parametrize("vista", [0, 2])
def test_editar_sobre_versao_que_nao_e_a_gravada_e_recusado_sem_gravar(vista: int) -> None:
    world = World()
    criado = world.created("Moqueca")
    world.edit_menu.execute(_edicao(world, criado))
    with pytest.raises(MenuItemVersionConflictError) as recusa:
        world.edit_menu.execute(_edicao(world, criado, price=Decimal(1), expected_version=vista))
    assert (recusa.value.expected_version, recusa.value.current_version) == (vista, 1)
    assert world.menu.calls.count("save") == 1


def test_a_versao_do_cardapio_e_a_do_cadastro_nao_disputam() -> None:
    world = World()
    criado = world.created("Moqueca")
    world.update.execute(edit_of(world, criado, pos_code="001"))
    assert world.edit_menu.execute(_edicao(world, criado)).version == 1
    world.update.execute(edit_of(world, criado, pos_code="002", expected_version=2))


@pytest.mark.parametrize(
    ("campos", "erro"),
    [
        ({"price": Decimal("-1")}, InvalidPriceError),
        ({"price": Decimal("1.999")}, InvalidPriceError),
        ({"description": " "}, InvalidMenuDescriptionError),
        ({"position": -1}, InvalidMenuPositionError),
    ],
)
def test_edicao_invalida_nao_grava(campos: dict[str, object], erro: type[Exception]) -> None:
    world = World()
    criado = world.created("Moqueca")
    with pytest.raises(erro):
        world.edit_menu.execute(_edicao(world, criado, **campos))
    assert "save" not in world.menu.calls


def test_produto_alheio_e_o_inexistente_sao_o_mesmo_erro_nas_duas_escritas() -> None:
    world = World()
    alheio = world.created("Do outro", by=world.other_owner)
    for alvo in (alheio.id, "nao-existe"):
        with pytest.raises(ProductNotFoundError, match=alvo):
            world.edit_menu.execute(_edicao(world, alheio, product_id=ProductId(alvo)))
        for sold_out in (True, False):
            with pytest.raises(ProductNotFoundError, match=alvo):
                _esgotar(world, alvo, sold_out=sold_out)
    assert not {"save", "set_sold_out"} & set(world.menu.calls)


def test_esgotar_numa_unidade_nao_muda_a_outra_e_desmarcar_devolve() -> None:
    world = World()
    criado = world.created("Moqueca")
    world.edit_menu.execute(_edicao(world, criado))
    _esgotar(world, criado.id)
    _esgotar(world, criado.id)
    assert (_visiveis(world, U1), _visiveis(world, U2)) == (
        [("Moqueca", True)],
        [("Moqueca", False)],
    )
    _esgotar(world, criado.id, sold_out=False)
    assert _visiveis(world, U1) == [("Moqueca", False)]


def test_a_lista_de_edicao_traz_todos_com_os_valores_gravados_ou_os_iniciais() -> None:
    world = World()
    world.created("A")
    editado = world.edit_menu.execute(_edicao(world, world.created("B"), on_menu=False))
    inativo = world.update.execute(edit_of(world, world.created("C"), active=False))
    world.created("Do outro", by=world.other_owner)

    pagina = world.list_menu.execute(ListMenuItemsQuery(world.owner, T1))
    assert [i.name for i in pagina.items] == ["A", "B"]
    assert pagina.has_more is False
    inicial = pagina.items[0]
    assert (inicial.price, inicial.description, inicial.position) == (None, None, 0)
    assert (inicial.on_menu, inicial.version) == (False, 0)
    assert pagina.items[1] == editado

    todos = world.list_menu.execute(ListMenuItemsQuery(world.owner, T1, include_inactive=True))
    assert [(i.product_id, i.active) for i in todos.items][-1] == (inativo.id, False)


@pytest.mark.parametrize(
    ("limit", "offset", "nomes", "ha_mais"),
    [(2, 0, ["A", "B"], True), (2, 1, ["B", "C"], False), (3, 0, ["A", "B", "C"], False)],
)
def test_a_lista_de_edicao_e_paginada(
    limit: int, offset: int, nomes: list[str], ha_mais: bool
) -> None:
    world = World()
    for nome in ("C", "A", "B"):
        world.created(nome)
    pagina = world.list_menu.execute(
        ListMenuItemsQuery(world.owner, T1, limit=limit, offset=offset)
    )
    assert ([i.name for i in pagina.items], pagina.has_more) == (nomes, ha_mais)
