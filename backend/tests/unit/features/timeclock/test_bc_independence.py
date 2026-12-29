"""Timeclock só conhece os três vizinhos que lê, e só pela fachada de cada um (ADR 7.4.0002).

O contrato `bc-independence` cobra o import; aqui se cobra que o contrato não foi afrouxado,
que cada vizinho entra por **um** pacote, e que o BC não nomeia o vocabulário de decisão deles.
"""

import ast
import configparser
import pathlib

import pytest

pytestmark = pytest.mark.unit

_REPO = pathlib.Path(__file__).resolve().parents[4]
_TIMECLOCK = _REPO / "src" / "restaurant_hub" / "features" / "timeclock"
_FEATURES = "restaurant_hub.features."
_IDENTITY = "adapters/out/identity"
_EDGES = {
    (f"{_IDENTITY}/local_access_guard.py", f"{_FEATURES}identity.application.facade"),
    (f"{_IDENTITY}/local_unit_timezone.py", f"{_FEATURES}identity.application.facade"),
    ("adapters/out/staff/local_staff_read_adapter.py", f"{_FEATURES}staff.application.facade"),
    (
        "adapters/out/scheduling/local_schedule_read_adapter.py",
        f"{_FEATURES}scheduling.application.facade",
    ),
}


def _trees() -> dict[str, ast.Module]:
    return {
        path.relative_to(_TIMECLOCK).as_posix(): ast.parse(path.read_text(encoding="utf-8"))
        for path in _TIMECLOCK.rglob("*.py")
    }


def _imports(tree: ast.AST) -> set[str]:
    found: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.module:
            found.add(node.module)
        elif isinstance(node, ast.Import):
            found.update(alias.name for alias in node.names)
    return found


def test_cada_gateway_importa_so_a_fachada_do_seu_vizinho() -> None:
    neighbours = {
        (name, module)
        for name, tree in _trees().items()
        for module in _imports(tree)
        if module.startswith(_FEATURES) and not module.startswith(f"{_FEATURES}timeclock")
    }

    assert neighbours == _EDGES


def test_nenhum_modulo_nomeia_papel_permissao_ou_a_escala_por_dentro() -> None:
    forbidden = {"Role", "Permission", "Schedule", "Employee"}
    named = {
        name
        for name, tree in _trees().items()
        for node in ast.walk(tree)
        if (isinstance(node, ast.Name) and node.id in forbidden)
        or (isinstance(node, ast.alias) and node.name in forbidden)
    }

    assert named == set()


def test_os_pares_suprimidos_sao_os_tres() -> None:
    """Do lado que importa. Quem lê timeclock é o hub, cobrado no teste dele."""
    parser = configparser.ConfigParser()
    parser.read(_REPO / ".importlinter", encoding="utf-8")
    contract = parser["importlinter:contract:bc-independence"]

    assert f"{_FEATURES}timeclock" in contract["modules"].split()
    pairs = [line.strip() for line in contract["ignore_imports"].splitlines() if line.strip()]
    assert [pair for pair in pairs if pair.startswith(f"{_FEATURES}timeclock.")] == [
        f"{_FEATURES}timeclock.adapters.out.{neighbour}.* -> "
        f"{_FEATURES}{neighbour}.application.facade"
        for neighbour in ("identity", "staff", "scheduling")
    ]
