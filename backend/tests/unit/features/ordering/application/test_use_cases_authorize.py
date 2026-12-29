"""Todo use case de ordering autoriza o alvo do command antes de qualquer outra coisa.

A propriedade é por use case, e não por representante: a tabela é cobrada contra a pasta.
"""

import ast
import copy
import inspect
import pathlib
import textwrap
from collections.abc import Callable
from typing import Any

import pytest

from restaurant_hub.features.ordering.application.dtos.commands import (
    ChangeOrderStatusCommand,
    CloseTableServiceCommand,
    CreateTableCommand,
    OpenTableServiceCommand,
    PlaceOrderCommand,
    RotateTableCodeCommand,
    UpdateTableCommand,
)
from restaurant_hub.features.ordering.application.dtos.queries import (
    GetTableServiceQuery,
    ListKitchenQueueQuery,
    ListTablesQuery,
)
from restaurant_hub.features.ordering.application.use_cases import create_table
from restaurant_hub.features.ordering.domain.value_objects.order_status import OrderStatus
from tests.fakes.features.ordering.in_memory_access_guard import FakeAuthorizationRejected
from tests.unit.features.ordering.application.support import FREE, O1, S1, T1, U1, World, line

pytestmark = pytest.mark.unit

_OPERATE = "authorize(operate_ordering,t1,u1)"
_MANAGE = "authorize(manage_tables,t1,u1)"

_CASES: dict[str, tuple[Callable[[Any], Any], str]] = {
    "change_order_status": (
        lambda a: ChangeOrderStatusCommand(a, T1, U1, O1, OrderStatus.CANCELLED, 1),
        _OPERATE,
    ),
    "close_table_service": (lambda a: CloseTableServiceCommand(a, T1, U1, S1), _OPERATE),
    "create_table": (lambda a: CreateTableCommand(a, T1, U1, "9"), _MANAGE),
    "get_table_service": (lambda a: GetTableServiceQuery(a, T1, U1, S1), _OPERATE),
    "list_kitchen_queue": (lambda a: ListKitchenQueueQuery(a, T1, U1), _OPERATE),
    "list_tables": (lambda a: ListTablesQuery(a, T1, U1), _OPERATE),
    "open_table_service": (lambda a: OpenTableServiceCommand(a, T1, U1, FREE), _OPERATE),
    "place_order": (lambda a: PlaceOrderCommand(a, T1, U1, S1, (line(),)), _OPERATE),
    "rotate_table_code": (lambda a: RotateTableCodeCommand(a, T1, U1, FREE), _MANAGE),
    "update_table": (lambda a: UpdateTableCommand(a, T1, U1, FREE, name="9"), _MANAGE),
}


class _Untouchable:
    """Port de dados, relógio ou gerador: qualquer uso antes da decisão é defeito."""

    def __getattr__(self, name: str) -> object:
        raise AssertionError(f"tocou {name!r} antes da autorização")


def test_a_tabela_cobre_a_pasta_inteira() -> None:
    folder = pathlib.Path(inspect.getfile(create_table)).parent
    modules = {path.stem for path in folder.glob("*.py") if not path.stem.startswith("_")}

    assert modules == set(_CASES) == set(World().use_cases())


@pytest.mark.parametrize("name", sorted(_CASES))
def test_a_recusa_sobe_crua_e_nada_acontece(name: str) -> None:
    world = World()
    world.guard.grants.clear()
    before = copy.copy(world.store.orders), copy.copy(world.store.services)
    use_case = world.use_cases()[name]
    for attribute in vars(use_case):
        if attribute != "_guard":
            setattr(use_case, attribute, _Untouchable())

    with pytest.raises(FakeAuthorizationRejected) as excinfo:
        use_case.execute(_CASES[name][0](world.actor))

    assert excinfo.value is world.guard.authorization_error
    assert (world.store.orders, world.store.services) == before


@pytest.mark.parametrize("name", sorted(_CASES))
def test_uma_autorizacao_so_com_o_alvo_do_command(name: str) -> None:
    world = World()
    if name == "close_table_service":
        world.store.orders.clear()

    world.run(name, _CASES[name][0](world.actor))

    assert world.guard.calls == [_CASES[name][1]]


@pytest.mark.parametrize("name", sorted(_CASES))
def test_a_primeira_instrucao_de_execute_e_o_guard(name: str) -> None:
    execute = World().use_cases()[name].execute
    tree = ast.parse(textwrap.dedent(inspect.getsource(execute)))
    function = next(node for node in ast.walk(tree) if isinstance(node, ast.FunctionDef))
    first = function.body[1]  # `body[0]` é o docstring

    assert isinstance(first, ast.Expr | ast.Assign)
    assert ast.unparse(first.value).startswith("self._guard.authorize")
