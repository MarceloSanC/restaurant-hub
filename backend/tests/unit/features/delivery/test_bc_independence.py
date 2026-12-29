"""Delivery só conhece identity e pos, e só pelas fachadas, em `adapters/out/` (ADR 12.2.0001).

O contrato `bc-independence` cobra o import; aqui se cobra que o contrato não foi afrouxado e
que o BC não nomeia o vocabulário de decisão de identity. A forma é a de scheduling.
"""

import ast
import configparser
import pathlib

import pytest

pytestmark = pytest.mark.unit

_REPO = pathlib.Path(__file__).resolve().parents[4]
_DELIVERY = _REPO / "src" / "restaurant_hub" / "features" / "delivery"
_FEATURES = "restaurant_hub.features."
_GUARD = "adapters/out/identity/local_access_guard.py"
_TIMEZONES = "adapters/out/identity/local_unit_timezone_reader.py"
_FACADE = "restaurant_hub.features.identity.application.facade"
# Stage 12.5 (ADR 12.5.0001): os pedidos do PDV.
_POS_ORDERS = "adapters/out/pos/local_pos_order_reader.py"
_POS_FACADE = "restaurant_hub.features.pos.application.facade"


def _trees() -> dict[str, ast.Module]:
    trees = {
        path.relative_to(_DELIVERY).as_posix(): ast.parse(path.read_text(encoding="utf-8"))
        for path in _DELIVERY.rglob("*.py")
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


def test_so_os_gateways_importam_vizinho_e_so_a_fachada() -> None:
    neighbours = {
        (name, module)
        for name, tree in _trees().items()
        for module in _imports(tree)
        if module.startswith(_FEATURES) and not module.startswith(f"{_FEATURES}delivery")
    }

    assert neighbours == {
        (_GUARD, _FACADE),
        (_TIMEZONES, _FACADE),
        (_POS_ORDERS, _POS_FACADE),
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


def test_os_pares_suprimidos_sao_os_das_fachadas() -> None:
    parser = configparser.ConfigParser()
    parser.read(_REPO / ".importlinter", encoding="utf-8")
    contract = parser["importlinter:contract:bc-independence"]

    assert f"{_FEATURES}delivery" in contract["modules"].split()
    pairs = [line.strip() for line in contract["ignore_imports"].splitlines() if line.strip()]
    assert [pair for pair in pairs if "delivery" in pair] == [
        f"{_FEATURES}delivery.adapters.out.identity.* -> {_FACADE}",
        f"{_FEATURES}delivery.adapters.out.pos.* -> {_POS_FACADE}",
    ]
