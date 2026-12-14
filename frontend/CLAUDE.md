# CLAUDE.md — restaurant-hub-frontend

SPA do **Restaurant Hub** (SaaS modular de gestão de restaurantes): React 19 + TypeScript strict +
Vite 8 + Tailwind CSS 4 + TanStack Query 5 + React Router 7 + Radix/CVA + Recharts + Vitest.
Consome o backend FastAPI do mesmo monorepo (`../backend`, base `/api/v1`). Entrada do repositório:
[`../CLAUDE.md`](../CLAUDE.md).
Segue o molde do `erp-intel-frontend`, com as correções registradas nos ADRs `docs/adr/`.

Leia antes de codar: [docs/LAYOUT.md](docs/LAYOUT.md) (camadas, onde cada coisa vai) e
[docs/DESIGN.md](docs/DESIGN.md) (regras de interface).

## Comandos

```bash
npm run dev            # http://localhost:5173 (modo demo por padrão em dev: VITE_USE_MOCK)
npm run check          # GATE: typecheck + lint + testes com cobertura + build
npm run typecheck      # tsc -b
npm run lint           # eslint (inclui as fronteiras de camada)
npm run test           # vitest run
npm run test:coverage  # vitest + gate de cobertura
npm run build          # tsc -b && vite build
npm run gen:api        # regenera src/shared/api/generated/types.ts do backend rodando
npm run gen:api:snapshot  # regenera do openapi.snapshot.json versionado
```

> **Windows**: Node instalado via winget só entra no PATH em terminal novo — se `node`/`npm` não
> forem achados, prefixe o PATH com `C:\Program Files\nodejs`.

## Modos de dados (ADR 0.0.0004)

- `VITE_USE_MOCK=true` (default em dev): servidor em memória (`src/mocks`) com estado, permissões e
  erros iguais aos do backend; serve também as rotas **previstas**. Contas demo na tela de login.
- `VITE_USE_MOCK=false`: backend real. Rotas previstas mostram "Recurso em desenvolvimento" com a Stage.

## Regras que mais quebram

1. **Feature não importa feature**; entity só pelo index; tipos só de `@/shared/api/schema|planned`. O ESLint barra.
2. Rota nova do backend? `npm run gen:api` → alias em `schema.ts`. Rota prevista? tipo em `planned.ts` + `PLANNED`.
3. Toda tela: 4 estados (skeleton, `ErrorState`, `EmptyState`, dado). Toda mutação: invalida a query e dá feedback.
4. Datas/horas da escala e indisponibilidades são **ingênuas** — nunca `toISOString()`; use `shared/lib/datetime`.
5. Refresh do token é single-flight entre abas — nunca chame `/auth/refresh` fora de `entities/session/refresh.ts`.
6. Teste com o mock real (`src/test/render.tsx`), consultando por papel acessível.

## Idioma

Interface, docs, comentários, commits, PRs: **PT-BR**. Identificadores de código e nomes de branch: **inglês**.

## Git (o do repositório — `../backend/docs/GIT-WORKFLOW.md`)

- Branch `feat/<issue>-<N-M>-<slug>` saindo de `develop`; Conventional Commits em PT com escopo
  obrigatório: `feat(shared.api): descrição [N.M/task-NN]`, corpo em bullets, `Refs #<issue>`.
- 1 commit = 1 Task do `technical.md` da Stage. Gate antes do PR: `npm run check` verde.
- Worktree: do checkout principal, `cd backend && python scripts/worktree-new.py <branch> --no-vscode`
  (cria a worktree do monorepo inteiro e roda o `npm ci` em `frontend/`). Título de issue e PR com
  `[front]`.
- O hook `commit-msg` da raiz (`../.pre-commit-config.yaml`) confere a mensagem de todo commit.

## Skills (`../.claude/skills/`, na raiz do monorepo)

| Skill | Quando |
|---|---|
| `frontend-architecture` | criar arquivo, nova feature/tela, integrar endpoint, "onde isso fica?" |
| `shadcn` | criar/alterar componente, formulário, diálogo, menu |
| `tailwind-v4` | classes, tokens, variantes, `@theme` |
| `web-design-guidelines` | revisar UI/acessibilidade antes de fechar uma tela |
| `frontend-design` | texto de interface e acabamento visual |
| `composition-patterns` | componentes reutilizáveis, compound components |
| `react-best-practices` | performance, re-render, bundle |

As cinco públicas são cópias **fixadas por commit e adaptadas** (ver `SOURCE.md` de cada uma):
não atualize puxando a versão remota sem revisar o diff.
