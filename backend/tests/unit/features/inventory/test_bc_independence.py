"""Inventory só conhece identity, catalog e pos, cada um pela fachada e a partir de um adapter.

Identity pelo guard (ADR 9.2.0002), pelo fuso da unidade e pelos destinatários do aviso (ADR
9.7.0001); catalog pela leitura de produtos e pos pela venda do dia (ADR 0.0.0034).

O contrato `bc-independence` cobra o import; aqui se cobra que o contrato não foi afrouxado e
que o BC não nomeia o vocabulário de decisão de identity. A forma é a de scheduling.
"""

import ast
import configparser
import pathlib

import pytest

pytestmark = pytest.mark.unit

_REPO = pathlib.Path(__file__).resolve().parents[4]
_INVENTORY = _REPO / "src" / "restaurant_hub" / "features" / "inventory"
_FEATURES = "restaurant_hub.features."
_GUARD = "adapters/out/identity/local_access_guard.py"
_FACADE = "restaurant_hub.features.identity.application.facade"
_AUDIENCE = "adapters/out/identity/local_alert_audience.py"
_AUTHORS = "adapters/out/identity/local_author_names.py"
_PRODUCT_READ = "adapters/out/catalog/local_product_read_adapter.py"
_CATALOG_FACADE = "restaurant_hub.features.catalog.application.facade"
_TIMEZONE = "adapters/out/identity/local_unit_timezone_reader.py"
_SALES_READ = "adapters/out/pos/local_sales_read_adapter.py"
_POS_FACADE = "restaurant_hub.features.pos.application.facade"


def _trees() -> dict[str, ast.Module]:
    trees = {
        path.relative_to(_INVENTORY).as_posix(): ast.parse(path.read_text(encoding="utf-8"))
        for path in _INVENTORY.rglob("*.py")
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
        if module.startswith(_FEATURES) and not module.startswith(f"{_FEATURES}inventory")
    }

    assert neighbours == {
        (_GUARD, _FACADE),
        (_TIMEZONE, _FACADE),
        (_AUDIENCE, _FACADE),  # Stage 9.7
        (_AUTHORS, _FACADE),  # issue #437
        (_PRODUCT_READ, _CATALOG_FACADE),
        (_SALES_READ, _POS_FACADE),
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


def test_os_pares_suprimidos_sao_um_por_vizinho() -> None:
    parser = configparser.ConfigParser()
    parser.read(_REPO / ".importlinter", encoding="utf-8")
    contract = parser["importlinter:contract:bc-independence"]

    assert f"{_FEATURES}inventory" in contract["modules"].split()
    pairs = [line.strip() for line in contract["ignore_imports"].splitlines() if line.strip()]
    assert [pair for pair in pairs if "inventory" in pair] == [
        f"{_FEATURES}inventory.adapters.out.identity.* -> {_FACADE}",
        f"{_FEATURES}inventory.adapters.out.catalog.* -> {_CATALOG_FACADE}",
        f"{_FEATURES}inventory.adapters.out.pos.* -> {_POS_FACADE}",
    ]
