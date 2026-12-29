---
title: ADR 0.0.0039 — An account has an optional name, shown to whoever already reads what it recorded
description: Architecture Decision Record
when-use: Reference before using the name of an account for anything new, before showing who recorded something, or before reading account names from another bounded context
keywords: [adr, identity, inventory, ordering, pos, staff, name, personal-data, lgpd, author, facade, batch]
status: accepted
created_at: 2026-12-29
updated_at: 2026-12-29
adr_id: 0.0.0039
decision: The account stores an optional name whose only purpose is to say who the person is inside the restaurant; the person edits it, and the readings that carried only the author id also carry the name, read in one batch from identity within the same restaurant
context_stage: issue-437-account-name
bounded_context: transversal
---

# ADR 0.0.0039 — The name of the account and of the author

> Short ADR (Nygard form) for an N2 change of `docs/COMO-TRABALHAMOS.md` §1.

## Status

`accepted` — 2026-12-29 (issue #437; amended the same day by #456, §Decision 5). Closed by convention (record below).

## Context

- The account had e-mail, role and restaurant, and no name
  ([ADR 13.5.0001](./13_5_0001-self-signup-is-a-pending-record-until-the-email-is-confirmed.md)
  §Consequences). The stock history, the received invoices, the table order and the sales day return
  only the id of who recorded them.
- The manager does not see the owner's account in `GET /users`, and the employee sees none
  ([ADR 0.0.0035](./0_0_0035-listing-accounts-and-editing-role-and-units.md)):
  the screens cannot resolve the id.
- The existing accounts have no name, and today's screens do not send one.

## Decision

1. **`users.name` is optional everywhere.** No name is a valid state and no access rule reads it.
   1 to 120 characters, kept as written ([ADR 2.3.0005](./2_3_0005-names-persisted-verbatim.md)); the
   limit is the one of the public sign-up.
2. **It enters with the account**: the sign-up (the owner's name already asked there), the invitation,
   the account created by someone else, the restaurant provisioned by the platform, and the employee
   login, which copies the name of the employee record. It is a copy: renaming the record later does
   not rename the account.
3. **A copied name never blocks the account.** The employee record has no maximum length; a name the
   account refuses is left out. Who types a name gets a 422.
4. **Only the person edits it**, with `PUT /me/name`; `null` erases it. The route authenticates and does
   not authorize, as `GET /me` ([ADR 0.0.0026](./0_0_0026-a-login-reads-its-own-account-and-units-at-get-me.md) §4):
   the request cannot name another account.
5. **Four readings carry the author's name** next to the id: stock entries, received invoices (who
   received and who reversed), the orders of a table service and of the kitchen queue, and the sales day.
   Each page makes **one** reading, through `IdentityAccountNameFacade`, addressed by the restaurant.
   The answers to writes do not carry it: who wrote is who asks.
   **Amended on 2026-12-29** (issue #456): a fifth reading, `GET /units/{u}/sales-depletions/{day}`,
   carries `depleted_by_name` by the same rule; whoever reads it already reads the stock entries.
6. **No name is `null`**: an account without one, an account of no restaurant (the platform
   administrator acting as owner) and an unknown one look the same. The e-mail is never a substitute.

### Personal data

- **Purpose:** tell the people of a restaurant who recorded something. Any other use needs a new
  decision.
- **Who sees it:** the person; who lists the accounts (`view_users`); and who already reads the
  pages above, the employee included in the orders. Never the customer at the table, the courier link
  or another restaurant.
- **Deactivated account:** the name stays, and the history keeps saying who recorded. The person has
  no access to erase it any more: see Consequences.
- **Where it does not go:** log lines, error messages and route addresses. The value object leaves it
  out of `repr`, and the change is a `PUT` with the name in the body.

```
[decision:C] author-name-source — where does the name shown next to an entry come from?
Escolha: the account in identity, read at the moment of the reading · Alternativas: the name copied into each entry; the employee record of staff; the e-mail · Degrau (C): 1
Base: ADR 0.0.0034 (a module reads its neighbour through the owner's facade) · ADR 4.6.0001 §4 (batch reading of accounts addressed by the restaurant)
Verificado: não verificado (§4.2) — the base is this repository, read in this session
Configuração candidata: nenhuma · Reversível: sim
```

## Alternatives considered

- The name copied into each entry — rejected: personal data spread over append-only books, which the
  person could never correct.
- The name of the employee record — rejected: the owner and the manager may have none, and a person has
  one record per unit.
- The e-mail when there is no name — rejected: it would show the owner's e-mail to who does not see it
  today.
- Filling the existing accounts from the employee records in the migration — rejected: a migration of
  identity would read the tables of staff. The person fills the name, or stays without it.

## Consequences

- A correction of the name changes what the old entries show.
- A page of 200 entries costs one more query, by primary key.
- If identity cannot be read, the page fails as a whole: the name is in the same database.
- **Declared limit:** nobody but the person edits the name, so the wrong name in an invitation stays
  until the person enters. The name of a deactivated account is only erased by reactivating it or by
  hand in the database. How long to keep the accounts of who left is a question for the owner of the
  platform.
- A suspended restaurant is read-only ([ADR 13.4.0001](./13_4_0001-a-suspended-restaurant-only-reads-through-one-write-gate.md)),
  and that includes `PUT /me/name`.

## References

- Issue #437; requests #19, #23 and #26 of `frontend/docs/backend-requests.md`.
- [ADR 0.0.0020](./0_0_0020-identity-use-cases-authorize-their-own-target.md), inventory of the use cases
  that do not authorize.
