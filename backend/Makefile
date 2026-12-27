# =============================================================================
# Makefile — Restaurant Hub
# =============================================================================
# Uso: make <target>
# Requer: uv instalado (https://docs.astral.sh/uv/)
#
# Receitas shell-agnostic (ADR 1.1.0001): cada receita é um comando único
# portável, que funciona tanto sob sh quanto sob cmd.exe (Windows nativo).
# Sem condicionais/varreduras/remoções de shell POSIX inline — lógica
# condicional vive em scripts Python (ex.: scripts/clean.py).

.DEFAULT_GOAL := help
.PHONY: help setup install run migrate check check-fast lint fmt fmt-check typecheck layout-check import-check lock-check docs-check test test-fast test-cov test-gate clean worktree worktree-orphans docker-build docker-build-prod docker-up docker-down docker-run docker-shell

# Tag das imagens Docker. Mesmo nome usado em docker-compose.yml `image:` para
# reusar o cache de layer (`make docker-build` e `make docker-up` produzem a
# mesma imagem).
DOCKER_IMAGE := restaurant_hub-app

# Paralelismo da suíte nos alvos `test-gate` e `test-fast` (issue #168): o
# pytest-xdist com um worker por CPU, cada um no seu banco
# (`xdist_worker_database_url` em tests/conftest.py, provado por
# tests/integration/test_xdist_worker_database.py). Corrida serial:
# `make check PYTEST_PAR=`. O CI roda o default, pois roda `make check` literal.
PYTEST_PAR ?= -n auto

# ---------------------------------------------------------------------------
# help — lista todos os targets disponíveis
# ---------------------------------------------------------------------------
help:
	@echo Restaurant Hub - comandos disponiveis
	@echo   make setup            Cria .venv via uv sync, gera uv.lock e instala hooks
	@echo   make install          Reinstala dependencias apos mudar pyproject.toml
	@echo   make run              Sobe o servidor de desenvolvimento com hot-reload na APP_PORT
	@echo   make migrate          Aplica migrations pendentes - alembic upgrade head
	@echo   make check            Gate completo - lint + formatacao + types + layout + imports + lock + testes com cobertura
	@echo   make check-fast TESTS=...  Checks estaticos + testes so da fatia, sem cobertura - gate por Task
	@echo   make test-gate        Suite com gate de cobertura 90 - usado pelo check
	@echo   make lint             Roda ruff check - apenas reporta
	@echo   make fmt              Formata o codigo com ruff format + ruff check --fix
	@echo   make fmt-check        Confere a formatacao com ruff format --check - apenas reporta
	@echo   make typecheck        Roda mypy strict
	@echo   make layout-check     Valida regras de dependencia - scripts/check_layout.py
	@echo   make import-check     Valida contratos de import - import-linter
	@echo   make lock-check       Confere que uv.lock esta sincronizado com pyproject.toml
	@echo   make docs-check       Valida docs de stage, issues, ADRs e harness - sob demanda, fora do check
	@echo   make test             Roda todos os testes
	@echo   make test-fast        Roda testes pulando os marcados como slow
	@echo   make test-cov         Testes com relatorio de cobertura HTML + gate 90
	@echo   make clean            Remove artefatos de build, cache e arquivos gerados
	@echo   make worktree BRANCH=tipo/num-slug   Cria worktree paralela pronta para uso
	@echo   make worktree-orphans   Lista o compose de worktrees removidas - ARGS=--prune derruba
	@echo   make docker-build     Builda a stage builder - tag dev
	@echo   make docker-build-prod  Builda a stage runtime - tag prod
	@echo   make docker-up        Sobe a stack em background
	@echo   make docker-down      Derruba a stack do docker-compose
	@echo   make docker-run       Sobe a app em foreground - logs no terminal
	@echo   make docker-shell     Abre bash dentro do container app

