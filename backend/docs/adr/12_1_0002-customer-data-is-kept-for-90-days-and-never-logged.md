---
title: ADR 12.1.0002 — Customer data of a delivery is kept for 90 days, then erased in place, and never reaches a log
description: Architecture Decision Record
when-use: Reference before storing, listing or logging customer data, before adding a field to a delivery, before changing the retention period, or before scheduling the erasure
keywords: [adr, delivery, lgpd, retention, personal-data, erasure, anonymization, logging, hide-parameters, customer]
status: accepted
created_at: 2026-12-28
updated_at: 2026-12-28
adr_id: 12.1.0002
decision: 'Name, phone, address and note of a delivery are erased in place 90 days after it was typed in, keeping amount, status, reason, times and courier; the period is a domain constant and the erasure is a command without a scheduler; customer data stays out of log lines, exception messages, object representations, paths and query strings.'
context_stage: 12.1-delivery-domain
bounded_context: delivery
---

# ADR 12.1.0002 — Retention and exposure of customer data

> Short ADR (Nygard form) for an N2 change of `docs/COMO-TRABALHAMOS.md` §1.

## Status

`accepted` — 2026-12-28 (Stage 12.1, issue #355). The law gives the duty to erase, not a number. The
number is the recommended option, applied because it is reversible while nobody runs the command, and
is listed in the PR for the owner.

## Context

- This is the first module that stores data of the **final customer**, who has no account here.
- The issue requires a declared retention period and no customer data in logs.
- Three paths reach the log without any `logger` call: uvicorn's access log writes path and query
  string; an unhandled `sqlalchemy` error prints the statement parameters; and PostgreSQL adds
  `Failing row contains (…)`, with each value cut at 64 bytes, to a violated `CHECK`, which the driver
  puts in the message.

## Decision

1. **90 days from the moment the delivery was typed in.** The clock starts at creation, and not at the
   end, so that a delivery nobody closed is erased too.
2. **Erase in place.** Name, phone, address and note become null, and the version goes up. Amount,
   status, reason, times and courier stay: they identify no customer.
3. **The period is a constant of the domain** (`CUSTOMER_DATA_RETENTION`); the port receives the
   instant ([ADR 2.3.0004](./2_3_0004-session-retention-and-purge.md)). One command erases for every
   restaurant, `scripts/erase_delivery_customer_data.py`, run from a checkout like the backup. **Its
   use case is the named exclusion of `delivery`** from the rule that every use case authorizes its
   target ([ADR 0.0.0020](./0_0_0020-identity-use-cases-authorize-their-own-target.md) §5): it has no
   actor, crosses restaurants, returns only a count and has no route. Scheduling it is part of the
   hosting work.
4. **Nothing personal in a message or representation.** Domain errors name the field, never the value.
   Fields with customer data are `repr=False`, and so are the name and phone of the courier. No route
   takes customer data in the path or query, so there is no search by customer.
5. **Nor in a database error.** The shared engine uses `hide_parameters=True`, and the delivery adapter
   replaces an unexpected integrity or data error with one that names only the constraint. It is
   raised **outside** the `except`, so that the original is not in its chain, where a traceback would
   print it (the form of `deliver_invitation`, issue #175).

```
[decision:C] customer-data-retention — how long does a delivery keep the customer's name, phone, address and note?
Escolha: 90 days · Alternativas: 30 days (the claim may arrive on the last day and still need an answer); 5 years (CDC art. 27, for damage caused by the product: keeps every address of every customer for a rare case); while the restaurant is a client (no end tied to a purpose) · Degrau (C): 2
Base: Lei 13.709/2018 art. 15, I "verificação de que a finalidade foi alcançada ou de que os dados deixaram de ser necessários ou pertinentes ao alcance da finalidade específica almejada"; art. 16 "Os dados pessoais serão eliminados após o término de seu tratamento", except for the purposes in its items I to IV, none of which covers keeping the address of a customer (I, "cumprimento de obrigação legal ou regulatória", applies to the tax document, which is not here) · Lei 8.078/1990 art. 26, I "trinta dias, tratando-se de fornecimento de serviço e de produtos não duráveis", counted "a partir da entrega efetiva do produto" (§ 1°); a complaint stops the count (§ 2°)
Verificado: parcial→corrigido — evidence-verifier, 2026-12-28 (the exceptions of art. 16 were missing)
Configuração candidata: period per restaurant · Reversível: sim (until the first erasure runs; erased data does not come back)
```

```
[decision:E] sqlalchemy-parameters-in-errors — does an unhandled SQLAlchemy error print the bound values?
Escolha: hide_parameters=True on the shared engine, plus a value-free error in the delivery adapter · Alternativas: rely on the default (prints them) · Degrau (C): —
Base: sqlalchemy@2.0.51 engine/create.py `create_engine` docstring "when set to True, SQL statement parameters will not be displayed in INFO logging nor will they be formatted into the string representation of StatementError objects" · default False
Verificado: sustenta — evidence-verifier, 2026-12-28; that the driver message is outside the option was measured by the test of the adapter
Configuração candidata: nenhuma · Reversível: sim
```

## Alternatives considered

- Deleting the whole delivery — rejected: the restaurant would lose its own numbers, which are not
  personal data.
- Encrypting the fields — rejected: who reads the list needs them in clear, and it does not answer how
  long they are kept.
- Do nothing until a customer asks — rejected: the duty to erase does not depend on a request.

## Consequences

- A repeat customer is typed in again. There is no customer registry.
- After 90 days, "where did we deliver this?" has no answer.
- **Until the command is scheduled, nothing is erased.** The first erasure falls due 90 days after the
  first delivery.
- **Backups keep erased data, and their own retention is not decided** (runbook, Step 3): until it is,
  the 90 days have no ceiling there. A restore must be followed by the command.
- The PostgreSQL **server** log is outside this: a violated `CHECK` writes the row there. Every `CHECK`
  repeats a rule the domain already enforced, so only a defect reaches it.
- When a restaurant leaves, what is younger than 90 days is not erased by this command. Erasing a
  whole restaurant does not exist yet, in any module.
- The map link of a stop (12.3) sends the address to a third party in a URL, and orders from the PDV
  (12.5) can rewrite what was erased. Each has to be decided in its Stage.
- Hiding parameters makes every unexpected database error harder to diagnose, in all modules.

## References

- Issue #355; `docs/domain/delivery/own-deliveries.md` §7.
- BRASIL. **Lei nº 13.709/2018**, arts. 6º, III; 15, I; 16. BRASIL. **Lei nº 8.078/1990**, arts. 26 and
  27. Consolidated texts at planalto.gov.br. Accessed: 28 Dec. 2026.
- SQLAlchemy 2.0, `create_engine`, `hide_parameters`.
