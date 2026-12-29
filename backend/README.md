# Restaurant Hub — backend

> SaaS modular de gestão de restaurantes — escala, estoque, pedidos e hub de análise

Backend FastAPI do monorepo: tudo aqui vive em `backend/`, e os comandos (`make`, `uv`,
`docker compose`) rodam desta pasta. A entrada do repositório e o frontend estão em
[`../README.md`](../README.md) e [`../frontend/`](../frontend/). O devcontainer abre esta pasta
(`backend/.devcontainer/`), não a raiz.

---

## Documentação

| Documento | Descrição |
|-----------|-----------|
| [docs/LAYOUT.md](docs/LAYOUT.md) | Convenções de arquitetura — leia antes de codar |
| [docs/GIT-WORKFLOW.md](docs/GIT-WORKFLOW.md) | Fluxo de versionamento e CI/CD |
| [docs/COMO-TRABALHAMOS.md](docs/COMO-TRABALHAMOS.md) | Como trabalhar numa Stage ou issue (triagem N0/N1/N2, do card ao PR) |
| [docs/CONVENTIONS.md](docs/CONVENTIONS.md) | Convenções de frontmatter, branches, commits, versionamento |
| [CLAUDE.md](CLAUDE.md) | Contexto para agentes de IA |
| [docs/](docs/) | Documentação técnica (LAYOUT, GIT-WORKFLOW, CONVENTIONS, ADRs, domínio); a esteira de Stage antiga está em `docs/_arquivo/processo/` |

---

## Setup local

Caminho padrão deste projeto: **host nativo no Windows** (PowerShell, sem
Docker) — decisão registrada no [ADR 1.1.0001](docs/adr/1_1_0001-windows-native-dev-environment.md).
Devcontainer e Docker Compose seguem suportados como opções.

### Caminho A — Host nativo (padrão; Windows, Linux ou macOS)

