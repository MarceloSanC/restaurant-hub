---
title: ADR 0.0.0035 — A restaurant lists its accounts and edits their role and units under the creation rule, one edit at a time per restaurant
description: Architecture Decision Record
when-use: Reference before changing who sees or edits an account, before adding a write that touches `users.role` or `unit_memberships`, before purging setup tokens, or before adding account deactivation (issue 259)
keywords: [adr, identity, users, role, units, membership, last-owner, sessions, revocation, concurrency, lock, pending, pagination, issue-328]
status: accepted
created_at: 2026-12-28
updated_at: 2026-12-28
adr_id: "0.0.0035"
decision: '`GET /users` returns the accounts of the token''s restaurant that the actor sees (owner: all; manager and hr: own account plus accounts sharing a unit), unpaginated, with `status` pending or active derived from an unconsumed invitation. `PATCH /users/{user_id}` with `{role?, unit_ids?}` changes role and replaces the unit list; the actor must hold the requirement of *creating* the account both as it is and as it would be, may not edit itself (409), and may not leave the restaurant without an active owner (409). The decision is taken inside the unit of work after locking the restaurant row, and the account sessions are revoked in the same unit when access shrinks.'
context_stage: 0.0-global
bounded_context: transversal
---

# ADR 0.0.0035 — Listing accounts and editing their role and units

> ADRs are written and consumed in **English**, even when the rest of the project docs are in
> Portuguese. Short ADR (Nygard form): one written for an N2 change of
> [`COMO-TRABALHAMOS.md`](../COMO-TRABALHAMOS.md).

## Status

`accepted` — the scope (list with role, units and status; edit under the creation rule; last owner
protected; sessions revoked when access shrinks) is issue #328's. The points it left open are closed
below by the existing rules of the project or by measurement.

## Context

- An account's role and units were fixed at creation, and nobody could see who had accepted an
  invitation (requests #3 and #4 of `frontend/docs/backend-requests.md`).
- "Nobody grants what they do not hold" exists as `required_permissions_for_role`
  ([ADR 2.4.0003](./2_4_0003-authorization-composition-at-boundary.md) §2, with the named exception
  of issue #269), authorized by the use case
  ([ADR 0.0.0020](./0_0_0020-identity-use-cases-authorize-their-own-target.md)).
- The access decision reloads the user on every request, so a stored change is effective at once. A
  refresh token, however, survives until revoked.
- The other identity use cases check first and open the unit of work only around the writes
  ([ADR 2.6.0001](./2_6_0001-identity-unit-of-work-port-and-ambient-connection.md) §2). For "at
  least one owner remains", that order loses to two concurrent demotions.

## Decision

1. **New permission `view_users`**, held by the roles that hold `manage_users` (owner, manager, hr)
   and tenant-wide ([ADR 3.4.0008](./3_4_0008-tenant-wide-permissions-exempt-from-unit-scope.md)):
   the list names no unit. It is the first statement of both use cases and what the edge checks.
2. **Who sees which account** is a domain rule, `User.can_view_account`: the owner sees all of the
   tenant; the others, their own and those sharing a unit. A visible account carries **all** its
   units, including those the actor does not see; hiding them would make a full-list edit drop a
   membership unseen. **Pending** means an unconsumed invitation, expired or not. The setup-token
   table is the source, so `purge_expired` now keeps unconsumed invitations. No migration.
3. **Editing requires being able to create the account twice**: as it **is** (current role over
   current units) and as it **would be**. The second half stops granting; the first stops a manager
   from demoting the owner, or from pulling someone out of a unit that is not the manager's. An
   account without units is the owner's business. Consequence of issue #269: a manager may edit
   another manager of the same units, and hr may edit and promote to manager.
   `unit_ids` replaces the list; an omitted field keeps the stored value; an empty body is 422.
   An account of another restaurant and a missing one raise the same `UserNotVisibleError` (403,
   constant body). Editing oneself is `OwnAccessChangeError` (409), for less access too.
4. **The last active owner stays** (`LastOwnerError`, 409). An owner who never set a password does
   not count: nobody can enter with that account. One owner demoting another always leaves the
   actor, so the reachable cases are the platform admin acting as owner
   ([ADR 0.0.0029](./0_0_0029-platform-admin-acts-as-owner-in-a-restaurant.md)) and concurrency.
   Everything the edit decides on, the actor included, is read **inside** the unit of work after
   `lock_access_changes(tenant)`, a `SELECT … FOR NO KEY UPDATE` on the restaurant row: edits of one
   restaurant run one at a time, and the second sees what the first wrote. `NO KEY` does not block
   inserts that lock the same row through a foreign key.
5. **Sessions are revoked in the same unit when access shrinks** (`User.loses_access`: a permission
   or a unit lost; swapping units is a loss). Growing access keeps them.
6. **No pagination.** Measured on 2026-12-28 with synthetic rows (19,906 accounts in
   400 restaurants, PostgreSQL 16 in the worktree container, 30 runs of the use case on the real
   repositories): 47 accounts, median 31 ms and 6 KB; 200 accounts, 33 ms and 25 KB; 1,000 accounts,
   112 ms and 125 KB; always 5 queries. Without an index on `tenant_id` the two tenant scans took
   about 2 ms each. Restaurants have tens of accounts. Revisit when a
   restaurant passes about a thousand accounts, or when a query other than this one filters by
   tenant; an index on `users.tenant_id` comes first.
7. **Audit** is one INFO log line after commit (actor, account, restaurant, roles, unit counts,
   whether sessions fell), without e-mail, as in ADR 0.0.0029 §7.

## Alternatives considered

- **A `status` column on `users`** — rejected: a second source for what the token already says, plus
  a migration and a backfill. Deactivation (issue #259) may bring one.
- **Authorizing only the resulting state** — rejected: that is privilege removal without authority.
- **`SERIALIZABLE` or locking the owner rows** — rejected: the first needs retry in every caller;
  the second does not cover a promotion or the actor losing access in between.
- **404 for a missing account** (what the frontend mock does) — rejected: it would tell a missing
  account from a foreign one ([ADR 2.4.0001](./2_4_0001-http-error-status-mapping.md) §5).

## Consequences

- Any future write to `users.role` or `unit_memberships` of an existing account must take the same
  lock, or the last-owner rule reopens. Account deactivation is the next one.
- The shape differs from the frontend's planned contract: no `employee_ids` (staff data), no
  `disabled` status (issue #259), 403 instead of 404, and a 409 for the last owner.
- Residue: a refresh in flight during the edit may commit a session after the revocation. It grants
  nothing beyond the new access, because access is read from the database.
- Removing a unit does not touch the employee record linked to the login: "my schedule" of that unit
  then answers 403.

## References

- Issue #328, #259, #269, #319; ADRs cited above.
- PostgreSQL 16, *Explicit Locking*, §13.3.2 Row-Level Locks —
  https://www.postgresql.org/docs/16/explicit-locking.html#LOCKING-ROWS

## Nota — a desativação de conta entrou na mesma fila

**2026-12-28 — issue #259 ([ADR 0.0.0036](./0_0_0036-account-deactivation-is-a-flag-every-access-path-reads.md)).** `status`
passa a ter um terceiro valor, `disabled`, que prevalece sobre `pending`. Na regra do último dono
(§4), o dono desativado não conta, como o só convidado; edição e desativação usam a mesma função e a
mesma trava. Editar o acesso de uma conta desativada continua possível e não a reativa. Nota
*append-only*; o corpo acima não foi editado.
