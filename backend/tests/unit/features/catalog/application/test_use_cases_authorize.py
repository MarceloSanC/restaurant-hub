"""A application de catalog nega sozinha — propriedade sobre a pasta `use_cases/` (ADR 0.0.0020).

A forma do teste de scheduling: a pasta é igual à tabela; com o guard que nega, a sentinela
sobe crua e nada mais acontece; com o que concede, há uma autorização, com o alvo do command;
com o escopo mentiroso, a leitura e a escrita caem no endereço do command; e a primeira
instrução de `execute` é a chamada ao guard.
"""

import ast
import inspect
import pkgutil
import textwrap
from collections.abc import Callable

import pytest

from restaurant_hub.features.catalog.application import use_cases as pacote
from restaurant_hub.features.catalog.application.dtos.commands import (
    CreateProductCommand,
    EditMenuItemCommand,
    ImportPosProductsCommand,
    NewPosProduct,
    SetSoldOutCommand,
    UpdateProductCommand,
)
from restaurant_hub.features.catalog.application.dtos.queries import (
    GetUnitMenuQuery,
    ListMenuItemsQuery,
    ListProductsQuery,
    PreviewPosImportQuery,
)
from restaurant_hub.features.catalog.application.ports.out.access_guard import (
    PERMISSION_MANAGE_PRODUCTS,
    PERMISSION_OPERATE_MENU,
    AuthorizedTenantScope,
    AuthorizedUnitScope,
)
from restaurant_hub.features.catalog.application.use_cases.create_product import (
    CreateProductUseCase,
)
from restaurant_hub.features.catalog.application.use_cases.edit_menu_item import (
    EditMenuItemUseCase,
)
from restaurant_hub.features.catalog.application.use_cases.get_unit_menu import (
    GetUnitMenuUseCase,
)
from restaurant_hub.features.catalog.application.use_cases.import_pos_products import (
    ImportPosProductsUseCase,
)
from restaurant_hub.features.catalog.application.use_cases.list_menu_items import (
    ListMenuItemsUseCase,
)
from restaurant_hub.features.catalog.application.use_cases.list_products import (
    ListProductsUseCase,
)
from restaurant_hub.features.catalog.application.use_cases.preview_pos_import import (
    PreviewPosImportUseCase,
)
from restaurant_hub.features.catalog.application.use_cases.set_sold_out import SetSoldOutUseCase
from restaurant_hub.features.catalog.application.use_cases.update_product import (
    UpdateProductUseCase,
)
from restaurant_hub.features.catalog.domain.entities.product import Product
from restaurant_hub.features.catalog.domain.value_objects.identifiers import ProductId, UnitId
from tests.fakes.features.catalog.in_memory_access_guard import InMemoryAccessGuard
from tests.unit.features.catalog.application.support import T1, T2, U1, World

pytestmark = pytest.mark.unit

_PRODUTO = ProductId("p1")

_CENARIOS: dict[str, tuple[type, Callable[[World, object], object]]] = {
    "create_product": (
        CreateProductUseCase,
        lambda w, ator: w.create.execute(CreateProductCommand(ator, T1, "Novo")),
    ),
    "list_products": (
        ListProductsUseCase,
        lambda w, ator: w.list.execute(ListProductsQuery(ator, T1)),
    ),
    "update_product": (
        UpdateProductUseCase,
        lambda w, ator: w.update.execute(
            UpdateProductCommand(ator, T1, _PRODUTO, "Novo", None, None, True, 1)
        ),
    ),
    "edit_menu_item": (
        EditMenuItemUseCase,
        lambda w, ator: w.edit_menu.execute(
            EditMenuItemCommand(ator, T1, _PRODUTO, None, None, 0, True, 0)
        ),
    ),
    "get_unit_menu": (
        GetUnitMenuUseCase,
        lambda w, ator: w.unit_menu.execute(GetUnitMenuQuery(ator, T1, U1)),
    ),
    "list_menu_items": (
        ListMenuItemsUseCase,
        lambda w, ator: w.list_menu.execute(ListMenuItemsQuery(ator, T1)),
    ),
    "set_sold_out": (
        SetSoldOutUseCase,
        lambda w, ator: w.sold_out.execute(SetSoldOutCommand(ator, T1, U1, _PRODUTO, True)),
    ),
    "preview_pos_import": (
        PreviewPosImportUseCase,
        lambda w, ator: w.preview_import.execute(PreviewPosImportQuery(ator, T1)),
    ),
    "import_pos_products": (
        ImportPosProductsUseCase,
        lambda w, ator: w.import_products.execute(
            ImportPosProductsCommand(ator, T1, create=(NewPosProduct("9", "Novo"),))
        ),
    ),
}

