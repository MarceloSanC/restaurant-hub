---
name: frontend-architecture
description: Onde cada arquivo vai e como integrar uma rota do backend no restaurant-hub-frontend (app → features → entities → shared; mocks). Use ANTES de criar arquivo, feature, tela, hook de dados, mutação, tipo de contrato ou handler de mock, e quando perguntarem "onde isso fica?".
---

# Arquitetura do restaurant-hub-frontend

Fonte única: [`frontend/docs/LAYOUT.md`](../../../frontend/docs/LAYOUT.md). Esta skill é o roteiro de execução.

## Checklist — nova tela de um recurso

1. **Contrato.** Rota real → `npm run gen:api` e alias em `src/shared/api/schema.ts`. Rota prevista →
   tipo em `src/shared/api/planned.ts` (marcado INFERRED) + entrada em `PLANNED` com a Stage.
2. **Chamada.** Em `src/entities/<recurso>/api.ts` (`xxxApi.metodo` + `xxxKeys`). Rota real usa `api.get|post|…` de
   `@/shared/api/routes` (caminho do OpenAPI, parâmetros em `path`); rota prevista usa `fetchPlanned` com
   `planned: PLANNED.<chave>`.
3. **Mock.** Handler em `src/mocks/handlers/<bc>.ts` com a MESMA semântica do backend (status, envelope
   `{detail, type}`, 403 para unidade não visível, guardas de domínio). Rota sem handler = 404 alto no console.
4. **Leitura.** `useQuery` — na entity se mais de uma feature usa; senão na feature.
5. **Tela.** `src/features/<x>/<Nome>Page.tsx`, exportada no `index.ts`; rota lazy em `src/app/router.tsx`;
   item de menu em `src/app/navigation.ts` (derivado de permissão/módulo).
6. **Estados.** skeleton → `ErrorState` (já trata 403 e "em desenvolvimento") → `EmptyState` → dado.
   Recurso previsto: `PreviewNotice` no topo + `PreviewBadge` no título.
7. **Mutação.** `useMutation` → `queryClient.invalidateQueries({ queryKey })` → `toast.success`. Erro no
   formulário/diálogo (`FormError`/`ConfirmDialog`).
8. **Formulário.** `react-hook-form` + `zod`, limites do backend replicados no cliente (o 422 de schema do
   servidor é constante e não diz o campo).
9. **Teste.** `src/test/render.tsx` → `renderPage(<Page/>, { route, path, as: 'manager' })` contra o mock real.
   Cubra: renderiza dado, vazio (`scenario: 'empty'`), a mutação principal, e o erro de domínio mais provável.
10. **Gate.** `npm run check`.

## Proibições (o ESLint pega as de import)

- Feature importando feature ou `mocks/`; entity por caminho interno; `generated/types.ts` fora de `shared/api`.
- `fetch` direto e `apiFetch` fora de `shared/` e de teste (sempre `api` ou `fetchPlanned`); import relativo que sai
  da feature ou da entity (use `@/`); `import.meta.env` fora de `shared/config`.
- Cor crua, `dark:`, `space-y-*`; formatação de data/hora/duração à mão; `toISOString()` em horário de parede.
- Chamar `/auth/refresh` fora de `entities/session/refresh.ts` (reuso de refresh derruba todas as sessões).
