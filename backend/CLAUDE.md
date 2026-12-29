# CLAUDE.md — restaurant-hub (backend)

**Restaurant Hub** — SaaS modular de gestão de restaurantes: escala, estoque, pedidos e hub de
análise.

Este é o **backend** do monorepo (`backend/`); a entrada do repositório e a regra de títulos
`[back]`/`[front]`/`[root]` estão no [`../CLAUDE.md`](../CLAUDE.md). Caminhos neste arquivo e nos
`docs/` do backend (`docs/`, `scripts/`, `src/`, `Makefile`) são relativos a `backend/`; comandos
`make`, `uv` e `docker compose` rodam daqui.

Backend multi-tenant em FastAPI, arquitetura hexagonal com vertical slices, sobre
PostgreSQL/SQLAlchemy 2 (Core)/Alembic, Python 3.12. Bounded contexts hoje: `identity`, `staff`,
`scheduling` (escala de funcionários), `timeclock` (ponto), `catalog` (produtos vendidos),
`inventory` (estoque de insumos), `pos` (venda diária do PDV),
`ordering` (pedidos em mesa), `billing` (assinatura do restaurante na plataforma),
`delivery` (entregas próprias), `hub` (painéis da operação; só lê).

**Como trabalhar numa tarefa: [docs/COMO-TRABALHAMOS.md](docs/COMO-TRABALHAMOS.md).** Leia antes
de começar uma Stage ou issue.

## Arquitetura

- **Vertical slices** com **Ports & Adapters** dentro de cada slice. Estrutura, regras de
  dependência e nomes: [docs/LAYOUT.md](docs/LAYOUT.md) (consulte antes de criar arquivo ou
  import). O import-linter e o `scripts/check_layout.py` barram a violação.
- Adapters de entrada em `adapters/inbound/` (import estático normal).
- Só a montagem instancia classe concreta: `composition/<módulo>.py`, um por módulo, ligados na ordem
  pelo `composition_root.py` (LAYOUT §6).
- Use case recebe e devolve DTO; entidade de domínio não sai da camada application.
- O tenant vem do token, salvo quando ele é o próprio recurso
  ([ADR 0.0.0005](docs/adr/0_0_0005-tenant-comes-from-the-token-unless-it-is-the-resource.md)).
- Teste junto com o código: unit para domínio/application (com fakes), integration para adapter.

## Código em inglês

Nomes de arquivo, classe, função, variável, campo, tabela, coluna, chave de config e branch em
inglês. Commits, issues, PRs e `docs/` em português; ADRs em inglês.

## Git

- Branch `feat|fix|refactor|docs|chore/<num-issue>-<slug-em-ingles>` a partir de `develop`;
  hotfix de `main`.
- Commit em Conventional Commits **em português**, com escopo ASCII obrigatório:
  `<tipo>(<escopo>): <descrição> [<N.M>/task-NN]` ou `[#<issue>/task-NN]`, `Refs #<issue>` no
  rodapé, um escopo por commit. O hook `commit-msg` confere (`make setup` instala, no checkout
  principal; a config é o `../.pre-commit-config.yaml` da raiz).
- Uma worktree por tarefa: `python scripts/worktree-new.py <branch> --no-vscode` (em `backend/` do
  checkout principal, que fica sempre livre em `develop`; o hook `git_guard` recusa trocar de
  branch nele). A worktree é do monorepo inteiro: `.env` e venv em `backend/`, `npm ci` em
  `frontend/`.
- PR e issue em português, contra `develop`, merge commit. Antes do PR:
  `git fetch origin && git rebase origin/develop` e `git log origin/develop..HEAD` sem carona.
  Merge só quando o humano pedir.
- Detalhe (release, hotfix, limpeza de worktree): [docs/GIT-WORKFLOW.md](docs/GIT-WORKFLOW.md) e
  [docs/CONVENTIONS.md](docs/CONVENTIONS.md), sob demanda.

## Comandos

```bash
make setup                         # ambiente pela primeira vez (instala os hooks)
make run                           # servidor local com hot-reload (APP_PORT)
make migrate                       # aplica migrations
make check                         # lint + format + mypy + layout + imports + lock + testes (cobertura ≥ 90%)
make check-fast TESTS="<pastas>"   # checks estáticos + só os testes da fatia
make fmt                           # formata
docker compose up -d --wait postgres   # banco da worktree (em backend/), antes dos testes de integração
```

Docker e devcontainer (`make docker-*`): `make help` e o `README.md`.

## Onde está o resto

- `docs/roadmap.md`: Steps, Stages e issues (procure pelo número; não leia inteiro).
- `docs/adr/`: decisões (`grep -l "bounded_context: <bc>" docs/adr/*.md`).
- `docs/domain/<bc>/`: conhecimento de domínio; `docs/overview.md`: visão do produto.
- `docs/stages/`: docs das Stages já feitas (histórico; abra só a que a tarefa depende).
- `docs/_arquivo/`: registro histórico (esteira de Stage antiga, detalhamento por Step), não leia.
