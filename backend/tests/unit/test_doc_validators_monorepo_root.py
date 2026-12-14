"""Os validadores de docs também varrem a raiz do monorepo (issue #288).

O `--repo` deles é o backend, e o `.claude/`, o `.github/` e os `.md` de entrada
moram um nível acima. Sem a varredura da raiz, os quatro passariam verdes sobre
as skills e o template de PR sem ter lido nenhum — o "verde por não ter olhado".
Numa árvore solta (sem `.git` no pai), nada de fora do repo entra.
"""

from __future__ import annotations

import importlib.util
import pathlib
import types

import pytest

pytestmark = pytest.mark.unit

_SCRIPTS = pathlib.Path(__file__).resolve().parents[2] / "scripts"
_CITATION_SCANNERS = (
    "check_adr_code_citations",
    "check_domain_citations",
    "check_roadmap_citations",
)


def _load(name: str) -> types.ModuleType:
    spec = importlib.util.spec_from_file_location(name, _SCRIPTS / f"{name}.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _monorepo(tmp_path: pathlib.Path, *, git: bool) -> pathlib.Path:
    root = tmp_path / "mono"
    backend = root / "backend"
    (backend / "docs").mkdir(parents=True)
    (backend / "docs" / "a.md").write_text("a\n", encoding="utf-8")
    skill = root / ".claude" / "skills" / "x"
    skill.mkdir(parents=True)
    (skill / "SKILL.md").write_text("x\n", encoding="utf-8")
    (root / ".github").mkdir()
    (root / ".github" / "PULL_REQUEST_TEMPLATE.md").write_text("pr\n", encoding="utf-8")
    (root / "CLAUDE.md").write_text("entrada\n", encoding="utf-8")
    if git:
        (root / ".git").mkdir()
    return backend


@pytest.mark.parametrize("name", _CITATION_SCANNERS)
def test_citation_scanner_reads_the_monorepo_root(tmp_path: pathlib.Path, name: str) -> None:
    gate = _load(name)
    backend = _monorepo(tmp_path, git=True)

    scanned = {gate._rel(path, backend) for path in gate.arquivos(backend)}

    assert {
        "docs/a.md",
        "../.claude/skills/x/SKILL.md",
        "../.github/PULL_REQUEST_TEMPLATE.md",
        "../CLAUDE.md",
    } <= scanned


@pytest.mark.parametrize("name", _CITATION_SCANNERS)
def test_citation_scanner_stays_inside_a_loose_tree(tmp_path: pathlib.Path, name: str) -> None:
    gate = _load(name)
    backend = _monorepo(tmp_path, git=False)

    assert gate.raiz_do_monorepo(backend) is None
    assert all(backend in path.parents for path in gate.arquivos(backend))


def test_docs_pointers_reads_the_monorepo_root(tmp_path: pathlib.Path) -> None:
    gate = _load("check_docs_pointers")
    backend = _monorepo(tmp_path, git=True)

    scanned = {
        path.relative_to(backend.parent).as_posix() for path in gate.normative_files(backend)
    }

    assert {
        "backend/docs/a.md",
        ".claude/skills/x/SKILL.md",
        ".github/PULL_REQUEST_TEMPLATE.md",
        "CLAUDE.md",
    } <= scanned


def test_docs_pointers_stays_inside_a_loose_tree(tmp_path: pathlib.Path) -> None:
    gate = _load("check_docs_pointers")
    backend = _monorepo(tmp_path, git=False)

    assert all(backend in path.parents for path in gate.normative_files(backend))