# ---------------------------------------------------------------------------
# setup — primeira vez: cria o ambiente, gera o lock e instala hooks
# Os hooks do git são um só para todas as worktrees: o install_hooks.py só os
# instala no checkout principal e, numa worktree, não toca neles (issue #100).
# ---------------------------------------------------------------------------
setup:
	uv sync --extra dev
	uv run python scripts/install_hooks.py
	@echo Ambiente pronto. Hooks pre-commit e commit-msg sao do checkout principal.
	@echo Copie e ajuste as variaveis de ambiente: .env.example para .env

# ---------------------------------------------------------------------------
# install — atualiza dependências sem recriar o venv
# ---------------------------------------------------------------------------
install:
	uv sync --extra dev

# ---------------------------------------------------------------------------
# run — servidor de desenvolvimento
#
# Passa pela guarda da DATABASE_URL (issue #85): numa worktree, uma URL loopback
# fora da POSTGRES_PORT dela faria a app ler e escrever no banco de outra
# frente. A guarda recusa e o uvicorn nem sobe; o comando está em
# scripts/database_url_guard.py (command_for). A porta é a APP_PORT do
# checkout (8000 sem ela), a mesma em que o compose publicaria a app.
# ---------------------------------------------------------------------------
run:
	uv run python scripts/database_url_guard.py run

# ---------------------------------------------------------------------------
# migrate — aplica todas as migrations pendentes
#
# O `-c` é obrigatório: o alembic.ini deste projeto vive em migrations/, e o
# alembic só procura por `alembic.ini` no diretório corrente. Sem a flag o alvo
# falha com "No 'script_location' key found in configuration" (Stage 2.3).
#
# Passa pela guarda da DATABASE_URL (issue #85), como a suíte: uma URL loopback
# fora da POSTGRES_PORT da worktree aplicaria as migrations desta branch no
# banco de outra frente. O comando (com o `-c`) está em
# scripts/database_url_guard.py (TARGET_COMMANDS).
# ---------------------------------------------------------------------------
migrate:
	uv run python scripts/database_url_guard.py migrate

# ---------------------------------------------------------------------------
# check — gate completo, bloqueante no CI (lint + formatação + types + layout
# + imports + lock + testes com gate de cobertura >= 90, via fail_under do
# pyproject.toml)
#
# `fmt-check` vem logo depois do `lint` (issue #99): os dois são baratos e
# reprovam antes do mypy e da suíte.
#
# Sem o `docs-check` desde a issue #279 (ADR 0.0.0027): ele fiscaliza a esteira
# de Stage (concept/technical, issue de Stage, plano de gates, citações de
# roadmap), que saiu. Os validadores ficam e rodam sob demanda.
# ---------------------------------------------------------------------------
check: lint fmt-check typecheck layout-check import-check lock-check test-gate

# ---------------------------------------------------------------------------
# check-fast — gate por Task: os mesmos checks estáticos do `check` + pytest só
# nos caminhos de TESTS, sem cobertura. Uso:
#   make check-fast TESTS="tests/unit/features/staff tests/integration/features/staff"
#
# NÃO substitui o `check`: o piso de cobertura mede o src/ inteiro e só a suíte
# completa pega regressão fora da fatia (quando cada um roda:
# docs/COMO-TRABALHAMOS.md §4). Fatia com integração ou e2e precisa do Postgres
# da worktree no ar. Trazido do food-intel com o braço econômico (issue #279).
# ---------------------------------------------------------------------------
ifneq ($(filter check-fast,$(MAKECMDGOALS)),)
ifeq ($(strip $(TESTS)),)
$(error check-fast exige TESTS="<caminhos de teste da fatia>")
endif
# No Windows, `TESTS="..."` mal citado vira a pasta atual e roda a suíte inteira.
ifneq ($(filter-out tests/%,$(TESTS)),)
$(error check-fast: todo caminho em TESTS comeca com tests/ (recebido: $(filter-out tests/%,$(TESTS))))
endif
endif

check-fast: lint fmt-check typecheck layout-check import-check lock-check
	uv run pytest $(TESTS) -q

