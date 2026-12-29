"""Todo use case de delivery autoriza o alvo do command antes de qualquer outra coisa.

A tabela é cobrada contra a pasta. `erase_customer_data` é a exclusão registrada no ADR
12.1.0002: rotina do sistema, sem ator, sem rota e sem dado na resposta. Os dois do entregador não
têm ator: a primeira instrução deles é a do link (ADR 12.4.0001).
"""

import ast
import inspect
import pathlib
import textwrap
from collections.abc import Callable
from typing import Any

import pytest

from restaurant_hub.features.delivery.application.dtos.commands import (
    CancelRunCommand,
    CompleteDeliveryCommand,
    CourierCredential,
    CreateCourierCommand,
    CreateDeliveryCommand,
    CreateRunCommand,
    DepartRunCommand,
    DispatchDeliveryCommand,
    FailDeliveryCommand,
    IssueCourierLinkCommand,
    PlannedStop,
    RecordCourierOutcomeCommand,
    RecordStopOutcomeCommand,
    RevokeCourierLinkCommand,
    UpdateCourierCommand,
    UpdateDeliveryCommand,
    UpdateRunCommand,
)
from restaurant_hub.features.delivery.application.dtos.pos_import import ImportPosOrdersCommand
from restaurant_hub.features.delivery.application.dtos.queries import (
    GetCourierLinkQuery,
    GetCourierRunQuery,
    GetRunQuery,
    ListCouriersQuery,
    ListDeliveriesQuery,
    ListRunsQuery,
)
from restaurant_hub.features.delivery.application.errors import CourierLinkNotAvailableError
from restaurant_hub.features.delivery.application.use_cases import create_courier
from restaurant_hub.features.delivery.domain.value_objects.delivery_status import (
    NotDeliveredReason,
)
from restaurant_hub.features.delivery.domain.value_objects.identifiers import (
    CourierId,
    DeliveryId,
    RunId,
)
from tests.fakes.features.delivery.in_memory_access_guard import FakeAuthorizationRejected
from tests.unit.features.delivery.application.support import DETAILS, World
from tests.unit.features.delivery.domain.support import T1, U1

pytestmark = pytest.mark.unit

_EXCLUDED = {"erase_customer_data"}
_C1, _D1, _R1 = CourierId("c1"), DeliveryId("d1"), RunId("r1")

_CASES: dict[str, Callable[[Any], Any]] = {
    "create_courier": lambda a: CreateCourierCommand(a, T1, U1, "Bia", "11 90000-0000"),
    "update_courier": lambda a: UpdateCourierCommand(
        a, T1, U1, _C1, "Bia", "11 90000-0000", False, 1
    ),
    "list_couriers": lambda a: ListCouriersQuery(a, T1, U1, True),
    "create_delivery": lambda a: CreateDeliveryCommand(a, T1, U1, DETAILS),
    "update_delivery": lambda a: UpdateDeliveryCommand(a, T1, U1, _D1, DETAILS, 1),
    "dispatch_delivery": lambda a: DispatchDeliveryCommand(a, T1, U1, _D1, _C1, 1),
    "complete_delivery": lambda a: CompleteDeliveryCommand(a, T1, U1, _D1, 2),
    "fail_delivery": lambda a: FailDeliveryCommand(a, T1, U1, _D1, NotDeliveredReason.OTHER, 1),
    "list_deliveries": lambda a: ListDeliveriesQuery(a, T1, U1, None),
    "create_run": lambda a: CreateRunCommand(a, T1, U1, _C1, (PlannedStop(_D1, 1),)),
    "update_run": lambda a: UpdateRunCommand(a, T1, U1, _R1, _C1, (), 1),
    "depart_run": lambda a: DepartRunCommand(a, T1, U1, _R1, 1),
    "cancel_run": lambda a: CancelRunCommand(a, T1, U1, _R1, 1),
    "record_stop_outcome": lambda a: RecordStopOutcomeCommand(a, T1, U1, _R1, _D1, None),
    "get_run": lambda a: GetRunQuery(a, T1, U1, _R1),
    "list_runs": lambda a: ListRunsQuery(a, T1, U1, None),
    "issue_courier_link": lambda a: IssueCourierLinkCommand(a, T1, U1, _R1),
    "get_courier_link": lambda a: GetCourierLinkQuery(a, T1, U1, _R1),
    "revoke_courier_link": lambda a: RevokeCourierLinkCommand(a, T1, U1, _R1),
    "import_pos_orders": lambda a: ImportPosOrdersCommand(a, T1, U1, None),
}
_ON_A_RUN = {
    "update_run",
    "depart_run",
    "cancel_run",
    "record_stop_outcome",
    "get_run",
    "issue_courier_link",
    "get_courier_link",
    "revoke_courier_link",
}

