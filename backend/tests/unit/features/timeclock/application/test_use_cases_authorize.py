"""Todo use case de timeclock autoriza o alvo do command antes de qualquer outra coisa.

A propriedade é por use case, e não por representante: a tabela é cobrada contra a pasta.
"""

import ast
import inspect
import pathlib
import textwrap
from collections.abc import Callable
from typing import Any

import pytest

from restaurant_hub.features.timeclock.application.dtos.commands import (
    LinkClockPersonCommand,
    SyncTimeRecordsCommand,
    UnlinkClockPersonCommand,
    UpdateTolerancesCommand,
)
from restaurant_hub.features.timeclock.application.dtos.queries import (
    GetAttendanceQuery,
    GetTolerancesQuery,
    ListClockPeopleQuery,
)
from restaurant_hub.features.timeclock.application.use_cases import get_attendance
from tests.fakes.features.timeclock.in_memory_access_guard import FakeAuthorizationRejected
from tests.unit.features.timeclock.application.support import (
    ANA,
    CLOCK,
    MONDAY,
    REF_ANA,
    T1,
    U1,
    World,
    punch,
)

pytestmark = pytest.mark.unit

_ATTENDANCE = "authorize(manage_attendance,t1,u1)"
_STAFF = "authorize(manage_staff,t1,u1)"
_TENANT = "authorize_tenant(manage_tenant,t1)"

_CASES: dict[str, tuple[Callable[[Any], Any], str]] = {
    "get_attendance": (lambda a: GetAttendanceQuery(a, T1, U1, MONDAY, MONDAY), _ATTENDANCE),
    "get_tolerances": (lambda a: GetTolerancesQuery(a, T1), _TENANT),
    "link_clock_person": (lambda a: LinkClockPersonCommand(a, T1, U1, ANA, REF_ANA), _STAFF),
    "list_clock_people": (lambda a: ListClockPeopleQuery(a, T1, U1), _STAFF),
    "sync_time_records": (lambda a: SyncTimeRecordsCommand(a, T1, U1, CLOCK), _ATTENDANCE),
    "unlink_clock_person": (lambda a: UnlinkClockPersonCommand(a, T1, U1, ANA), _STAFF),
    "update_tolerances": (lambda a: UpdateTolerancesCommand(a, T1, 10, 10), _TENANT),
}


class _Untouchable:
    """Port de dados, fonte externa ou relógio: qualquer uso antes da decisão é defeito."""

    def __getattr__(self, name: str) -> object:
        raise AssertionError(f"tocou {name!r} antes da autorização")


def test_a_tabela_cobre_a_pasta_inteira() -> None:
    folder = pathlib.Path(inspect.getfile(get_attendance)).parent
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
    world.fill(punch(1, "2026-12-21T15:58"))
    if name in {"link_clock_person", "unlink_clock_person"}:
        world.use_cases()["sync_time_records"].execute(
            SyncTimeRecordsCommand(world.actor, T1, U1, CLOCK)
        )
    if name == "unlink_clock_person":
        world.use_cases()["link_clock_person"].execute(
            LinkClockPersonCommand(world.actor, T1, U1, ANA, REF_ANA)
        )
    world.guard.calls.clear()

    world.use_cases()[name].execute(_CASES[name][0](world.actor))

    assert world.guard.calls == [_CASES[name][1]]


@pytest.mark.parametrize(
    ("name", "request_of"),
    [
        (
            "link_clock_person",
            lambda a: LinkClockPersonCommand(a, T1, U1, ANA, REF_ANA, before_first_punch=True),
        ),
        (
            "list_clock_people",
            lambda a: ListClockPeopleQuery(a, T1, U1, include_never_punched=True),
        ),
    ],
)
def test_quem_nunca_marcou_exige_tambem_o_restaurante_inteiro(
    name: str, request_of: Callable[[Any], Any]
) -> None:
    world = World()
    world.guard.tenant_grants.clear()
    use_case = world.use_cases()[name]
    for attribute in vars(use_case):
        if attribute != "_guard":
            setattr(use_case, attribute, _Untouchable())

    with pytest.raises(FakeAuthorizationRejected):
        use_case.execute(request_of(world.actor))

    assert world.guard.calls == [_STAFF, _TENANT]


@pytest.mark.parametrize("name", sorted(_CASES))
def test_a_primeira_instrucao_de_execute_e_o_guard(name: str) -> None:
    execute = World().use_cases()[name].execute
    tree = ast.parse(textwrap.dedent(inspect.getsource(execute)))
    function = next(node for node in ast.walk(tree) if isinstance(node, ast.FunctionDef))
    first = next(
        node
        for node in function.body
        if not (isinstance(node, ast.Expr) and isinstance(node.value, ast.Constant))
    )

    assert isinstance(first, ast.Expr | ast.Assign)
    assert ast.unparse(first.value).startswith("self._guard.authorize")
