---
title: ADR 9.6.0001 — Redoing a sales day replaces its depletion, and a later count closes the ingredient for that day
description: Architecture Decision Record
when-use: Reference before changing how a day of sales leaves the stock, what a count does to a day already depleted, the rounding of the consumption, or before adding real-time depletion or a history of recipes
keywords: [adr, inventory, stock, sales, depletion, recipe, ledger, idempotency, count, cutoff, timezone, rounding, concurrency]
status: accepted
created_at: 2026-12-28
updated_at: 2026-12-28
adr_id: 9.6.0001
decision: 'PUT on the day makes the ledger say what the day consumed: it compares, per ingredient, the consumption by the current recipes with the active line of kind sale for that day, writes nothing where they agree, and a reversal plus a new line where they differ. An ingredient counted after the day is neither reversed nor depleted, and the others go on. The total of the day is rounded once per ingredient, half to even. A lock on the day orders simultaneous requests, and a unique index on (day, ingredient, revision) refuses a writer that skips it.'
context_stage: 9.6-sales-depletion
bounded_context: inventory
---

# ADR 9.6.0001 — How a day of sales leaves the stock

> Short ADR (Nygard form) for an N2 change of `docs/COMO-TRABALHAMOS.md` §1.

## Status

`accepted` — 2026-12-28 (Stage 9.6, issue #383). The issue gives the rules (sold times recipe,
redoing replaces, no double correction after a count). How §3 treats the count is a product question:
the recommended option was applied, and it is listed in the PR for the owner.

Answers what [ADR 9.4.0001](./9_4_0001-an-invoice-enters-the-ledger-whole-and-once-and-leaves-whole.md)
left open for this Stage: its §5 refuses the whole invoice, and §3 here decides per ingredient.

## Context

- [ADR 9.2.0001](./9_2_0001-stock-balance-is-read-from-the-last-ledger-line.md) §6 asks each origin
  for its own kind, its own reference column and the key that stops a second entry. Its §5 refuses to
  reverse a line older than a count, because the count already holds the true balance.
- [ADR 10.1.0001](./10_1_0001-a-sales-day-is-replaced-whole-under-a-unit-lock.md): a day of
  sales is replaced whole, and may be sent again days later, with the same content or another.
- [ADR 9.5.0001](./9_5_0001-a-recipe-is-replaced-whole-under-a-version-and-guarded-by-manage-products.md):
  there is no history of recipes, and the consumption is computed without rounding.
- The usual order in a restaurant is to count in the morning and to import the sales of the day before
  later on. The count comes **before** the first depletion, and already saw the food gone.

## Decision

1. **One idempotent route.** `PUT /units/{unit_id}/sales-depletions/{day}` has no body and makes the
   ledger match the day. For each ingredient it compares the consumption with the active line of the
   day: equal, nothing is written; different, a `reversal` and a new `sale` line; gone from the day, a
   `reversal`. A redo that changes nothing leaves the record of the day as it was. `GET` on the same
   path makes the same comparison and writes nothing: it is the preview before the first time, and
   `up_to_date: false` afterwards says that a redo would change something.
2. **Everything is read now:** the sale, the product of each code and the recipe. What was depleted
   does not change when a recipe changes; redoing uses the current one, and `recipes_as_of` says so.
3. **A count after the day closes the ingredient for that day.** It is not reversed nor depleted, the
   answer marks it `counted`, and the other ingredients go on. "After the day" is read two ways:
   - with an active line of the day in the ledger, by the **order of the ledger**, which is exact;
   - without one, by the instant of the last count: at or after the **end of the day**, or after the
     **first depletion** of the day if that came earlier. The day ends at 05:00 of the next morning
     in the timezone of the unit, the default cutoff of the operational day
     ([ADR 4.1.0002](./4_1_0002-weekly-period-operational-day-and-allocation-hours.md),
     [ADR 4.1.0005](./4_1_0005-unit-timezone-owned-by-identity.md)).
4. **Rounded once per ingredient and day**, half to even, to the scale of the measure, as the invoice
   does. A total that rounds to zero writes no line. A total above the maximum of a quantity refuses
   the day with `422 invalid_quantity`, naming the ingredient.
5. **What was sold and did not leave the stock is listed, not refused** (`not_depleted`, with
   `no_product` or `no_recipe`). It is computed at each request and not stored.
6. **One line of a day is not reversed alone** (`409 entry_belongs_to_sales_day`): redoing the day
   would find it missing and write it again.
7. **Locks:** the day (advisory lock, because the first time there is no row to lock), then the
   ingredients, then the ledgers in ingredient order, the order of the invoice. The unique index
   `uq_stock_entries_sales_day` on the day, the ingredient and the revision is the key ADR 9.2.0001 §6
   asks for: a writer that skipped the lock would compute the same revision and be refused.
8. **Permission:** `manage_stock` of the unit
   ([ADR 9.2.0002](./9_2_0002-one-unit-permission-covers-stock-and-renaming-is-the-owners.md)). It
   shows the quantities sold, without values, and does not ask for the permission of `pos`.

