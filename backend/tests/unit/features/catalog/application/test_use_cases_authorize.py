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
    UpdateProductCommand,
)
from restaurant_hub.features.catalog.application.dtos.queries import ListProductsQuery
from restaurant_hub.features.catalog.application.ports.out.access_guard import (
    PERMISSION_MANAGE_PRODUCTS,
    AuthorizedTenantScope,
)
from restaurant_hub.features.catalog.application.use_cases.create_product import (
    CreateProductUseCase,
)
from restaurant_hub.features.catalog.application.use_cases.list_products import (
    ListProductsUseCase,
)
from restaurant_hub.features.catalog.application.use_cases.update_product import (
    UpdateProductUseCase,
)
from restaurant_hub.features.catalog.domain.entities.product import Product
from restaurant_hub.features.catalog.domain.value_objects.identifiers import ProductId
from tests.fakes.features.catalog.in_memory_access_guard import InMemoryAccessGuard
from tests.unit.features.catalog.application.support import T1, T2, World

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
}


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
    assert world.ids.generated == 0


@pytest.mark.parametrize("nome", _CENARIOS)
def test_guard_que_concede_e_chamado_uma_vez_com_o_alvo_do_command(nome: str) -> None:
    world = _mundo()
    _CENARIOS[nome][1](world, world.owner)
    assert world.guard.calls == [f"authorize_tenant({PERMISSION_MANAGE_PRODUCTS},{T1})"]


class _GuardMentiroso(InMemoryAccessGuard):
    """Concede sempre, com o escopo de outro restaurante."""

    def authorize_tenant(
        self, actor: object, permission: str, *, tenant_id: str | None = None
    ) -> AuthorizedTenantScope:
        return AuthorizedTenantScope(tenant_id=T2, user_id="ninguem")


@pytest.mark.parametrize("nome", _CENARIOS)
def test_o_escopo_nao_e_endereco(nome: str) -> None:
    world = _mundo(_GuardMentiroso())
    _CENARIOS[nome][1](world, world.owner)
    do_outro = world.products.list_by_tenant(T2, include_inactive=True, limit=10, offset=0)
    assert do_outro == ()


@pytest.mark.parametrize("nome", _CENARIOS)
def test_a_primeira_instrucao_e_a_autorizacao(nome: str) -> None:
    classe = _CENARIOS[nome][0]
    fonte = textwrap.dedent(inspect.getsource(classe.execute))  # type: ignore[attr-defined]
    funcao = ast.parse(fonte).body[0]
    assert isinstance(funcao, ast.FunctionDef)
    primeira = funcao.body[1]  # a 0 é o docstring
    assert ast.unparse(primeira).startswith("self._guard.authorize_tenant(")
    assert "PERMISSION_MANAGE_PRODUCTS" in ast.unparse(primeira)


def test_o_ator_nao_aparece_no_repr() -> None:
    comandos = (
        CreateProductCommand("segredo", T1, "x"),
        ListProductsQuery("segredo", T1),
        UpdateProductCommand("segredo", T1, _PRODUTO, "x", None, None, True, 1),
    )
    assert all("segredo" not in repr(c) for c in comandos)