_NO_LINK = CourierCredential(token="segredo-do-link", origin="10.0.0.1")

# Os que não têm login, com o que a primeira instrução tem de ser. Um a mais aqui é uma rota
# pública nova, e pede ADR.
_COURIER_CASES: dict[str, tuple[object, str]] = {
    "get_courier_run": (GetCourierRunQuery(_NO_LINK), "self._access.admit(query.credential)"),
    "record_courier_outcome": (
        RecordCourierOutcomeCommand(_NO_LINK, _D1, None),
        "self._access.admit(command.credential, settling=True)",
    ),
}


class _Untouchable:
    """Port de dados, relógio ou gerador de id: qualquer uso antes da decisão é defeito."""

    def __getattr__(self, name: str) -> object:
        raise AssertionError(f"tocou {name!r} antes da autorização")


def test_a_tabela_cobre_a_pasta_inteira_menos_a_exclusao_registrada() -> None:
    folder = pathlib.Path(inspect.getfile(create_courier)).parent
    modules = {path.stem for path in folder.glob("*.py") if not path.stem.startswith("_")}

    assert modules - _EXCLUDED == set(_CASES) | set(_COURIER_CASES) == set(World().use_cases())
    assert not set(_CASES) & set(_COURIER_CASES)
    assert modules >= _EXCLUDED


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
    if name == "complete_delivery":
        world.use_cases()["dispatch_delivery"].execute(_CASES["dispatch_delivery"](world.actor))
        world.guard.calls.clear()
    if name in _ON_A_RUN:
        world.plan_run(departed=name == "record_stop_outcome")

    world.use_cases()[name].execute(_CASES[name](world.actor))

    assert world.guard.calls == ["authorize(manage_deliveries,t1,u1)"]


@pytest.mark.parametrize("name", sorted(_CASES))
def test_a_primeira_instrucao_de_execute_e_o_guard(name: str) -> None:
    assert _first_statement(name).startswith("self._guard.authorize")


@pytest.mark.parametrize("name", sorted(_COURIER_CASES))
def test_a_primeira_instrucao_do_entregador_e_o_link(name: str) -> None:
    assert _first_statement(name) == _COURIER_CASES[name][1]


@pytest.mark.parametrize("name", sorted(_COURIER_CASES))
def test_sem_link_o_entregador_nao_toca_em_nada(name: str) -> None:
    use_case = World().use_cases()[name]
    for attribute in vars(use_case):
        if attribute != "_access":
            setattr(use_case, attribute, _Untouchable())

    with pytest.raises(CourierLinkNotAvailableError):
        use_case.execute(_COURIER_CASES[name][0])
    assert _NO_LINK.token not in repr(_COURIER_CASES[name][0])


def _first_statement(name: str) -> str:
    """O valor da primeira instrução de `execute`, depois do docstring."""
    execute = World().use_cases()[name].execute
    tree = ast.parse(textwrap.dedent(inspect.getsource(execute)))
    function = next(node for node in ast.walk(tree) if isinstance(node, ast.FunctionDef))
    first = function.body[1]
    assert isinstance(first, ast.Expr | ast.Assign)
    return ast.unparse(first.value)


@pytest.mark.parametrize("name", sorted(_CASES))
def test_o_repr_do_pedido_nao_mostra_dado_pessoal(name: str) -> None:
    """ADR 12.1.0002 — o command é o primeiro objeto que alguém poria num log."""
    shown = repr(_CASES[name](World().actor))

    for secret in ("Ana", "Rua B", "90000", "cebola", "Bia"):
        assert secret not in shown
