"""Invariantes do uv nos workflows: instalam pelo `uv.lock` (issue #265).

Sem `--locked`, o `uv sync` reescreve no runner um lock defasado em relação ao
`pyproject.toml`, e o `lock-check` do `make check` confere o lock já reescrito e
passa: o PR que muda o pyproject e esquece o `uv lock` sai verde, com a suíte
rodando contra versões que não estão no lock commitado. `--frozen` também não
serve: usa o lock sem conferir.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import pytest
import yaml

from tests._monorepo import REPO_ROOT

WORKFLOWS = sorted((REPO_ROOT / ".github" / "workflows").glob("*.yml"))

# `uv sync` no início do comando (da linha ou depois de `&&`, `||`, `;`, `|`) e
# os argumentos dele até o próximo separador ou comentário.
_UV_SYNC = re.compile(r"(?:^|&&|\|\||;|\|)\s*uv\s+sync\b([^;&|#]*)")


def _run_steps(workflow: Path) -> list[str]:
    parsed: dict[str, Any] = yaml.safe_load(workflow.read_text(encoding="utf-8"))
    return [
        step["run"]
        for job in parsed.get("jobs", {}).values()
        for step in job.get("steps", [])
        if "run" in step
    ]


def _uv_sync_calls(script: str) -> list[list[str]]:
    """Argumentos de cada `uv sync` de um `run:` (linhas continuadas unidas)."""
    return [
        match.group(1).split()
        for line in script.replace("\\\n", " ").splitlines()
        for match in _UV_SYNC.finditer(line)
    ]


def _workflow_uv_syncs() -> list[tuple[str, list[str]]]:
    return [
        (workflow.name, call)
        for workflow in WORKFLOWS
        for script in _run_steps(workflow)
        for call in _uv_sync_calls(script)
    ]


def test_todo_uv_sync_dos_workflows_usa_locked() -> None:
    """Todo `uv sync` de um workflow tem `--locked`."""
    calls = _workflow_uv_syncs()
    installers = {name for name, _ in calls}
    assert {"ci.yml", "mutation.yml"} <= installers, f"workflows que instalam: {installers}"
    unlocked = [(name, call) for name, call in calls if "--locked" not in call]
    assert unlocked == [], f"`uv sync` sem --locked: {unlocked}"


@pytest.mark.parametrize(
    ("script", "expected"),
    [
        ("uv sync --locked --extra dev", [["--locked", "--extra", "dev"]]),
        ("make x && uv sync --extra dev", [["--extra", "dev"]]),
        ("uv sync \\\n  --extra dev\nuv run pytest", [["--extra", "dev"]]),
        ("echo uv sync; uv run pytest  # uv sync", []),
    ],
)
def test_uv_sync_calls_acha_cada_chamada(script: str, expected: list[list[str]]) -> None:
    """O parser não deixa escapar `uv sync` encadeado ou continuado em outra linha."""
    assert _uv_sync_calls(script) == expected
