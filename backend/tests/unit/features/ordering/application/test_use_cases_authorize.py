"""Todo use case de ordering autoriza o alvo do command antes de qualquer outra coisa.

A propriedade é por use case, e não por representante: a tabela é cobrada contra a pasta. Os três
do cliente não têm ator: a primeira instrução deles é a do código da mesa (ADR 11.4.0001). E
`list_due_till_units` é a exclusão registrada do comando do caixa (ADR 11.5.0001).
"""

import ast
import copy
import dataclasses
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
    HoldTillOrderCommand,
    OpenTableServiceCommand,
    PlaceCustomerOrderCommand,
    PlaceOrderCommand,
    ResendTillOrderCommand,
    RotateTableCodeCommand,
    SendDueOrdersCommand,
    SettleTillOrderCommand,
    TableCredential,
    UpdateTableCommand,
)
from restaurant_hub.features.ordering.application.dtos.queries import (
    GetCustomerMenuQuery,
    GetCustomerOrdersQuery,
    GetTableServiceQuery,
    GetTillSendingQuery,
    ListKitchenQueueQuery,
    ListTablesQuery,
    ListTillOrdersQuery,
)
from restaurant_hub.features.ordering.application.errors import TableNotAvailableError
from restaurant_hub.features.ordering.application.use_cases import create_table
from restaurant_hub.features.ordering.domain.value_objects.order_status import OrderStatus
from restaurant_hub.features.ordering.domain.value_objects.till import (
    TillProblem,
    TillState,
    TillTask,
)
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
    "get_till_sending": (lambda a: GetTillSendingQuery(a, T1, U1), _OPERATE),
    "hold_till_order": (lambda a: HoldTillOrderCommand(a, T1, U1, O1, 1), _OPERATE),
    "list_kitchen_queue": (lambda a: ListKitchenQueueQuery(a, T1, U1), _OPERATE),
    "list_tables": (lambda a: ListTablesQuery(a, T1, U1), _OPERATE),
    "list_till_orders": (lambda a: ListTillOrdersQuery(a, T1, U1), _OPERATE),
    "open_table_service": (lambda a: OpenTableServiceCommand(a, T1, U1, FREE), _OPERATE),
    "place_order": (lambda a: PlaceOrderCommand(a, T1, U1, S1, (line(),)), _OPERATE),
    "resend_till_order": (lambda a: ResendTillOrderCommand(a, T1, U1, O1, 1), _OPERATE),
    "rotate_table_code": (lambda a: RotateTableCodeCommand(a, T1, U1, FREE), _MANAGE),
    "send_due_orders": (lambda a: SendDueOrdersCommand(a, T1, U1), _OPERATE),
    "settle_till_order": (
        lambda a: SettleTillOrderCommand(a, T1, U1, O1, TillTask.TYPE_ORDER, 1),
        _OPERATE,
    ),
    "update_table": (lambda a: UpdateTableCommand(a, T1, U1, FREE, name="9"), _MANAGE),
}

_NO_TABLE = TableCredential(code="x" * 22, origin="10.0.0.1")

# Os que não têm login, com o que a primeira instrução tem de ser. Um a mais aqui é uma rota
# pública nova, e pede ADR.
_CUSTOMER_CASES: dict[str, tuple[object, str]] = {
    "get_customer_menu": (GetCustomerMenuQuery(_NO_TABLE), "self._access.admit(query.credential)"),
    "get_customer_orders": (
        GetCustomerOrdersQuery(_NO_TABLE),
        "self._access.admit(query.credential)",
    ),
    "place_customer_order": (
        PlaceCustomerOrderCommand(_NO_TABLE, S1, "k1", (line(),)),
        "self._access.admit(command.credential, placing=True)",
    ),
}

# Sem ator e sem rota: só o comando agendado o chama, para saber de quais unidades pedir o ator.
_WITHOUT_ACTOR = {"list_due_till_units"}


class _Untouchable:
    """Port de dados, relógio ou gerador: qualquer uso antes da decisão é defeito."""

    def __getattr__(self, name: str) -> object:
        raise AssertionError(f"tocou {name!r} antes da autorização")


def test_a_tabela_cobre_a_pasta_inteira() -> None:
    folder = pathlib.Path(inspect.getfile(create_table)).parent
    modules = {path.stem for path in folder.glob("*.py") if not path.stem.startswith("_")}

    known = [*_CASES, *_CUSTOMER_CASES, *_WITHOUT_ACTOR]
    assert modules == set(known) == set(World().use_cases())
    assert len(known) == len(set(known))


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
    if name in {"hold_till_order", "resend_till_order", "settle_till_order"}:
        submission = world.to_till()
        if name != "hold_till_order":  # só o que parou se acerta ou se reenvia
            stopped = dataclasses.replace(
                submission, state=TillState.FAILED, due_at=None, problem=TillProblem.REFUSED
            )
            world.store.submissions[O1] = stopped

    world.run(name, _CASES[name][0](world.actor))

    assert world.guard.calls == [_CASES[name][1]]


@pytest.mark.parametrize("name", sorted(_CASES))
def test_a_primeira_instrucao_de_execute_e_o_guard(name: str) -> None:
    assert _first_statement(name).startswith("self._guard.authorize")


@pytest.mark.parametrize("name", sorted(_CUSTOMER_CASES))
def test_a_primeira_instrucao_do_cliente_e_o_codigo_da_mesa(name: str) -> None:
    assert _first_statement(name) == _CUSTOMER_CASES[name][1]


@pytest.mark.parametrize("name", sorted(_CUSTOMER_CASES))
def test_sem_mesa_o_cliente_nao_toca_em_nada(name: str) -> None:
    world = World()
    use_case = world.use_cases()[name]
    for attribute in vars(use_case):
        if attribute != "_access":
            setattr(use_case, attribute, _Untouchable())

    with pytest.raises(TableNotAvailableError):
        use_case.execute(_CUSTOMER_CASES[name][0])


def _first_statement(name: str) -> str:
    """O valor da primeira instrução de `execute`, depois do docstring."""
    execute = World().use_cases()[name].execute
    tree = ast.parse(textwrap.dedent(inspect.getsource(execute)))
    function = next(node for node in ast.walk(tree) if isinstance(node, ast.FunctionDef))
    first = function.body[1]
    assert isinstance(first, ast.Expr | ast.Assign)
    return ast.unparse(first.value)
