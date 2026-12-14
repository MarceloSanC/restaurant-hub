"""Invariantes do uv nos workflows: instalam pelo `uv.lock`, na versão da imagem.

Issue #265, dois achados.

Sem `--locked`, o `uv sync` reescreve no runner um lock defasado em relação ao
`pyproject.toml`, e o `lock-check` do `make check` confere o lock já reescrito e
passa: o PR que muda o pyproject e esquece o `uv lock` sai verde, com a suíte
rodando contra versões que não estão no lock commitado. `--frozen` também não
serve: usa o lock sem conferir.

A versão do uv vem do `Dockerfile` (`ghcr.io/astral-sh/uv:<versão>`). O
`setup-uv` dos workflows a repete (sem `version:` ele instala o `latest`), e o
`required-version` do `pyproject.toml` a usa como piso no host e na worktree:
uma mudança no formato do lock apareceria primeiro como divergência entre CI,
imagem e máquina local.
"""

from __future__ import annotations

import re
import tomllib
from pathlib import Path
from typing import Any

import pytest
import yaml

from tests._monorepo import BACKEND_ROOT, REPO_ROOT

DOCKERFILE = BACKEND_ROOT / "Dockerfile"
PYPROJECT = BACKEND_ROOT / "pyproject.toml"
WORKFLOWS = sorted((REPO_ROOT / ".github" / "workflows").glob("*.yml"))

# `uv sync` no início do comando (da linha ou depois de `&&`, `||`, `;`, `|`) e
# os argumentos dele até o próximo separador ou comentário.
_UV_SYNC = re.compile(r"(?:^|&&|\|\||;|\|)\s*uv\s+sync\b([^;&|#]*)")


def _steps(workflow: Path) -> list[dict[str, Any]]:
    parsed: dict[str, Any] = yaml.safe_load(workflow.read_text(encoding="utf-8"))
    return [step for job in parsed.get("jobs", {}).values() for step in job.get("steps", [])]


def _run_steps(workflow: Path) -> list[str]:
    return [step["run"] for step in _steps(workflow) if "run" in step]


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


def _image_uv_version() -> str:
    versions = re.findall(
        r"^COPY --from=ghcr\.io/astral-sh/uv:(\S+) ",
        DOCKERFILE.read_text(encoding="utf-8"),
        re.MULTILINE,
    )
    assert len(versions) == 1, f"versões do uv no Dockerfile: {versions}"
    return versions[0]


def test_setup_uv_dos_workflows_fixa_a_versao_da_imagem() -> None:
    """Todo `setup-uv` declara `version:` igual à tag do uv no `Dockerfile`."""
    image = _image_uv_version()
    setups = [
        (workflow.name, step.get("with", {}).get("version"))
        for workflow in WORKFLOWS
        for step in _steps(workflow)
        if str(step.get("uses", "")).startswith("astral-sh/setup-uv@")
    ]
    assert {"ci.yml", "mutation.yml"} <= {name for name, _ in setups}, f"setup-uv: {setups}"
    divergent = [(name, version) for name, version in setups if version != image]
    assert divergent == [], f"setup-uv fora da versão da imagem ({image}): {divergent}"


def test_required_version_do_pyproject_tem_a_imagem_como_piso() -> None:
    """O `[tool.uv] required-version` é `>=<versão da imagem>`."""
    config = tomllib.loads(PYPROJECT.read_text(encoding="utf-8"))
    required = config.get("tool", {}).get("uv", {}).get("required-version")
    assert required == f">={_image_uv_version()}"