# ---------------------------------------------------------------------------
# lint — verifica estilo e regras sem modificar arquivos
#
# `lint`, `fmt` e `fmt-check` cobrem os mesmos diretórios: todo `.py` versionado
# (issue #99 incluiu `migrations/`, que só o hook do pre-commit conferia).
# `tests/unit/test_ci_workflow.py` reprova `.py` versionado fora deles.
# ---------------------------------------------------------------------------
lint:
	uv run ruff check src/ tests/ scripts/ ../.claude/hooks/ migrations/

# ---------------------------------------------------------------------------
# fmt — formata e corrige automaticamente o que for possível
# ---------------------------------------------------------------------------
fmt:
	uv run ruff format src/ tests/ scripts/ ../.claude/hooks/ migrations/
	uv run ruff check --fix src/ tests/ scripts/ ../.claude/hooks/ migrations/

# ---------------------------------------------------------------------------
# fmt-check — confere a formatação sem modificar arquivos (issue #99)
#
# É a contrapartida no gate do hook `ruff-format` do pre-commit: sem ela, código
# commitado com `--no-verify`, ou de uma worktree sem hook, passava no CI
# desformatado. O `fmt` aplica a formatação; este target só a confere.
# ---------------------------------------------------------------------------
fmt-check:
	uv run ruff format --check src/ tests/ scripts/ ../.claude/hooks/ migrations/

# ---------------------------------------------------------------------------
# typecheck — checagem estática de tipos
#
# Inclui tests/fakes/ (desde a Stage 2.2): os fakes implementam os ports por
# tipagem estrutural, e cada módulo declara `_conforms: <Port> = <Fake>()`. Sem
# checar essa pasta, a conformidade fake↔Protocol não teria gate nenhum — o
# pyproject fixa `files = ["src"]`, então uma anotação dentro de um teste some
# em runtime e nunca é verificada. Como os fakes são a especificação que os
# adapters reais (2.3/2.4) reimplementam, a divergência seria herdada em silêncio.
#
# Inclui scripts/ e ../.claude/hooks/ (desde a issue #91): são os gates e os hooks
# que decidem se o código entra, e uma regressão de tipo neles passava no
# `make check`. Os scripts de nome com hífen (`worktree-new.py`) não são módulos
# importáveis, mas o mypy os acha pela varredura do diretório. O
# `tests/unit/test_ci_workflow.py` cobra que o alvo alcance todo `.py` versionado
# fora de `migrations/`.
#
# Inclui tests/ inteiro (desde a issue #216): fora do gate, um erro de tipo num
# teste (fixture com tipo errado, assert sobre atributo que não existe) passava
# verde. Medição ao entrar: 445 erros em 93 dos módulos de teste. Eles ficaram
# nomeados em `[tool.mypy] overrides` no pyproject, cada um desligando só os
# códigos de erro que acusava; módulo novo de teste entra tipado. Os testes
# importam `database_url_guard` pelo nome de topo (`pythonpath` do pytest): pelo
# nome `scripts.database_url_guard`, o mypy acharia o arquivo duas vezes.
# ---------------------------------------------------------------------------
typecheck:
	uv run mypy src/ tests/ scripts/ ../.claude/hooks/

# ---------------------------------------------------------------------------
# layout-check — valida as regras de arquitetura que NÃO são arestas de import
# (docs/LAYOUT.md §3, §6, §7 + issue #45).
#
# São dois scripts porque são duas perguntas. `check_layout.py` classifica cada
# arquivo de src/ numa regra e a aplica; `check_dead_shared.py` procura o
# oposto — o símbolo de `shared/` que NENHUM arquivo alcança. Código morto é a
# única violação de arquitetura que se caracteriza pela **ausência** de import,
# então nem o import-linter nem a varredura por camada podem enxergá-la.
# ---------------------------------------------------------------------------
layout-check:
	uv run python scripts/check_layout.py
	uv run python scripts/check_dead_shared.py

