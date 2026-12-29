---
title: ADR 0.0.0008 — Import relativo só dentro do módulo, e a chamada HTTP amarrada à rota do contrato
status: accepted
date: 2026-12-29
decision: "Uma regra local do ESLint só aceita import relativo dentro da própria feature, entity ou camada; para sair, o alias `@/`, que as fronteiras conferem. As rotas reais são chamadas por `api.get|post|put|patch|delete` (`shared/api/routes.ts`), que confere caminho, método, parâmetros, corpo e resposta no `paths` gerado; `apiFetch` fica proibido em `app/`, `features/` e `entities/`."
context_stage: "issue #291"
---

# ADR 0.0.0008 — Import relativo e rota do contrato

## Contexto

Duas proteções valiam menos do que a documentação dizia (issue #291). As fronteiras de camada casam com o
alias `@/`, e um `../employees` dentro de `features/hub` passava no lint. E `apiFetch<T>(caminho, { body })`
conferia só a resposta, contra o tipo que a própria chamada afirmava: rota renomeada ou corpo mudado no
backend não reprovava o `tsc`.

## Decisão

1. **Import relativo** só dentro do módulo: a feature, a entity, ou a camada inteira nas demais. A regra
   `boundaries/relative` (`eslint/relative-boundary.js`) resolve o caminho; o que sai do módulo tem de usar o
   alias, e aí as fronteiras de sempre decidem. A raiz de `src/` (`main.tsx`, `App.tsx`) monta as camadas e
   fica de fora. `eslint.config.test.js` prova as duas coisas com a configuração de verdade.
2. **Rota real** passa por `api`, que recebe o caminho do OpenAPI sem `/api/v1` e os parâmetros à parte. São só
   tipos sobre o `apiFetch`: sessão, erro e transporte não mudam. A prova está em `routes.test.ts`.
3. **Rota prevista** usa `fetchPlanned`, com o `planned:`; utilitário da demonstração, `fetchMockOnly`.
4. **Resposta mais estreita que o contrato** (`string` que no fio só tem alguns valores): o tipo fica em
   `schema.ts` e a chamada o afirma com `as Promise<T>`. O `tsc` recusa a afirmação que não tem a ver com a rota.
5. **Testes** seguem com `apiFetch`: os do mock mandam de propósito o que o contrato recusa.

## Consequências

- Regravar o contrato (`gen:api`) aponta no `npm run typecheck` cada chamada que deixou de valer.
- O gerado marca como obrigatório no corpo o campo que tem valor padrão no backend. Onde o app o omite (as
  operações da escala), o corpo é afirmado.
- O alias num `import()` dinâmico continua fora das fronteiras: `no-restricted-imports` não o lê. Só o `app/` o usa.

## Alternativas descartadas

- **`eslint-plugin-boundaries`**: dependência nova para o que uma regra de 60 linhas faz.
- **`no-restricted-imports` por profundidade (`../../*`)**: não sabe em que pasta o arquivo está; barraria o
  `../api` de um componente ou deixaria passar o `../employees`.
- **`openapi-fetch`**: traria um segundo cliente, com erro e autenticação próprios, ou uma casca sobre ele.
- **Conferir o caminho montado por template**: `/units/${string}` aceita qualquer coisa depois da barra.
