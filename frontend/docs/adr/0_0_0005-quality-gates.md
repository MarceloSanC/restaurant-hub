---
title: ADR 0.0.0005 — Gates de qualidade: typecheck, lint de fronteiras, cobertura global e build
status: accepted
date: 2026-11-09
decision: O gate único é `npm run check` (typecheck + lint + testes com cobertura + build), igual no CI. A cobertura é medida sobre toda a árvore `src/`, sem lista de exclusão de código próprio, e telas são testadas contra o servidor mock real.
context_stage: 1.1-spa-v1
---

# ADR 0.0.0005 — Gates de qualidade

## Contexto

O backend tem `make check` bloqueante e cobertura ≥ 90%. O molde do front tem gate de cobertura por
arquivo ≥ 90%, mas com uma deny-list que deixa de fora `app/`, `auth`, `theme` e quase todo `shared/ui` —
as peças mais reutilizadas — e os testes de página mockam o hook de dados, então não pegam rota sem mock
nem erro de contrato. O CI de lá roda a suíte duas vezes.

## Decisão

1. `npm run check` = `typecheck && lint && test:coverage && build`. O CI roda o mesmo comando, uma vez.
2. Cobertura v8 sobre `src/**/*.{ts,tsx}`; ficam fora só: setup de teste, `main.tsx`, tipos gerados e
   sementes do mock. Arquivo novo sem teste conta 0% e puxa a média.
3. Limiar **global** (não por arquivo) — o valor fica em `vitest.config.ts` e sobe com a base.
4. Teste de tela usa o servidor mock real por `src/test/render.tsx` e consulta por papel acessível.
5. `lint` inclui as fronteiras de camada (ADR 0.0.0001): arquitetura é gate, não revisão.

```
[decision:C] coverage-gate — Limiar por arquivo (molde) ou global?
Escolha: global, sem deny-list de código próprio · Alternativas: por arquivo ≥ 90% com deny-list (molde)
Degrau (C): 1 — já ratificado no projeto: o backend usa limiar global (`fail_under = 90` em `pyproject.toml` › `[tool.coverage.report]`, aplicado pelo alvo `test-gate` do Makefile); o front espelha a forma
Base: levantamento do molde §2 `vitest.config.ts` (deny-list com 20+ entradas) · `restaurant-hub/pyproject.toml` `fail_under = 90` (lido em 2026-11-16)
Verificado: o valor efetivo do limiar e a cobertura medida estão no `technical.md` §Gates desta Stage
Configuração candidata: limiar por arquivo para `shared/` e `entities/` · Reversível: sim
```

## Consequências

- Não existe área "isenta": shell, sessão e primitivas entram na conta.
- Limiar global permite um arquivo fraco se a média segura — por isso o limiar por arquivo para as
  camadas de base fica registrado como evolução.
- Testar contra o mock real custa mais tempo de suíte que mockar o hook, e pega o que aquele não pega.

## Alternativas descartadas

- **Por arquivo com deny-list**: a lista vira o lugar onde a dívida mora.
- **Sem gate de cobertura**: o backend não aceita; o front não tem motivo para aceitar.
