# Restaurant Hub

> SaaS modular de gestão de restaurantes — escala, estoque, pedidos e hub de análise

Monorepo com duas stacks independentes, cada uma com o seu README, o seu `CLAUDE.md` e o seu gate
([ADR 0.0.0028](backend/docs/adr/0_0_0028-monorepo-with-backend-and-frontend-stacks.md)):

| Pasta | Stack | Comece por |
|---|---|---|
| [`backend/`](backend/) | API FastAPI, PostgreSQL, Python 3.12 (`uv`, `make`) | [`backend/README.md`](backend/README.md) |
| [`frontend/`](frontend/) | SPA React 19, TypeScript, Vite (`npm`) | [`frontend/README.md`](frontend/README.md) |

## Setup

```bash
cd backend && make setup     # venv do backend + hooks do git (no checkout principal)
cp .env.example .env         # ainda em backend/
cd ../frontend && npm ci
```

Os hooks do git (`.pre-commit-config.yaml`, na raiz) valem para o repositório inteiro: o
`commit-msg` confere a mensagem de todo commit, e os de ferramenta conferem o backend.

## CI

[`.github/workflows/ci.yml`](.github/workflows/ci.yml) tem um job por stack, `backend`
(`make check`, com Postgres) e `frontend` (typecheck, lint, testes com cobertura, build), e os dois
rodam em todo PR, sem filtro de caminho. A imagem do backend (`docker-build.yml`) e a corrida de
mutação (`mutation.yml`) são do backend.

## Contribuição

Issues e PRs em português, com a tag da stack no título (`[back]`, `[front]`, `[root]` ou
`[back+front]`). Fluxo completo: [`CLAUDE.md`](CLAUDE.md) e
[`backend/docs/GIT-WORKFLOW.md`](backend/docs/GIT-WORKFLOW.md).
