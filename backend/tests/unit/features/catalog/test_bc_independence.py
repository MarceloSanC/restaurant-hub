"""A independência do BC catalog: só o guard e o leitor do PDV importam outro BC.

`lint-imports` prova que o contrato como está escrito passa; aqui se prova que ele não foi
afrouxado para catalog. A lista exata de pares é cobrada no teste de staff.
"""

import ast
import configparser
import pathlib

import pytest

pytestmark = pytest.mark.unit

_REPO_ROOT = pathlib.Path(__file__).resolve().parents[4]
_CATALOG = _REPO_ROOT / "src" / "restaurant_hub" / "features" / "catalog"
_FEATURES = "restaurant_hub.features."
_PROPRIO = _FEATURES + "catalog"
_GUARD = "adapters/out/identity/local_access_guard.py"
_FACHADA = _FEATURES + "identity.application.facade"
# Stage 10.5 (ADR 10.5.0001)
_LEITOR_DO_PDV = "adapters/out/pos/local_pos_product_reader.py"
_FACHADA_DE_POS = _FEATURES + "pos.application.facade"


def _vizinhos(codigo: str) -> set[str]:
    """Os módulos de outros BCs que o código importa."""
    alvos: set[str] = set()
    for no in ast.walk(ast.parse(codigo)):
        if isinstance(no, ast.ImportFrom) and no.module:
            alvos.add(no.module)
        elif isinstance(no, ast.Import):
            alvos.update(alias.name for alias in no.names)
    return {a for a in alvos if a.startswith(_FEATURES) and not a.startswith(_PROPRIO)}


def test_so_o_guard_e_o_leitor_do_pdv_importam_outro_bc_e_so_a_fachada() -> None:
    importadores = {
        arquivo.relative_to(_CATALOG).as_posix(): vizinhos
        for arquivo in _CATALOG.rglob("*.py")
        if (vizinhos := _vizinhos(arquivo.read_text(encoding="utf-8")))
    }
    assert importadores == {_GUARD: {_FACHADA}, _LEITOR_DO_PDV: {_FACHADA_DE_POS}}


def test_catalog_importa_por_dois_pares_e_so_a_fachada_dele_e_importada() -> None:
    parser = configparser.ConfigParser()
    parser.read(_REPO_ROOT / ".importlinter", encoding="utf-8")
    contrato = parser["importlinter:contract:bc-independence"]
    assert _PROPRIO in contrato["modules"].split()
    pares = [par for par in contrato["ignore_imports"].splitlines() if _PROPRIO in par]
    assert pares == [
        f"{_PROPRIO}.adapters.out.identity.* -> {_FACHADA}",
        # Stage 9.5: a ficha técnica lê o produto.
        f"{_FEATURES}inventory.adapters.out.catalog.* -> {_PROPRIO}.application.facade",
        # Stage 11.4: o pedido copia nome e preço do cardápio.
        f"{_FEATURES}ordering.adapters.out.catalog.* -> {_PROPRIO}.application.facade",
        f"{_PROPRIO}.adapters.out.pos.* -> {_FACHADA_DE_POS}",
    ]


def test_o_detector_ve_um_import_plantado() -> None:
    assert _vizinhos(f"from {_FEATURES}staff.application.facade import StaffReadFacade") == {
        _FEATURES + "staff.application.facade"
    }