# Os que agem numa unidade; os demais, no restaurante inteiro (ADR 11.3.0002).
_POR_UNIDADE = {"get_unit_menu", "set_sold_out"}


def _mundo(guard: InMemoryAccessGuard | None = None) -> World:
    world = World(guard=guard) if guard is not None else World()
    world.products.add(Product(id=_PRODUTO, tenant_id=T1, name="Moqueca"))
    world.products.calls.clear()
    world.guard.calls.clear()
    return world


def test_a_tabela_e_a_pasta() -> None:
    modulos = {m.name for m in pkgutil.iter_modules(pacote.__path__) if not m.name.startswith("_")}
    assert set(_CENARIOS) == modulos


@pytest.mark.parametrize("nome", _CENARIOS)
def test_guard_que_nega_sobe_cru_e_nada_acontece(nome: str) -> None:
    world = _mundo()
    with pytest.raises(Exception) as excinfo:
        _CENARIOS[nome][1](world, world.other_owner)
    assert excinfo.value is world.guard.authorization_error
    assert world.products.calls == []
    assert world.menu.calls == []
    assert world.pos.calls == []
    assert world.ids.generated == 0


@pytest.mark.parametrize("nome", _CENARIOS)
def test_guard_que_concede_e_chamado_uma_vez_com_o_alvo_do_command(nome: str) -> None:
    world = _mundo()
    _CENARIOS[nome][1](world, world.owner)
    esperada = (
        f"authorize({PERMISSION_OPERATE_MENU},{T1},{U1})"
        if nome in _POR_UNIDADE
        else f"authorize_tenant({PERMISSION_MANAGE_PRODUCTS},{T1})"
    )
    assert world.guard.calls == [esperada]


class _GuardMentiroso(InMemoryAccessGuard):
    """Concede sempre, com o escopo de outro restaurante."""

    def authorize_tenant(
        self, actor: object, permission: str, *, tenant_id: str | None = None
    ) -> AuthorizedTenantScope:
        return AuthorizedTenantScope(tenant_id=T2, user_id="ninguem")

    def authorize(
        self, actor: object, permission: str, *, tenant_id: str | None = None, unit_id: str
    ) -> AuthorizedUnitScope:
        return AuthorizedUnitScope(tenant_id=T2, unit_id=UnitId("u9"), user_id="ninguem")


@pytest.mark.parametrize("nome", _CENARIOS)
def test_o_escopo_nao_e_endereco(nome: str) -> None:
    world = _mundo(_GuardMentiroso())
    _CENARIOS[nome][1](world, world.owner)
    do_outro = world.products.list_by_tenant(T2, include_inactive=True, limit=10, offset=0)
    assert do_outro == ()
    assert set(world.pos.calls) <= {T1}
    assert not any(tenant == T2 for tenant, *_ in (*world.menu._items, *world.menu._sold_out))


@pytest.mark.parametrize("nome", _CENARIOS)
def test_a_primeira_instrucao_e_a_autorizacao(nome: str) -> None:
    classe = _CENARIOS[nome][0]
    fonte = textwrap.dedent(inspect.getsource(classe.execute))  # type: ignore[attr-defined]
    funcao = ast.parse(fonte).body[0]
    assert isinstance(funcao, ast.FunctionDef)
    primeira = funcao.body[1]  # a 0 é o docstring
    metodo, permissao = (
        ("authorize", "PERMISSION_OPERATE_MENU")
        if nome in _POR_UNIDADE
        else ("authorize_tenant", "PERMISSION_MANAGE_PRODUCTS")
    )
    assert ast.unparse(primeira).startswith(f"self._guard.{metodo}(")
    assert permissao in ast.unparse(primeira)


def test_o_ator_nao_aparece_no_repr() -> None:
    comandos = (
        CreateProductCommand("segredo", T1, "x"),
        ListProductsQuery("segredo", T1),
        UpdateProductCommand("segredo", T1, _PRODUTO, "x", None, None, True, 1),
        EditMenuItemCommand("segredo", T1, _PRODUTO, None, None, 0, True, 0),
        SetSoldOutCommand("segredo", T1, U1, _PRODUTO, True),
        ListMenuItemsQuery("segredo", T1),
        GetUnitMenuQuery("segredo", T1, U1),
        PreviewPosImportQuery("segredo", T1),
        ImportPosProductsCommand("segredo", T1),
    )
    assert all("segredo" not in repr(c) for c in comandos)