Pré-requisitos: Python 3.12+, [uv](https://docs.astral.sh/uv/) e GNU Make 4+. O uv tem de ser
igual ou mais novo que o da imagem (`required-version` no `pyproject.toml`); abaixo disso todo
comando `uv` sai com erro, e `uv self update` resolve.

**Setup de máquina no Windows (uma vez):**

1. **`make` no PATH do usuário.** Qualquer GNU Make 4+ serve (ezwinports via
   `winget install ezwinports.make`, ou o do MSYS2). Se usar o do MSYS2,
   adicione `C:\msys64\usr\bin` ao PATH do usuário **no final (append,
   nunca prepend)** — esse diretório carrega um `git.exe` próprio que NÃO
   pode ganhar do Git for Windows (ADR 1.1.0001; antes do `.gitattributes`
   da issue #8, a troca causava churn fantasma de CRLF no `git diff`).
   Depois confira:
   ```powershell
   make --version      # GNU Make 4.x
   Get-Command git     # deve resolver para C:\Program Files\Git\cmd\git.exe
   ```
2. **`UV_SYSTEM_CERTS=1` no ambiente do usuário** (sem isso o `uv` falha
   TLS ao alcançar o PyPI nesta configuração de máquina):
   ```powershell
   [Environment]::SetEnvironmentVariable("UV_SYSTEM_CERTS", "1", "User")
   ```
   Sessões do Claude Code já herdam a variável de `.claude/settings.json`
   (versionado).
3. **Clone (ou worktree) anterior ao `.gitattributes` da issue #8:** o
   `git pull` não reescreve arquivo que a mudança não tocou, então a working
   tree guarda o CRLF do checkout antigo e o `git add` desses arquivos avisa
   "CRLF will be replaced by LF". Com a árvore limpa, refaça o checkout uma
   vez:
   ```powershell
   git status --porcelain              # deve sair vazio antes do passo abaixo
   git rm --cached -r -q . ; git reset --hard -q
   git ls-files --eol | Select-String "w/crlf"   # vazio
   ```

**Setup do projeto:**

```powershell
git clone <repo-url>
cd restaurant-hub

make setup                            # uv sync (gera/usa uv.lock) + hooks pre-commit e commit-msg (só no checkout principal)
Copy-Item .env.example .env           # ajuste credenciais locais
uv run python scripts/regen_tree.py   # gera tree.txt (contexto para agentes; gitignorado)
make check                            # gate completo — deve fechar verde
```

As receitas do Makefile são shell-agnostic (funcionam sob `sh` ou
`cmd.exe`) — não há dependência de ambiente POSIX.

### Caminho B — Devcontainer (VS Code dentro do container)

Pré-requisitos: [Docker](https://docs.docker.com/get-docker/) +
[Docker Compose v2.24+](https://docs.docker.com/compose/install/) +
extensão **Dev Containers** do VS Code.

1. Abra a pasta do projeto no VS Code.
2. `Ctrl+Shift+P` → `Dev Containers: Reopen in Container`.
3. VS Code sobe o `docker-compose.yml`, abre o IDE dentro da stage `builder` do Dockerfile (com `uv`, `ruff`, `mypy`, `pytest` já instalados) e reinstala o venv do volume pelo lock (`uv sync --locked --extra dev`) via `postCreateCommand`.
4. Use o terminal integrado para os comandos abaixo (`make check`, `make run`, etc.).

### Caminho C — Docker Compose direto (sem devcontainer)

```bash
make docker-build            # builda a stage `builder` com toolchain de dev
make docker-up               # sobe `app` (e `postgres` se o init-project habilitou)
make docker-shell            # bash dentro do container, para rodar `make check`, `make test`
make docker-down             # derruba a stack
```

---

## Comandos principais

| Comando | O que faz |
|---------|-----------|
| `make setup` | `uv sync --extra dev` (gera/usa `uv.lock`) + instala hooks `pre-commit` e `commit-msg` pelo `scripts/install_hooks.py` — só no checkout principal; numa worktree, não toca neles (GIT-WORKFLOW §"Hooks do git") |
| `make install` | Reinstala dependências (após mudança no `pyproject.toml`) |
| `make run` | Sobe o servidor de desenvolvimento com hot-reload, na `APP_PORT` (8000 sem ela), depois da guarda da `DATABASE_URL` |
| `make migrate` | Aplica migrations pendentes (`alembic upgrade head`), depois da guarda da `DATABASE_URL` |
| `make check` | Gate completo: lint + typecheck + layout + import-linter + lock + docs + testes com cobertura ≥ 90% |
| `make lint` | Roda `ruff check` — apenas reporta |
| `make fmt` | Roda `ruff format` + `ruff check --fix` |
| `make typecheck` | Roda `mypy` |
| `make layout-check` | Valida regras de dependência (`scripts/check_layout.py`) |
| `make import-check` | Valida contratos de import (`.importlinter` espelha `docs/LAYOUT.md` §3) |
| `make lock-check` | Falha se `uv.lock` divergiu do `pyproject.toml` |
| `make docs-check` | Valida docs de Stage, issues e ADRs |
| `make test` | Roda todos os testes (sem cobertura — loop rápido) |
| `make test-gate` | Suite com gate de cobertura ≥ 90% (usado pelo `check`) |
| `make test-cov` | Testes com relatório de cobertura em HTML |
| `make clean` | Remove artefatos de build, cache e arquivos gerados (`scripts/clean.py`) |
| `make docker-build` | Builda a stage `builder` (devcontainer/CI) — tag `:dev` |
| `make docker-build-prod` | Builda a stage `runtime` (deploy) — tag `:prod` |
| `make docker-up` | Sobe a stack do `docker-compose.yml` em background |
| `make docker-down` | Derruba a stack do `docker-compose.yml` |
| `make docker-run` | Sobe a app em foreground (logs no terminal) |
| `make docker-shell` | Abre bash dentro do container `app` |

---

## Estrutura do código

```
src/restaurant_hub/
├── main.py                  # Entrypoint: inicia uvicorn
├── composition_root.py      # Ponto de montagem: a ordem dos módulos e o que um lê do outro
├── composition/             # Um arquivo por módulo: só aqui se instanciam dependências concretas
├── features/                # Vertical slices — um diretório por bounded context (vazio no template)
│   └── <feature>/           # Cada feature do seu projeto (ex.: payments, inventory)
│       ├── domain/          # Entidades, value objects, serviços de domínio, exceções
│       │   ├── entities/
│       │   ├── value_objects/
│       │   ├── services/
│       │   └── exceptions/
│       ├── application/     # Use cases, DTOs, ports (interfaces)
│       │   ├── use_cases/
│       │   ├── dtos/
│       │   └── ports/
│       │       ├── in/      # Ports primários (driving) — atenção: 'in' é keyword Python
│       │       └── out/     # Ports secundários (driven)
│       └── adapters/        # Implementações concretas dos ports
│           ├── in/
│           │   └── http/    # Router FastAPI
│           └── out/
│               └── postgres/ # Repositório SQLAlchemy
└── shared/                  # Preocupações transversais reutilizáveis
    ├── domain/              # Exceções base, value objects genéricos
    ├── application/         # Ports compartilhados (Clock, IdGenerator)
    └── infrastructure/      # Implementações de infraestrutura (DB, HTTP, config, logging)
```

---

## Convenções

- **Arquitetura:** Vertical slices + Ports & Adapters. Veja [docs/LAYOUT.md](docs/LAYOUT.md).
- **Branches:** `feat/<num-issue>-<N-M>-<slug>`, `fix/<num-issue>-<N-M>-<slug>`, `docs/<desc>` — `N.M` é o id da Stage (ver `docs/GIT-WORKFLOW.md` e `docs/CONVENTIONS.md` §4)
- **Commits:** Conventional Commits — `feat:`, `fix:`, `refactor:`, `test:`, `docs:`
- **Testes:** Cada camada tem sua suite — `unit/`, `integration/`, `contract/`, `e2e/`
- **Imports:** Sempre absolutos. Nunca importe de `infrastructure` dentro de `domain`.

---

## CI

O CI (`.github/workflows/ci.yml`, na raiz do monorepo) tem um job por stack e o
guarda de `main`. O job `backend` roda dentro de `backend/`, instala com
`uv sync --locked --extra dev` e roda **exatamente** `make check` — o mesmo gate
local: lint, typecheck, layout-check, import-check, lock-check, docs-check e
testes com cobertura ≥ 90% (`fail_under` no `pyproject.toml`) — e
`guard-main-source` bloqueia PRs para `main` que não venham de
`develop`/`hotfix/*` (ver [ADR 1.1.0002](docs/adr/1_1_0002-observational-pr-gates.md)).

Para rodar localmente o mesmo check do CI:

```bash
make check
```

Para provar classe a classe que cada erro é rejeitado pelo gate, ver
[docs/runbooks/validate-ci-gate.md](docs/runbooks/validate-ci-gate.md).
