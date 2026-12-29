"""Todo use case de pos autoriza o alvo do command antes de qualquer outra coisa.

A propriedade é por use case, e não por representante: a tabela é cobrada contra a pasta.
"""

import ast
import inspect
import pathlib
import textwrap
from collections.abc import Callable
from typing import Any

import pytest

from restaurant_hub.features.pos.application.dtos.commands import ImportSalesFileCommand
from restaurant_hub.features.pos.application.dtos.queries import (
    ReadSalesDayQuery,
    ReadSalesMonthQuery,
)
from restaurant_hub.features.pos.application.use_cases import import_sales_file
from tests.contract.features.pos.support import D1, T1, U1, sales_day, sold
from tests.fakes.features.pos.in_memory_access_guard import FakeAuthorizationRejected
from tests.unit.features.pos.application.support import World, sheet

pytestmark = pytest.mark.unit

_CASES: dict[str, Callable[[Any], Any]] = {
    "import_sales_file": lambda a: ImportSalesFileCommand(a, T1, U1, sheet("01/12/2026;1;A;1;1")),
    "read_sales_day": lambda a: ReadSalesDayQuery(a, T1, U1, D1),
    "read_sales_month": lambda a: ReadSalesMonthQuery(a, T1, U1, D1),
}


class _Untouchable:
    """Port de dados ou relógio: qualquer uso antes da decisão é defeito."""

    def __getattr__(self, name: str) -> object:
        raise AssertionError(f"tocou {name!r} antes da autorização")


def test_a_tabela_cobre_a_pasta_inteira() -> None:
    folder = pathlib.Path(inspect.getfile(import_sales_file)).parent
    modules = {path.stem for path in folder.glob("*.py") if not path.stem.startswith("_")}

    assert modules == set(_CASES) == set(World().use_cases())


@pytest.mark.parametrize("name", sorted(_CASES))
def test_a_recusa_sobe_crua_e_nada_acontece(name: str) -> None:
    world = World()
    world.guard.grants.clear()
    use_case = world.use_cases()[name]
    for attribute in vars(use_case):
        if attribute != "_guard":
            setattr(use_case, attribute, _Untouchable())

    with pytest.raises(FakeAuthorizationRejected) as excinfo:
        use_case.execute(_CASES[name](world.actor))

    assert excinfo.value is world.guard.authorization_error


@pytest.mark.parametrize("name", sorted(_CASES))
def test_uma_autorizacao_so_com_o_alvo_do_command(name: str) -> None:
    world = World()
    world.sales.replace_days(T1, U1, [sales_day(D1, sold("1"))])

    world.use_cases()[name].execute(_CASES[name](world.actor))

    assert world.guard.calls == ["authorize(manage_sales,t1,u1)"]


@pytest.mark.parametrize("name", sorted(_CASES))
def test_a_primeira_instrucao_de_execute_e_o_guard(name: str) -> None:
    execute = World().use_cases()[name].execute
    tree = ast.parse(textwrap.dedent(inspect.getsource(execute)))
    function = next(node for node in ast.walk(tree) if isinstance(node, ast.FunctionDef))
    first = function.body[1]  # `body[0]` é o docstring

    assert isinstance(first, ast.Expr | ast.Assign)
    assert ast.unparse(first.value).startswith("self._guard.authorize")
