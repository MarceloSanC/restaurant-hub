"""Billing só conhece identity, e só pela fachada, a partir de `adapters/out/identity`.

O contrato `bc-independence` cobra o import; aqui se cobra que o BC não nomeia o vocabulário de
decisão de identity e que o par suprimido é um só (ADR 13.2.0001). A forma é a de inventory.
"""

import ast
import configparser
import pathlib

import pytest

pytestmark = pytest.mark.unit

_REPO = pathlib.Path(__file__).resolve().parents[4]
_BILLING = _REPO / "src" / "restaurant_hub" / "features" / "billing"
_FEATURES = "restaurant_hub.features."
_FACADE = "restaurant_hub.features.identity.application.facade"
_GUARD = "adapters/out/identity/local_access_guard.py"
_DIRECTORY = "adapters/out/identity/local_restaurant_directory.py"
_ACCOUNTS = "adapters/out/identity/local_owner_accounts.py"


def _trees() -> dict[str, ast.Module]:
    trees = {
        path.relative_to(_BILLING).as_posix(): ast.parse(path.read_text(encoding="utf-8"))
        for path in _BILLING.rglob("*.py")
    }
    assert {_GUARD, _DIRECTORY, _ACCOUNTS} <= set(trees), "a descoberta de módulos quebrou"
    return trees


def _imports(tree: ast.AST) -> set[str]:
    found: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.module:
            found.add(node.module)
        elif isinstance(node, ast.Import):
            found.update(alias.name for alias in node.names)
    return found


def test_so_os_adapters_de_identity_importam_vizinho_e_so_a_fachada() -> None:
    neighbours = {
        (name, module)
        for name, tree in _trees().items()
        for module in _imports(tree)
        if module.startswith(_FEATURES) and not module.startswith(f"{_FEATURES}billing")
    }

    assert neighbours == {(name, _FACADE) for name in (_GUARD, _DIRECTORY, _ACCOUNTS)}


def test_nenhum_modulo_nomeia_papel_ou_permissao_de_identity() -> None:
    named = {
        name
        for name, tree in _trees().items()
        for node in ast.walk(tree)
        if (isinstance(node, ast.Name) and node.id in {"Role", "Permission"})
        or (isinstance(node, ast.alias) and node.name in {"Role", "Permission"})
    }

    assert named == set()


def test_os_pares_suprimidos_sao_por_fachada() -> None:
    parser = configparser.ConfigParser()
    parser.read(_REPO / ".importlinter", encoding="utf-8")
    contract = parser["importlinter:contract:bc-independence"]

    assert f"{_FEATURES}billing" in contract["modules"].split()
    pairs = [line.strip() for line in contract["ignore_imports"].splitlines() if line.strip()]
    assert [pair for pair in pairs if "billing" in pair] == [
        f"{_FEATURES}billing.adapters.out.identity.* -> {_FACADE}",
        # Ordering pergunta se o restaurante pode gravar (ADR 11.4.0001).
        f"{_FEATURES}ordering.adapters.out.billing.* -> {_FEATURES}billing.application.facade",
    ]
