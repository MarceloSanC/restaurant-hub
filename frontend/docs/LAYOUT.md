---
title: Layout e regras de dependência — restaurant-hub-frontend
description: Camadas da SPA, direção de import, onde cada arquivo vai e como adicionar uma feature
when-use: Antes de criar qualquer arquivo novo ou import entre pastas
status: done
created_at: 2026-11-09
updated_at: 2026-11-09
---

# Layout — restaurant-hub-frontend

SPA React 19 + TypeScript (strict) + Vite que consome o backend `restaurant-hub` (FastAPI).
Herda o molde do `erp-intel-frontend` (features + shared) e acrescenta a camada `entities`
para o modelo de negócio compartilhado entre features ([ADR 0.0.0001](adr/0_0_0001-layered-feature-slices.md)).

## 1. Árvore

```
src/
  app/          composição: providers, router, shell, navegação, seções de configuração
  features/     uma pasta por fluxo de usuário (telas + mutações + componentes próprios)
  entities/     modelo de negócio compartilhado: session, workspace, staff, schedule, modules, inventory, products, users, table-orders
  shared/       base sem domínio: api (cliente, erros, contratos), ui, lib, theme, config
  mocks/        servidor HTTP em memória (modo demo/QA) — instalado pelo app, fora do bundle de produção
  test/         setup do Vitest
```

## 2. Direção de dependência (enforçada pelo ESLint — `eslint.config.js`)

```
app  →  features  →  entities  →  shared
mocks  →  shared
```

| Camada | Pode importar | Não pode importar |
|---|---|---|
| `app/` | tudo | `shared/api/generated/*`, arquivo interno de entity |
| `features/<x>/` | `entities/<y>` (pelo index), `shared/*`, arquivos da própria feature (relativo) | outra feature, `app/`, `mocks/` |
| `entities/<x>/` | `shared/*`, outra entity **pelo index** | `features/`, `app/`, `mocks/` |
| `shared/` | `shared/*` | qualquer camada acima |
| `mocks/` | `shared/*` | `app/`, `features/`, `entities/` |

- **A página do entregador é uma raiz à parte** (`app/CourierApp.tsx`, `/entrega`): só ela mesma e `shared/` ([ADR 12.2.0001](adr/12_2_0001-courier-page-is-a-separate-root.md)).
- **A página do cliente na mesa é uma raiz à parte** (`app/TableApp.tsx`, `/mesa`): só ela mesma, `entities/table-orders` e `shared/` ([ADR 11.2.0001](adr/11_2_0001-table-page-is-a-separate-root.md)).
- **Import relativo só dentro do módulo** (a feature, a entity, ou a camada inteira nas demais). Para sair dele, o alias `@/`: é o que as fronteiras conferem ([ADR 0.0.0008](adr/0_0_0008-relative-imports-and-typed-routes.md)).
- **Feature não importa feature.** Composição entre features acontece no `app/` (router, seções de configuração).
- **Entity pelo index**: `import { useSession } from '@/entities/session'`, nunca `@/entities/session/tokens`.
- **Tipos de contrato só por `@/shared/api/schema` (real) ou `@/shared/api/planned` (previsto).** Ninguém importa `generated/types.ts`.
- **Inversão para shared**: quando `shared` precisa de algo de cima (token de acesso, transporte mock, contas demo), `shared` define uma **porta** e o `app/`/entity a preenche — `configureAuth`, `setTransport`, `registerDemoAccounts`.

## 3. Onde cada coisa vai

