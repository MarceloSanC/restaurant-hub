"""Ordering só conhece identity, catalog, billing e pos, e só pela fachada de cada um.

ADRs 11.1.0002, 11.4.0001, 13.4.0001 e 11.5.0001.

O contrato `bc-independence` cobra o import; aqui se cobra que o contrato não foi afrouxado e
que o BC não nomeia o vocabulário de decisão de identity. A forma é a de scheduling.
"""

import ast
import configparser
import pathlib

import pytest

pytestmark = pytest.mark.unit

_REPO = pathlib.Path(__file__).resolve().parents[4]
_ORDERING = _REPO / "src" / "restaurant_hub" / "features" / "ordering"
_FEATURES = "restaurant_hub.features."
_GUARD = "adapters/out/identity/local_access_guard.py"
_FACADE = "restaurant_hub.features.identity.application.facade"
_MODULES = "adapters/out/identity/local_module_switch.py"
_AUTHORS = "adapters/out/identity/local_author_names.py"
_MENU = "adapters/out/catalog/local_menu.py"
_CATALOG_FACADE = "restaurant_hub.features.catalog.application.facade"
_PERMIT = "adapters/out/billing/local_write_permit.py"
_BILLING_FACADE = "restaurant_hub.features.billing.application.facade"
_CODES = "adapters/out/catalog/local_product_codes.py"
_TILL = "adapters/out/pos/local_till.py"
_POS_FACADE = "restaurant_hub.features.pos.application.facade"


def _trees() -> dict[str, ast.Module]:
    trees = {
        path.relative_to(_ORDERING).as_posix(): ast.parse(path.read_text(encoding="utf-8"))
        for path in _ORDERING.rglob("*.py")
    }
    assert _GUARD in trees, "a descoberta de módulos quebrou"
    return trees


def _imports(tree: ast.AST) -> set[str]:
    found: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.module:
            found.add(node.module)
        elif isinstance(node, ast.Import):
            found.update(alias.name for alias in node.names)
    return found


def test_so_os_adapters_nomeados_importam_vizinho_e_so_a_fachada() -> None:
    neighbours = {
        (name, module)
        for name, tree in _trees().items()
        for module in _imports(tree)
        if module.startswith(_FEATURES) and not module.startswith(f"{_FEATURES}ordering")
    }

    assert neighbours == {
        (_GUARD, _FACADE),
        (_MODULES, _FACADE),
        (_AUTHORS, _FACADE),  # issue #437
        (_MENU, _CATALOG_FACADE),
        (_PERMIT, _BILLING_FACADE),
        (_CODES, _CATALOG_FACADE),
        (_TILL, _POS_FACADE),
    }


def test_nenhum_modulo_nomeia_papel_ou_permissao_de_identity() -> None:
    named = {
        name
        for name, tree in _trees().items()
        for node in ast.walk(tree)
        if (isinstance(node, ast.Name) and node.id in {"Role", "Permission"})
        or (isinstance(node, ast.alias) and node.name in {"Role", "Permission"})
    }

    assert named == set()


def test_os_pares_suprimidos_sao_os_das_quatro_fachadas() -> None:
    parser = configparser.ConfigParser()
    parser.read(_REPO / ".importlinter", encoding="utf-8")
    contract = parser["importlinter:contract:bc-independence"]

    assert f"{_FEATURES}ordering" in contract["modules"].split()
    pairs = [line.strip() for line in contract["ignore_imports"].splitlines() if line.strip()]
    assert [pair for pair in pairs if "ordering" in pair] == [
        f"{_FEATURES}ordering.adapters.out.identity.* -> {_FACADE}",
        f"{_FEATURES}ordering.adapters.out.catalog.* -> {_CATALOG_FACADE}",
        f"{_FEATURES}ordering.adapters.out.billing.* -> {_BILLING_FACADE}",
        f"{_FEATURES}ordering.adapters.out.pos.* -> {_POS_FACADE}",
    ]