# ---------------------------------------------------------------------------
# import-check — valida contratos de import (.importlinter espelha LAYOUT §3)
# ---------------------------------------------------------------------------
import-check:
	uv run lint-imports

# ---------------------------------------------------------------------------
# lock-check — falha se o uv.lock divergiu do pyproject.toml (CONVENTIONS §5)
# ---------------------------------------------------------------------------
lock-check:
	uv lock --check

# ---------------------------------------------------------------------------
# docs-check — SOB DEMANDA, fora do `check` e do CI desde a issue #279 (ADR
# 0.0.0027). Valida (1) que technical.md `done` só mudou dentro da §7
# post-execution desde o gate da Fase 3B (CONVENTIONS §3.4), (2) que toda
# Stage tem issue correspondente no backlog do GitHub (best-effort — pula
# se `gh` não está autenticado), (3) o bounded_context dos ADRs, (4) que a
# árvore de pastas do LAYOUT §2 descreve o repositório que existe, (5) o
# frontmatter de skills/subagentes em `.claude/` — o Claude Code não reporta
# YAML inválido nem descrição truncada (issue #56) — e a estrutura do harness:
# corpo de SKILL.md ≤ 500 linhas, `reference/` de um nível e citada, arquivo
# citado existente, `skills:` de subagente e script de hook existentes, com
# débito anterior em `KNOWN_DEBT` que só encolhe (issue #65), (6) que toda pasta de
# Stage tem as dependências fechadas: `done` no roadmap e `stage N.M: complete`
# no histórico, com o número derivado do stage_id (issue #12, ADR 0.0.0009) —
# (7) que doc cita o roadmap por âncora (`§Stage N.M › "Rótulo"`), nunca por
# número de linha, e que toda âncora resolve (issue #79, ADR 0.0.0012) — e
# (8) que o frontmatter dos ADRs e dos docs de domínio é YAML válido, que
# `adr_id` é único e bate com o nome do arquivo, e que doc de domínio não tem
# link quebrado, ADR linkado fora do `references` nem lacuna aberta para
# Stage `done` (issue #102, ADR 0.0.0015) — e (9) que os docs normativos não
# trazem regra aposentada (o `make check` completo amarrado a todo commit) e
# que as seções do plano de gates existem (issue #163, ADR 0.0.0021).
#
# O (4) é o único que compara documento com sistema de arquivos, e é por isso
# que ele existe: a §2 não ilustra, ela **instrui** — `CLAUDE.md` manda
# consultá-la antes de criar qualquer arquivo. Uma linha falsa ali é uma
# instrução errada que nenhum compilador corrige (issue #45, Gate 5).
#
# Todo `scripts/check_*.py` é validador de docs e tem linha aqui, salvo as
# exceções declaradas em `tests/unit/test_ci_workflow.py` (`_IN_OTHER_TARGET`,
# `_OUTSIDE_MAKE`): validador novo sem linha reprova a suíte (issue #97). Os
# validadores leem a esteira de Stage arquivada em `docs/_arquivo/processo/`;
# um vermelho aqui é sinal para conferir, não bloqueio.
# ---------------------------------------------------------------------------
docs-check:
	uv run python scripts/check_technical_postexec.py
	uv run python scripts/check_stage_issue.py
	uv run python scripts/check_adr_bounded_context.py
	uv run python scripts/check_docs_claims.py
	uv run python scripts/check_harness.py
	uv run python scripts/check_stage_deps.py
	uv run python scripts/check_roadmap_citations.py
	uv run python scripts/check_domain_citations.py
	uv run python scripts/check_adr_code_citations.py
	uv run python scripts/check_doc_frontmatter.py
	uv run python scripts/check_docs_pointers.py
	uv run python scripts/check_gate_plan.py
	uv run python scripts/check_decision_records.py

# ---------------------------------------------------------------------------
# test — roda toda a suite de testes (sem cobertura — loop rápido local)
# ---------------------------------------------------------------------------
test:
	uv run pytest tests/ -v

