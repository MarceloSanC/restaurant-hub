---
title: ADR 0.0.0001 — Camadas app → features → entities → shared, enforçadas por lint
status: accepted
date: 2026-11-09
decision: A SPA tem quatro camadas com import em uma direção só (app → features → entities → shared) mais `mocks → shared`; feature não importa feature; entity só pelo index. A regra é verificada pelo ESLint (`no-restricted-imports` por pasta), não por revisão.
context_stage: 1.1-spa-v1
---

# ADR 0.0.0001 — Camadas enforçadas por lint

## Contexto

O molde (`erp-intel-frontend`) tem `app / features / shared` e a regra "shared não conhece domínio",
verificada só por revisão. O levantamento achou a regra violada na prática: quatro páginas importam
`features/financial` e `features/auth/useAuth` — porque não havia lugar para o que é **negócio
compartilhado** (sessão, unidade em foco). Aqui o problema seria maior: sessão, unidades, equipe e
escala são usados por quase toda tela (o editor de escala precisa da equipe; a home precisa de tudo).

## Decisão

1. Quatro camadas, import só para a direita: `app → features → entities → shared`. `mocks → shared`.
2. `entities/` guarda o modelo de negócio compartilhado (API do recurso, chaves de cache, hooks de
   leitura, rótulos e regras): `session`, `workspace`, `staff`, `schedule`, `modules`.
3. Feature não importa feature; composição entre features é do `app/` (router, seções de configuração).
4. Entity é consumida pelo `index.ts`; tipos de contrato só por `shared/api/schema|planned`.
5. `shared` que precisa de algo de cima define uma **porta** e quem está acima a preenche
   (`configureAuth`, `setTransport`, `registerDemoAccounts`).
6. Tudo isso é regra de ESLint em `eslint.config.js`; violar reprova o `npm run lint`.

```
[decision:C] layers — Como evitar import cruzado entre features sem empurrar negócio para shared?
Escolha: camada entities + lint por pasta · Alternativas: (a) só app/features/shared com exceções toleradas (molde); (b) Feature-Sliced Design completo (7 camadas); (c) eslint-plugin-boundaries
Degrau (C): 4 — a mais reversível que não fecha evolução: é o molde + 1 camada; migrar para FSD completo é renomear pastas
Base: levantamento do erp-intel-frontend §3.1 (violação tolerada features→features) · eslint@10 `no-restricted-imports` (regra nativa, sem dependência nova)
Verificado: `npm run lint` reprova um import `@/features/x` dentro de `src/features/y` (testado ao escrever a regra)
Configuração candidata: nenhuma · Reversível: sim
```

## Consequências

- Uma tela nova é local à sua feature; o que duas features precisam sobe para `entities`.
- O lint barra import por caminho com alias; import relativo que escape da própria feature
  (`../../outra`) não é pego pela regra — fica para revisão e para um gate AST futuro.
- `mocks/` não pode importar `entities/`, então os defaults de validação existem em dois lugares
  (`entities/schedule/model.ts` e `mocks/seed/defaults.ts`); `src/test/defaults-parity.test.ts` compara os dois.

## Alternativas descartadas

- **Molde sem `entities`**: reproduz a violação já observada.
- **FSD completo** (`pages/widgets/features/entities/shared`): camadas que este app ainda não precisa.
- **`eslint-plugin-boundaries`**: mais expressivo, mas é dependência nova para o que a regra nativa cobre.