| Coisa | Lugar |
|---|---|
| Chamada HTTP de um recurso usado por mais de uma feature | `entities/<recurso>/api.ts` (`xxxApi` + `xxxKeys`) |
| Chamada HTTP de um recurso de UMA feature só (plataforma, estoque, vendas, mesas e pedidos, ponto, hub) | `features/<x>/api.ts` (mesmo molde: `xxxApi` + `xxxKeys`) |
| Hook de LEITURA usado por mais de uma feature | `entities/<recurso>/hooks.ts` |
| Mutação (`useMutation`) | na feature que a dispara: `features/<x>/api/` ou junto do componente |
| Regra/rótulo de negócio compartilhado (rótulos PT, validação de nome, dicionário de violações) | `entities/<recurso>/model.ts` |
| Tela | `features/<x>/<Nome>Page.tsx` (export nomeado, reexportado no `index.ts`) |
| Componente só da feature | `features/<x>/components/` |
| Primitiva visual sem domínio | `shared/ui/<kebab>.tsx` |
| Formatação de data/número/duração | `shared/lib/format.ts` (nunca formatar à mão) |
| Data/hora ingênua (sem fuso) | `shared/lib/datetime.ts` |
| Tipo de rota real | `shared/api/schema.ts` (alias do gerado) |
| Tipo de rota prevista | `shared/api/planned.ts` + entrada em `PLANNED` |
| Leitura de `import.meta.env` | só `shared/config/*` (e `import.meta.env.DEV` no `app/`; a guarda do mock em `main.tsx`, #292) |
| Token de cor/raio | `src/index.css` (`:root`, `.dark`, `@theme inline`) |
| Item de menu | `app/navigation.ts` (derivado de permissão + módulo) |
| Rota | `app/router.tsx` (lazy por página) |
| Handler do mock | `mocks/handlers/<bc>.ts` |
| Teste | ao lado do arquivo: `x.test.ts(x)` |

## 4. Rotas reais × previstas (ADR 0.0.0004)

- Rota **real** é chamada por `api.get|post|put|patch|delete` (`shared/api/routes.ts`), com o caminho do OpenAPI sem
  `/api/v1` e os parâmetros à parte: `api.get('/units/{unit_id}/stock', { path: { unit_id: unitId } })`. Caminho, método,
  parâmetro, corpo ou resposta fora do contrato gerado reprova no `npm run typecheck`
  ([ADR 0.0.0008](adr/0_0_0008-relative-imports-and-typed-routes.md)). `apiFetch` é a base dela: fora de `shared/`, só em teste.
- Rota **prevista** usa `fetchPlanned`, com `planned: PLANNED.<chave>`. No modo `live` o cliente não chama a rede e lança
  `ApiError` `not_available`; a tela mostra `NotAvailableState` com a Stage do backend. No modo `mock`
  o servidor em memória a serve e a tela mostra `PreviewNotice`.
- Quando o backend entregar: rodar `npm run gen:api`, trocar o tipo em `planned.ts` por alias em `schema.ts`,
  passar a chamada de `fetchPlanned` para `api` e tirar a entrada de `PLANNED`. A feature não muda.
- Utilitário que só existe no servidor de demonstração (`/__mock/…`) usa `fetchMockOnly`.

## 5. Molde de uma tela de dados

1. Leitura por `useQuery` (hook da entity ou da feature) — chave em `xxxKeys`.
2. Quatro estados exclusivos: `PageSkeleton`/`Skeleton` (carregando) → `ErrorState` (erro, inclui 403 e
   "em desenvolvimento") → `EmptyState` (vazio, com a ação que resolve) → dado.
3. Mutação por `useMutation` → `invalidateQueries` da chave afetada → `toast.success` com o que aconteceu.
   Erro de mutação aparece **no formulário/diálogo** (`FormError`), não só em toast.
4. Formulário: `react-hook-form` + `zod` (validação no cliente espelhando os limites do backend — o 422 de
   schema do servidor é constante e não diz qual campo falhou).
5. Ação destrutiva: `ConfirmDialog` com verbo específico ("Desligar Ana").
6. Esconda o que o papel não pode (`useSession().can(...)`, `<Can>`), mas trate o 403 mesmo assim.

## 6. Testes

- Vitest + Testing Library (jsdom). Consultar por **papel acessível** (`getByRole`), não por classe.
- Hooks/páginas: preferir o **servidor mock real** (`createMockTransport({ persist: false, latencyMs: 0 })`
  instalado com `setTransport`) em vez de mockar `apiFetch` — o teste exercita contrato, erro e permissão.
  Helper: `src/test/render.tsx`.
- Gate de cobertura global em `vitest.config.ts` (arquivo novo sem teste derruba a média).
