"""Só o `LedgerWriter` escreve no livro (L-SE7): por ele todo lançamento avisa.

A varredura é por AST sobre `src/`: um repositório novo que insira direto em `stock_entries`
gravaria sem erro nenhum, e o aviso de reposição não sairia para aquele tipo de lançamento.
"""

import ast
import pathlib
import re

import pytest

pytestmark = pytest.mark.unit

_SRC = pathlib.Path(__file__).resolve().parents[5] / "src" / "restaurant_hub"
_WRITER = "features/inventory/adapters/out/postgres/ledger_writer.py"
_TABLE = "stock_entries"
_WRITES = {"insert", "update", "delete"}
_RAW_WRITE = re.compile(rf"(insert\s+into|update|delete\s+from)\s+\"?{_TABLE}\b", re.IGNORECASE)


def _names_of_table(tree: ast.AST) -> set[str]:
    """O nome da tabela no módulo, com os apelidos de `import … as` e de atribuição."""
    names = {_TABLE}
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom):
            names |= {a.asname for a in node.names if a.name == _TABLE and a.asname}
        elif isinstance(node, ast.Assign) and _is_table(node.value, names):
            names |= {t.id for t in node.targets if isinstance(t, ast.Name)}
    return names


def _is_table(node: ast.AST, names: set[str]) -> bool:
    """`stock_entries` ou `tables.stock_entries`."""
    return (isinstance(node, ast.Name) and node.id in names) or (
        isinstance(node, ast.Attribute) and node.attr == _TABLE
    )


def _writes(source: str) -> bool:
    tree = ast.parse(source)
    names = _names_of_table(tree)
    for node in ast.walk(tree):
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            if _RAW_WRITE.search(node.value):
                return True
        elif isinstance(node, ast.Call):
            called = node.func
            method = called.attr if isinstance(called, ast.Attribute) else None
            if method in _WRITES and _is_table(called.value, names):  # type: ignore[attr-defined]
                return True
            name = called.id if isinstance(called, ast.Name) else method
            if name in _WRITES and any(_is_table(arg, names) for arg in node.args):
                return True
    return False


def test_so_o_ledger_writer_escreve_no_livro() -> None:
    writers = {
        path.relative_to(_SRC).as_posix()
        for path in _SRC.rglob("*.py")
        if _writes(path.read_text(encoding="utf-8"))
    }

    assert writers == {_WRITER}, (
        "lance pelo `LedgerWriter`: `with self._ledger.transaction() as ledger: ledger.append(…)`"
    )


@pytest.mark.parametrize(
    "source",
    [
        "connection.execute(stock_entries.insert(), rows)",
        "connection.execute(tables.stock_entries.insert())",
        "connection.execute(insert(stock_entries).values(row))",
        "connection.execute(sa.insert(tables.stock_entries))",
        "from t import stock_entries as book\nbook.insert()",
        "book = stock_entries\nbook.update()",
        "stock_entries.delete()",
        'text("INSERT INTO stock_entries VALUES (1)")',
    ],
)
def test_a_varredura_ve_cada_forma_de_escrever(source: str) -> None:
    assert _writes(source)


@pytest.mark.parametrize(
    "source",
    ["select(stock_entries.c.number)", "recipes.insert()", 'Table("stock_entries", metadata)'],
)
def test_a_varredura_nao_acusa_leitura_nem_outra_tabela(source: str) -> None:
    assert not _writes(source)