```
[decision:P] count-after-the-day — what does a redo do with an ingredient counted after the day?
Escolha: skip that ingredient, for good, and go on with the others · Alternativas: refuse the whole day, as the invoice does (one counted ingredient would block the correction of all the others, and with counts every morning no day could be depleted after the count); reverse and enter again anyway (corrects the balance twice); insert the line before the count (the ledger only grows) · Recomendada: a primeira
Base: ADR 9.2.0001 §5 (the count holds the true balance) · issue #383, acceptance: "sem corrigir o saldo duas vezes" · ADR 9.4.0001 rejected the skip because an invoice enters again in a second operation; a redo is one operation
Configuração candidata: nenhuma · Reversível: sim
```

```
[decision:C] same-day-twice — what stops two simultaneous requests from depleting the day twice?
Escolha: transactional advisory lock on the day, with a unique index behind it · Alternativas: insert the header first, as the invoice does (the day exists already on every redo); version sent by the client (the operation has nothing to edit, and the loser would have to retry) · Degrau (C): 1
Base: ADR 4.4.0003 (transactional advisory lock on the unit, for the schedule) · ADR 9.2.0001 §6 · test_sales_depletion_concurrency.py
Verificado: não verificado (§4.2) — project rules and tests of this repository, no external source
Configuração candidata: nenhuma · Reversível: sim
```

## Alternatives considered

- Reverse everything and write everything again on each redo — rejected: two lines per ingredient each
  time someone repeats the request, and the count rule would close ingredients that did not change.
- Store the import instant of the sale, or its products, and redo only when they change (ADR 10.1.0001
  expected this) — rejected: a recipe or a code may change with the same sale. Comparing the
  consumption covers the three.
- Store the recipes used in the depletion — rejected: the ledger already holds what left the stock.
- Deplete automatically at the import — rejected: out of the scope of the issue, and it would tie
  `pos` to `inventory`.
- Do nothing (losses typed by hand) — rejected: it is the work the Stage removes.

## Consequences

- **Declared limit: a count at closing time.** Someone who counts at 23:30, before the cutoff, already
  saw the consumption of the day, but the first depletion does not know it and deducts the day again.
  The next count corrects it. The hour alone does not tell this count from one made in the middle of
  the day, over which part of the deduction is right.
- **Declared limit: a day depleted while it was still open.** An ingredient counted after that partial
  depletion is closed, and the rest of the day is not deducted from it. `consumed` larger than
  `depleted` on a line marked `counted` shows it.
- The cutoff is fixed at 05:00 and does not follow the setting of the schedule: that belongs to
  `scheduling`, which `inventory` does not read.
- A consumption below the smallest place of the measure (0.3 g in a whole day) is not deducted.
- A sale imported between the reading and the lock is not in the result, as if it had arrived right
  after; the `GET` then says `up_to_date: false`.
- There is no route to undo a day: the sale is corrected in `pos` and the day redone. A day sent as
  "no sales" undoes everything.
- A code moved to another product changes what a redo deducts, as ADR 9.1.0001 foresaw.
- Migration `0027` refuses to go back while the ledger has sale lines.

## References

- Issue #383; roadmap Stage 9.6; `docs/domain/inventory/stock-ledger.md` §9;
  `docs/domain/inventory/recipes.md` §4.

## Nota — a baixa do dia aberto continua aceita, e a tela diz que é parcial

**2026-12-29 — issue #440.** A issue supunha que baixar com o dia aberto, contar e refazer com a venda completa
descontava a mesma venda duas vezes. **Não desconta:** §3 já encerra o insumo contado depois da baixa
(`test_com_o_dia_aberto_baixar_contar_e_refazer_nao_desconta_a_venda_duas_vezes`). O que sobra é o limite já
declarado em §Consequences: o que o insumo contado gastar depois da contagem não sai do estoque.

```
[decision:P] open-day-depletion — o que fazer com a baixa pedida com o dia aberto?
Escolha: aceitar, e a tela dizer que a baixa é parcial e o que acontece com o insumo contado · Alternativas: recusar o dia aberto (409); no insumo contado, baixar só a diferença entre a venda completa e a parcial · Recomendada: a primeira
Base: um exemplo, em ovos: 100 na prateleira, 12 saem até a baixa das 15h, 6 até a contagem das 16h (82) e 12 até o fim do dia; o certo é 70. Aceitar deixa 82, com `counted` e `consumed` maior que `depleted` na linha. Recusar deixa 52: sem a baixa parcial, a contagem com o dia aberto não encerra o insumo (§3), a venda inteira sai por cima dela, e nada na resposta avisa. Baixar só a diferença deixa 64, e desconta duas vezes os 6 vendidos entre a baixa e a contagem
Verificado: teste e contas desta sessão; decisão aplicada pela sessão, a confirmar pelo dono no PR
Configuração candidata: nenhuma · Reversível: sim (nada do que é gravado muda)
```

Nota *append-only*; o corpo acima não foi editado.
