"""Pos só conhece identity, e só pela fachada, a partir de `adapters/out/identity`.

O contrato `bc-independence` cobra o import; aqui se cobra que o contrato não foi afrouxado e
que o BC não nomeia o vocabulário de decisão de identity. A forma é a de scheduling.
"""

import ast
import configparser
import pathlib

import pytest

pytestmark = pytest.mark.unit

_REPO = pathlib.Path(__file__).resolve().parents[4]
_POS = _REPO / "src" / "restaurant_hub" / "features" / "pos"
_FEATURES = "restaurant_hub.features."
_GUARD = "adapters/out/identity/local_access_guard.py"
_TIMEZONES = "adapters/out/identity/local_unit_timezone_reader.py"
_AUTHORS = "adapters/out/identity/local_author_names.py"
_FACADE = "restaurant_hub.features.identity.application.facade"


def _trees() -> dict[str, ast.Module]:
    trees = {
        path.relative_to(_POS).as_posix(): ast.parse(path.read_text(encoding="utf-8"))
        for path in _POS.rglob("*.py")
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
        if module.startswith(_FEATURES) and not module.startswith(f"{_FEATURES}pos")
    }

    assert neighbours == {(_GUARD, _FACADE), (_TIMEZONES, _FACADE), (_AUTHORS, _FACADE)}


def test_nenhum_modulo_nomeia_papel_ou_permissao_de_identity() -> None:
    named = {
        name
        for name, tree in _trees().items()
        for node in ast.walk(tree)
        if (isinstance(node, ast.Name) and node.id in {"Role", "Permission"})
        or (isinstance(node, ast.alias) and node.name in {"Role", "Permission"})
    }

    assert named == set()


def test_pos_so_importa_pelo_guard_e_so_a_fachada_dele_e_importada() -> None:
    parser = configparser.ConfigParser()
    parser.read(_REPO / ".importlinter", encoding="utf-8")
    contract = parser["importlinter:contract:bc-independence"]

    assert f"{_FEATURES}pos" in contract["modules"].split()
    pairs = [line.strip() for line in contract["ignore_imports"].splitlines() if line.strip()]
    assert [pair for pair in pairs if "pos" in pair] == [
        f"{_FEATURES}pos.adapters.out.identity.* -> {_FACADE}",
        # Stage 9.6: a baixa do estoque lê a venda do dia.
        f"{_FEATURES}inventory.adapters.out.pos.* -> {_FEATURES}pos.application.facade",
        # Stage 10.5: a importação lê os produtos do PDV.
        f"{_FEATURES}catalog.adapters.out.pos.* -> {_FEATURES}pos.application.facade",
        # Stage 12.5: delivery lê os pedidos de entrega própria.
        f"{_FEATURES}delivery.adapters.out.pos.* -> {_FEATURES}pos.application.facade",
        # Stage 11.5: o pedido da mesa vai ao PDV.
        f"{_FEATURES}ordering.adapters.out.pos.* -> {_FEATURES}pos.application.facade",
    ]
