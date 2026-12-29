"""Todo use case de pos autoriza o alvo do command antes de qualquer outra coisa.

A propriedade é por use case, e não por representante: a tabela é cobrada contra a pasta.
`list_linked_units` é a exclusão registrada no ADR 10.4.0001: roda antes de haver ator, não tem
rota e só devolve endereços.
"""

import ast
import inspect
import pathlib
import textwrap
from collections.abc import Callable
from typing import Any

import pytest

from restaurant_hub.features.pos.application.dtos.commands import (
    DeletePosCredentialsCommand,
    ImportSalesFileCommand,
    LinkUnitShopCommand,
    SavePosCredentialsCommand,
    SyncRecentSalesCommand,
    SyncSalesCommand,
    UnlinkUnitShopCommand,
)
from restaurant_hub.features.pos.application.dtos.queries import (
    ListPosShopsQuery,
    ReadPosConnectionQuery,
    ReadSalesDayQuery,
    ReadSalesMonthQuery,
)
from restaurant_hub.features.pos.application.use_cases import import_sales_file
from tests.contract.features.pos.support import D1, T1, U1, sales_day, sold
from tests.fakes.features.pos.in_memory_access_guard import FakeAuthorizationRejected
from tests.unit.features.pos.application.support import World, sheet

pytestmark = pytest.mark.unit

_EXCLUDED = {"list_linked_units"}

_CASES: dict[str, Callable[[Any], Any]] = {
    "import_sales_file": lambda a: ImportSalesFileCommand(a, T1, U1, sheet("01/12/2026;1;A;1;1")),
    "read_sales_day": lambda a: ReadSalesDayQuery(a, T1, U1, D1),
    "read_sales_month": lambda a: ReadSalesMonthQuery(a, T1, U1, D1),
    "sync_sales": lambda a: SyncSalesCommand(a, T1, U1, D1, D1),
    "sync_recent_sales": lambda a: SyncRecentSalesCommand(a, T1, U1),
    "link_unit_shop": lambda a: LinkUnitShopCommand(a, T1, U1, "loja-2"),
    "unlink_unit_shop": lambda a: UnlinkUnitShopCommand(a, T1, U1),
    "read_pos_connection": lambda a: ReadPosConnectionQuery(a, T1),
    "save_pos_credentials": lambda a: SavePosCredentialsCommand(a, T1, "a", "s"),
    "delete_pos_credentials": lambda a: DeletePosCredentialsCommand(a, T1),
    "list_pos_shops": lambda a: ListPosShopsQuery(a, T1),
}

_SALES = "authorize(manage_sales,t1,u1)"
_LINK = "authorize(manage_pos_connection,t1,u1)"
_CONNECTION = "authorize_tenant(manage_pos_connection,t1)"

# A matriz do ADR 10.3.0002: a venda é de quem gerencia a unidade; chave e ligação, do dono.
_CALLS: dict[str, str] = {
    "import_sales_file": _SALES,
    "read_sales_day": _SALES,
    "read_sales_month": _SALES,
    "sync_sales": _SALES,
    "sync_recent_sales": _SALES,
    "link_unit_shop": _LINK,
    "unlink_unit_shop": _LINK,
    "read_pos_connection": _CONNECTION,
    "save_pos_credentials": _CONNECTION,
    "delete_pos_credentials": _CONNECTION,
    "list_pos_shops": _CONNECTION,
}


class _Untouchable:
    """Port de dados ou relógio: qualquer uso antes da decisão é defeito."""

    def __getattr__(self, name: str) -> object:
        raise AssertionError(f"tocou {name!r} antes da autorização")


def test_a_tabela_cobre_a_pasta_inteira() -> None:
    folder = pathlib.Path(inspect.getfile(import_sales_file)).parent
    modules = {path.stem for path in folder.glob("*.py") if not path.stem.startswith("_")}

    assert modules == set(World().use_cases())
    assert modules - _EXCLUDED == set(_CASES)


@pytest.mark.parametrize("name", sorted(_CASES))
def test_a_recusa_sobe_crua_e_nada_acontece(name: str) -> None:
    world = World()
    world.revoke()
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

    assert world.guard.calls == [_CALLS[name]]


@pytest.mark.parametrize("name", sorted(_CASES))
def test_a_primeira_instrucao_de_execute_e_o_guard(name: str) -> None:
    execute = World().use_cases()[name].execute
    tree = ast.parse(textwrap.dedent(inspect.getsource(execute)))
    function = next(node for node in ast.walk(tree) if isinstance(node, ast.FunctionDef))
    first = function.body[1]  # `body[0]` é o docstring

    assert isinstance(first, ast.Expr | ast.Assign)
    assert ast.unparse(first.value).startswith("self._guard.authorize")