# ---------------------------------------------------------------------------
# test-gate — suite com cobertura; falha se < 90% (fail_under do pyproject)
#
# Uma execução da suíte, dois relatórios, cada um com o `fail_under` (issue #91):
# o código do produto (`src/`) e o tooling que decide se o código entra
# (`scripts/` e `.claude/hooks/`). Um gate só sobre o total deixaria o `src/`
# cair abaixo de 90% escondido atrás dos scripts, e vice-versa. O pytest-cov
# ainda cobra o total, que fica acima de 90% sempre que as duas partes ficam.
# ---------------------------------------------------------------------------
test-gate:
	uv run pytest tests/ $(PYTEST_PAR) --cov=src/restaurant_hub --cov=scripts --cov=../.claude/hooks --cov-report=
	uv run coverage report --include="src/*"
	uv run coverage report --include="scripts/*,../.claude/hooks/*"

# ---------------------------------------------------------------------------
# test-fast — pula testes marcados como slow (CI rápido / loop local)
# ---------------------------------------------------------------------------
test-fast:
	uv run pytest tests/ $(PYTEST_PAR) -v -m "not slow"

# ---------------------------------------------------------------------------
# test-cov — testes com relatório de cobertura em HTML (gate ≥ 90% via pyproject)
# ---------------------------------------------------------------------------
test-cov:
	uv run pytest tests/ --cov=src/restaurant_hub --cov=scripts --cov=../.claude/hooks --cov-report=html --cov-report=term-missing
	@echo Relatorio gerado em: htmlcov/index.html

# ---------------------------------------------------------------------------
# worktree — cria worktree git pronta pra implementação (issue → branch →
# venv → VS Code). Uso:
#     make worktree BRANCH=feat/42-add-google-login
#     make worktree BRANCH=fix/57-timeout BASE=develop
#     make worktree BRANCH=feat/42-add-google-login ARGS='--no-setup --no-vscode'
# Detalhes e flags: `python scripts/worktree-new.py --help`.
# ---------------------------------------------------------------------------
worktree:
ifndef BRANCH
	$(error Uso: make worktree BRANCH=tipo/num-slug [BASE=develop ou main] [ARGS='...'])
endif
	uv run python scripts/worktree-new.py $(BRANCH) $(if $(BASE),--base $(BASE),) $(ARGS)

# ---------------------------------------------------------------------------
# worktree-orphans — projetos compose (Postgres, volumes, redes) de worktrees
# que não existem mais: seguram a POSTGRES_PORT no host (issue #84).
#     make worktree-orphans                # lista
#     make worktree-orphans ARGS=--prune   # derruba
# ---------------------------------------------------------------------------
worktree-orphans:
	uv run python scripts/worktree_docker.py $(ARGS)

# ---------------------------------------------------------------------------
# docker-build — builda a stage 'builder' (devcontainer e CI)
# ---------------------------------------------------------------------------
docker-build:
	docker build --target builder -t $(DOCKER_IMAGE):dev .

# ---------------------------------------------------------------------------
# docker-build-prod — builda a stage 'runtime' (deploy)
# ---------------------------------------------------------------------------
docker-build-prod:
	docker build --target runtime -t $(DOCKER_IMAGE):prod .

# ---------------------------------------------------------------------------
# docker-up — sobe a stack inteira em background
# ---------------------------------------------------------------------------
docker-up:
	docker compose up -d

# ---------------------------------------------------------------------------
# docker-down — derruba a stack
# ---------------------------------------------------------------------------
docker-down:
	docker compose down

# ---------------------------------------------------------------------------
# docker-run — roda a app em foreground (com logs no terminal)
# ---------------------------------------------------------------------------
docker-run:
	docker compose up app

# ---------------------------------------------------------------------------
# docker-shell — abre bash dentro do container app
# ---------------------------------------------------------------------------
docker-shell:
	docker compose exec app bash

# ---------------------------------------------------------------------------
# clean — remove artefatos gerados (lógica em scripts/clean.py)
# ---------------------------------------------------------------------------
clean:
	uv run python scripts/clean.py
