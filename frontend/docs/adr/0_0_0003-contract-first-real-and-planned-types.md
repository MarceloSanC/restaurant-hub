---
title: ADR 0.0.0003 — Contrato primeiro: tipos reais gerados, tipos previstos à mão e separados
status: accepted
date: 2026-11-09
decision: Tipos de rotas reais são gerados do OpenAPI do backend (snapshot versionado) e chegam ao app por `schema.ts`. Tipos de rotas ainda não implementadas são escritos à mão em `planned.ts`, marcados INFERRED, com um registro `PLANNED` que diz qual Stage do backend entrega cada uma. Nenhuma feature importa o arquivo gerado.
context_stage: 1.1-spa-v1
---

# ADR 0.0.0003 — Tipos reais gerados, previstos separados

## Contexto

O overview do produto pede contract-first com `openapi-typescript`. O molde tem o script `gen:api`, mas o
arquivo "gerado" foi escrito à mão. Aqui o backend expõe 27 operações reais — e a Stage pede telas também
para o que está só **previsto** (escala, ponto, hub), cujo contrato não existe em OpenAPI nenhum.

## Decisão

1. `src/shared/api/generated/types.ts` é saída do `openapi-typescript` sobre o OpenAPI do backend.
   O `openapi.snapshot.json` é versionado: `npm run gen:api:snapshot` regenera sem backend no ar, e o
   diff do snapshot num PR mostra a mudança de contrato.
2. `schema.ts` faz os aliases e os estreitamentos que o OpenAPI perde (`WorkloadProfile` discriminado,
   `Role`, `DayPeriod`).
3. `planned.ts` guarda os contratos previstos, derivados dos DTOs da application do backend (escala), dos
   concepts em andamento (3.11, 4.8) e do roadmap. Cada um é marcado INFERRED.
4. `PLANNED` mapeia cada recurso previsto à Stage do backend (ou `null` = lacuna sem Stage).
5. Promoção de previsto a real: `gen:api` → alias em `schema.ts` → sai de `planned.ts` e de `PLANNED`.
   A feature não muda.

```
[decision:C] planned-types — Onde vivem os tipos de rotas que o backend ainda não tem?
Escolha: arquivo separado `planned.ts` + registro `PLANNED` · Alternativas: (a) misturados em schema.ts; (b) estender o OpenAPI à mão; (c) não tipar e esperar o backend
Degrau (C): 4 — a mais reversível: promover é mover um alias; o gerado nunca é editado
Base: levantamento do molde §3.5 (arquivo "gerado" escrito à mão perdeu a garantia) · `scheduling/application/dtos/*.py` do backend como fonte dos campos
Verificado: os 32 schemas do OpenAPI real compilam via `components['schemas']`; campos da escala conferidos contra os DTOs (survey-backend §C.5)
Reversível: sim
```
```
[decision:C] scheduling-wire — Qual forma HTTP assumir para a escala (4.5 ainda em draft)?
Escolha: unidade no path como em staff (`/units/{u}/schedules…`), discriminador `op` nas operações, erros com `code`
Alternativas: tenant/unidade no corpo; um endpoint por operação
Degrau (C): 1 — já ratificado no projeto: ADR 3.6.0001 do backend ("o path endereça o registro") e ADR 0.0.0005 (tenant vem do token)
Verificado: não verificado (§4.2) — é contrato futuro; quando a 4.5 fechar, o diff do snapshot decide
Configuração candidata: nenhuma · Reversível: sim — a forma está isolada em `entities/schedule/api.ts` e no handler do mock
```

## Consequências

- O que é real e o que é suposição fica visível no import (`schema` × `planned`) e na tela (selo "Prévia").
- Contrato previsto pode divergir do que a Stage decidir; o custo é trocar tipos e um arquivo de API.
- Mudança no backend aparece como diff de `openapi.snapshot.json`.

## Alternativas descartadas

- **Editar o gerado** ou **estender o OpenAPI à mão**: perde-se a garantia de que o gerado é o backend.
- **Não tipar o previsto**: a Stage pede as telas agora; sem tipo, o mock e a tela divergem em silêncio.
