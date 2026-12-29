"""Nenhum módulo exporta planilha sem neutralizar fórmula (ADR 10.1.0002 §4).

Nome de produto, de funcionário e observação são texto digitado ou importado, guardado como veio.
Numa planilha, o que começa por `=`, `+`, `-` ou `@` é executado como fórmula. Hoje nada em `src/`
grava planilha. O primeiro exportador reprova aqui: ele neutraliza as células de texto, prova isso
no teste dele, e só então entra em `_EXPORTERS`.
"""

import ast
import pathlib

import pytest

pytestmark = pytest.mark.unit

_SRC = pathlib.Path(__file__).resolve().parents[2] / "src" / "restaurant_hub"

_WRITERS = {"writer", "DictWriter"}
_SPREADSHEET_LIBRARIES = {"openpyxl", "xlsxwriter", "xlwt", "pandas", "odf"}
_EXPORTERS: frozenset[str] = frozenset()


def _exports_spreadsheet(source: str) -> bool:
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            if any(alias.name.split(".")[0] in _SPREADSHEET_LIBRARIES for alias in node.names):
                return True
        elif isinstance(node, ast.ImportFrom):
            package = (node.module or "").split(".")[0]
            if package in _SPREADSHEET_LIBRARIES:
                return True
            if package == "csv" and any(alias.name in _WRITERS for alias in node.names):
                return True
        elif (
            isinstance(node, ast.Attribute)
            and node.attr in _WRITERS
            and isinstance(node.value, ast.Name)
            and node.value.id == "csv"
        ) or (
            isinstance(node, ast.keyword)
            and node.arg == "media_type"
            and isinstance(node.value, ast.Constant)
            and node.value.value == "text/csv"
        ):
            return True
    return False


@pytest.mark.parametrize(
    ("source", "exports"),
    [
        ("import csv\ncsv.writer(f)", True),
        ("from csv import DictWriter", True),
        ("import openpyxl.workbook", True),
        ("from xlsxwriter import Workbook", True),
        ("Response(content=x, media_type='text/csv')", True),
        ("import csv\ncsv.reader(f)", False),
        ("Response(content=x, media_type='application/json')", False),
    ],
)
def test_o_detector_reconhece_quem_grava(source: str, exports: bool) -> None:
    assert _exports_spreadsheet(source) is exports


def test_so_exporta_planilha_quem_neutraliza() -> None:
    modules = {
        path.relative_to(_SRC).as_posix(): path.read_text(encoding="utf-8")
        for path in _SRC.rglob("*.py")
    }
    assert "features/pos/application/use_cases/_sales_file.py" in modules

    assert {name for name, source in modules.items() if _exports_spreadsheet(source)} == _EXPORTERS
