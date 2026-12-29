"""O hub só conhece os quatro vizinhos que lê, e só pela fachada de cada um (ADR 8.1.0001)."""

import ast
import configparser
import pathlib

import pytest

pytestmark = pytest.mark.unit

_REPO = pathlib.Path(__file__).resolve().parents[4]
_HUB = _REPO / "src" / "restaurant_hub" / "features" / "hub"
_FEATURES = "restaurant_hub.features."
_NEIGHBOURS = ("identity", "staff", "scheduling", "timeclock")


def _imports(path: pathlib.Path) -> set[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    return {n.module for n in ast.walk(tree) if isinstance(n, ast.ImportFrom) and n.module} | {
        alias.name for n in ast.walk(tree) if isinstance(n, ast.Import) for alias in n.names
    }


def test_cada_gateway_importa_so_a_fachada_do_seu_vizinho() -> None:
    edges = {
        (path.relative_to(_HUB).parent.as_posix(), module)
        for path in _HUB.rglob("*.py")
        for module in _imports(path)
        if module.startswith(_FEATURES) and not module.startswith(f"{_FEATURES}hub.")
    }

    assert edges == {
        (f"adapters/out/{name}", f"{_FEATURES}{name}.application.facade") for name in _NEIGHBOURS
    }


def test_o_hub_nao_fala_com_o_banco() -> None:
    """Ele só lê, e só pelos vizinhos: sem tabela, sem migration (ADR 8.1.0001)."""
    assert not (_HUB / "adapters" / "out" / "postgres").exists()
    assert not {
        module
        for path in _HUB.rglob("*.py")
        for module in _imports(path)
        if module.startswith("sqlalchemy")
    }


def test_os_pares_suprimidos_sao_os_quatro() -> None:
    parser = configparser.ConfigParser()
    parser.read(_REPO / ".importlinter", encoding="utf-8")
    contract = parser["importlinter:contract:bc-independence"]
    pairs = [line.strip() for line in contract["ignore_imports"].splitlines() if line.strip()]

    assert f"{_FEATURES}hub" in contract["modules"].split()
    assert [pair for pair in pairs if f"{_FEATURES}hub." in pair] == [
        f"{_FEATURES}hub.adapters.out.{name}.* -> {_FEATURES}{name}.application.facade"
        for name in _NEIGHBOURS
    ]
