"""Todo use case de inventory autoriza o alvo do command antes de qualquer outra coisa.

A propriedade é por use case, e não por representante: a tabela é cobrada contra a pasta.
"""

import ast
import inspect
import pathlib
import textwrap
from collections.abc import Callable
from decimal import Decimal
from typing import Any

import pytest

from restaurant_hub.features.inventory.application.dtos.commands import (
    CreateIngredientCommand,
    DeleteIngredientCommand,
    RecordCountCommand,
    RecordLossCommand,
    RecordReceiptCommand,
    RenameIngredientCommand,
    ReverseEntryCommand,
    SaveRecipeCommand,
)
from restaurant_hub.features.inventory.application.dtos.queries import (
    GetRecipeQuery,
    ListProductsWithoutRecipeQuery,
    ListStockEntriesQuery,
    ListStockQuery,
)
from restaurant_hub.features.inventory.application.use_cases import create_ingredient
from restaurant_hub.features.inventory.domain.value_objects.measure import Measure
from tests.fakes.features.inventory.in_memory_access_guard import FakeAuthorizationRejected
from tests.unit.features.inventory.application.support import I1, P1, T1, U1, World

pytestmark = pytest.mark.unit

_UNIT_CALL = "authorize(manage_stock,t1,u1)"
_TENANT_CALL = "authorize_tenant(manage_tenant,t1)"
_RECIPE_CALL = "authorize_tenant(manage_products,t1)"

_CASES: dict[str, tuple[Callable[[Any], Any], str]] = {
    "create_ingredient": (
        lambda a: CreateIngredientCommand(a, T1, U1, "Leite", Measure.LITER),
        _UNIT_CALL,
    ),
    "delete_ingredient": (lambda a: DeleteIngredientCommand(a, T1, U1, I1), _UNIT_CALL),
    "get_recipe": (lambda a: GetRecipeQuery(a, T1, P1), _RECIPE_CALL),
    "list_products_without_recipe": (
        lambda a: ListProductsWithoutRecipeQuery(a, T1),
        _RECIPE_CALL,
    ),
    "list_stock": (lambda a: ListStockQuery(a, T1, U1), _UNIT_CALL),
    "list_stock_entries": (lambda a: ListStockEntriesQuery(a, T1, U1, I1, None, 1), _UNIT_CALL),
    "record_count": (lambda a: RecordCountCommand(a, T1, U1, I1, Decimal(1)), _UNIT_CALL),
    "record_loss": (lambda a: RecordLossCommand(a, T1, U1, I1, Decimal(1)), _UNIT_CALL),
    "record_receipt": (lambda a: RecordReceiptCommand(a, T1, U1, I1, Decimal(1)), _UNIT_CALL),
    "rename_ingredient": (lambda a: RenameIngredientCommand(a, T1, I1, "Outro"), _TENANT_CALL),
    "reverse_entry": (lambda a: ReverseEntryCommand(a, T1, U1, I1, 1), _UNIT_CALL),
    "save_recipe": (lambda a: SaveRecipeCommand(a, T1, P1, (), 0), _RECIPE_CALL),
}


class _Untouchable:
    """Port de dados, relógio ou gerador de id: qualquer uso antes da decisão é defeito."""

    def __getattr__(self, name: str) -> object:
        raise AssertionError(f"tocou {name!r} antes da autorização")


def test_a_tabela_cobre_a_pasta_inteira() -> None:
    folder = pathlib.Path(inspect.getfile(create_ingredient)).parent
    modules = {path.stem for path in folder.glob("*.py") if not path.stem.startswith("_")}

    assert modules == set(_CASES) == set(World().use_cases())


@pytest.mark.parametrize("name", sorted(_CASES))
def test_a_recusa_sobe_crua_e_nada_acontece(name: str) -> None:
    world = World()
    world.guard.grants.clear()
    world.guard.tenant_grants.clear()
    use_case = world.use_cases()[name]
    for attribute in vars(use_case):
        if attribute != "_guard":
            setattr(use_case, attribute, _Untouchable())

    with pytest.raises(FakeAuthorizationRejected) as excinfo:
        use_case.execute(_CASES[name][0](world.actor))

    assert excinfo.value is world.guard.authorization_error


@pytest.mark.parametrize("name", sorted(_CASES))
def test_uma_autorizacao_so_com_o_alvo_do_command(name: str) -> None:
    world = World()
    receipt = RecordReceiptCommand(world.actor, T1, U1, I1, Decimal(1))
    if name == "reverse_entry":
        world.use_cases()["record_receipt"].execute(receipt)
        world.guard.calls.clear()

    world.use_cases()[name].execute(_CASES[name][0](world.actor))

    assert world.guard.calls == [_CASES[name][1]]


@pytest.mark.parametrize("name", sorted(_CASES))
def test_a_primeira_instrucao_de_execute_e_o_guard(name: str) -> None:
    execute = World().use_cases()[name].execute
    tree = ast.parse(textwrap.dedent(inspect.getsource(execute)))
    function = next(node for node in ast.walk(tree) if isinstance(node, ast.FunctionDef))
    first = function.body[1]  # `body[0]` é o docstring

    assert isinstance(first, ast.Expr | ast.Assign)
    assert ast.unparse(first.value).startswith("self._guard.authorize")
