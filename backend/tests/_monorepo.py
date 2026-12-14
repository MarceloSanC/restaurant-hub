"""As duas raízes do monorepo para os testes (issue #288).

O backend vive em `backend/` e o harness do repositório (`.github/`, `.claude/`,
`.githooks/`, `.gitattributes`) na raiz do git, um nível acima. Teste que lê
arquivo do backend usa `BACKEND_ROOT`; teste que lê arquivo da raiz usa
`REPO_ROOT`.

`REPO_ROOT` é o primeiro ancestral com `.git` (diretório no checkout principal,
arquivo numa worktree), e não `BACKEND_ROOT.parent`: na corrida de mutação a
suíte roda de `backend/mutants/`, onde o pai da cópia é `backend/`. Subindo até
o `.git`, a raiz é a mesma dentro e fora da corrida, e o mutmut não precisa
copiar nada de fora do backend. Sem `.git` acima (o backend sozinho num
contêiner), vale o pai de `BACKEND_ROOT`.
"""

from __future__ import annotations

from pathlib import Path

BACKEND_ROOT = Path(__file__).resolve().parents[1]


def repo_root(start: Path) -> Path:
    """O primeiro ancestral de `start` (inclusive) que tem `.git`; sem ele, o pai de `start`."""
    for candidate in (start, *start.parents):
        if (candidate / ".git").exists():
            return candidate
    return start.parent


REPO_ROOT = repo_root(BACKEND_ROOT)
