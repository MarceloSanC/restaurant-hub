# CLAUDE.md — restaurant-hub (monorepo)

**Restaurant Hub** — SaaS modular de gestão de restaurantes: escala, estoque, pedidos e hub de
análise. Um repositório, duas stacks independentes
([ADR 0.0.0028](backend/docs/adr/0_0_0028-monorepo-with-backend-and-frontend-stacks.md)):

| Stack | Pasta | O que é | Entrada | Gate |
|---|---|---|---|---|
| backend | `backend/` | API FastAPI multi-tenant, hexagonal, Python 3.12 | [`backend/CLAUDE.md`](backend/CLAUDE.md) | `make check` (em `backend/`) |
| frontend | `frontend/` | SPA React 19 + TypeScript + Vite | [`frontend/CLAUDE.md`](frontend/CLAUDE.md) | `npm run check` (em `frontend/`) |

**Antes de qualquer tarefa, identifique a stack e leia o `CLAUDE.md` dela por inteiro.** Tarefa que
toca as duas (contrato HTTP, por exemplo) ou o harness da raiz: leia os dois. Como trabalhar numa
tarefa: [`backend/docs/COMO-TRABALHAMOS.md`](backend/docs/COMO-TRABALHAMOS.md).

## Caminhos

Referências a `docs/`, `scripts/`, `src/`, `tests/`, `Makefile` e `package.json` dentro do
`CLAUDE.md`, dos docs e das skills de uma stack são relativas àquela stack. Recursos citados por uma
skill são relativos à pasta do `SKILL.md`. As skills de `.claude/skills/` são de uma stack (as do
frontend estão listadas abaixo; as demais são do backend) e citam caminhos relativos a ela; os
subagentes de `.claude/agents/` citam o caminho a partir da raiz (`backend/docs/...`). Comandos de
cada stack rodam dentro da pasta dela.

## O que mora na raiz

- `.github/` — CI com um job por stack (`backend`, `frontend`), os dois em todo PR, sem filtro de
  `paths`; `docker-build.yml` e `mutation.yml` são do backend.
- `.claude/` — hooks, subagentes e skills das duas stacks (as do frontend: `frontend-architecture`,
  `shadcn`, `tailwind-v4`, `web-design-guidelines`, `frontend-design`, `composition-patterns`,
  `react-best-practices`). Os hooks são Python, conferidos pelo `make check` do backend.
- `.pre-commit-config.yaml` — hooks do git do repositório inteiro: o `commit-msg` vale para as duas
  stacks; os de ferramenta conferem o backend. Instalados pelo `make setup` do backend, no
  checkout principal.
- `.gitattributes` (o único do repositório), `.gitignore`, `ruff.toml` (os hooks de `.claude/`
  herdam o ruff do backend).

## Títulos de issue e PR

Todo título de issue e de PR começa pela stack, antes do tipo: `[back]`, `[front]` ou `[root]`
(raiz, harness, CI); trabalho nas duas stacks usa `[back+front]`. A numeração de Stage e os escopos
de commit se repetem entre as stacks, então título sem tag é ambíguo. Ex.:
`[front] feat(staff): tela de indisponibilidades`.

## Git

Uma worktree por tarefa, do monorepo inteiro, criada de `backend/` do checkout principal:
`python scripts/worktree-new.py <branch> --no-vscode` (`.env` e venv do backend, `npm ci` do
frontend). Branch, commit e PR: [`backend/CLAUDE.md`](backend/CLAUDE.md) §Git e
[`backend/docs/GIT-WORKFLOW.md`](backend/docs/GIT-WORKFLOW.md), iguais para as duas stacks.
