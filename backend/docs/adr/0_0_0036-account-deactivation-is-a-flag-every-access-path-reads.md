---
title: ADR 0.0.0036 — Owner and hr deactivate and reactivate accounts; the state is a flag on the user that every access path reads
description: Architecture Decision Record
when-use: Reference before changing who may deactivate an account, before adding a path that authenticates, authorizes or e-mails a login, or before linking account state to the employee record
keywords: [adr, identity, users, is_active, deactivation, reactivation, disabled, sessions, access-token, last-owner, hr, enumeration, notification, issue-259]
status: accepted
created_at: 2026-12-28
updated_at: 2026-12-28
adr_id: "0.0.0036"
decision: '`users.is_active` (migration 0012) is changed only by `POST /users/{user_id}/deactivation` and `/reactivation`, under the new unit-scoped permission `deactivate_users` (owner and hr) plus a role reach (`Role.can_deactivate`: hr reaches manager and employee). Nobody changes the state of their own account (409) nor deactivates the last owner able to enter (409). A disabled account is refused by the access decision itself (401 on an unexpired access token), by login, refresh, password reset and setup token with the public answer of an unknown account, and is omitted from `IdentityFacade.login_emails`. Sessions are revoked in the same unit both ways. The employee record is untouched.'
context_stage: 0.0-global
bounded_context: transversal
---

# ADR 0.0.0036 — Deactivating and reactivating an account

> ADRs are written and consumed in **English**, even when the rest of the project docs are in
> Portuguese. Short ADR (Nygard form): one written for an N2 change of
> [`COMO-TRABALHAMOS.md`](../COMO-TRABALHAMOS.md).

## Status

`accepted` — who may do it is the product owner's decision of 2026-12-28 (issue #259): owner, the
platform admin acting as owner, and hr, who reaches manager and employee accounts; nobody
deactivates their own account nor the last owner's; sessions fall at once; it is an act separate
from terminating the employee. The points left open are closed below by existing rules of the
project; the two that touch the product are reversible and listed under Consequences.

## Context

- [ADR 3.5.0003](./3_5_0003-termination-revokes-sessions-account-remains.md) §5 deferred
  `User.is_active` until the first self-service permission of `employee`, granted since.
  [ADR 3.8.0001](./3_8_0001-termination-revokes-only-access-the-record-grants.md) §4 fixed that
  termination never deactivates the account.
- Every bounded context decides access through `AuthorizeActionUseCase`, which reloads the user on
  each request.
- [ADR 0.0.0035](./0_0_0035-listing-accounts-and-editing-role-and-units.md) brought the account
  list with `status`, the last-owner rule, the per-restaurant queue and the session revocation, and
  states that any write affecting the last owner must join that queue.

## Decision

1. **State.** `users.is_active BOOLEAN NOT NULL DEFAULT true`. Existing accounts are born active.
   Role, units, password and open invitation stay as they are, so reactivation restores the
   account; a downgrade of the migration loses which accounts were disabled.
2. **Who.** `deactivate_users` is **unit-scoped**: the actor needs it in every unit of the account,
   and an account without units is the owner's business, as in editing. The permission map cannot
   say *whose* account, so the reach by target role is a second domain table,
   `Role.can_deactivate`. Hr does not reach the owner nor another hr. The manager does not hold it.
3. **Who creates whom does not change.** Hr now holds something the manager does not, and "nobody
   grants what they do not hold" would stop the manager from creating or editing hr. The permission
   joins `GRANTABLE_WITHOUT_HOLDING`, the named exception of issue #269.
4. **Refusals.** Own account and last owner are 409, as in editing. Out of reach, foreign and
   missing accounts share the constant 403. An owner who is disabled or only invited does not count
   as the other owner, here and in the access edit, which share one function.
5. **One queue.** The use case reads all it decides on, the actor included, after
   `lock_access_changes(tenant)`, and writes sessions before the user, as the edit does.
6. **Effective at once.** `effective_actor`, the step every access decision goes through, refuses a
   disabled account as an invalid credential: 401, not 403, because the client must drop the
   session. This covers the unexpired access token in every bounded context without introspection.
7. **Nothing public tells.** With the right password, login gives the error of a wrong one after
   the same hash verification; refresh, that of an unknown token; a reset request, the usual 202
   and no e-mail; a setup token, that of an unknown one, and it is not consumed.
8. **Reactivation revokes too.** A login or refresh racing with the deactivation may commit a
   session after the revocation. It is dead while the account is disabled, and would come back to
   life with it. Asking for the state the account already has writes nothing and drops no session.
9. **Schedule e-mails and the employee record.** `IdentityFacade.login_emails` omits a disabled
   account, as it omits an unknown one, so scheduling needs no change and no other consumer can
   forget the rule. The record keeps its `user_id`, stays active and stays in the schedule: the
   person may still work there without using the system. Reactivating brings the e-mails back.
10. **List and audit.** `status` gains `disabled`, which wins over `pending`. Each stored change
    leaves one INFO log line after commit (actor, account, restaurant), without e-mail.

## Alternatives considered

- **Refusing only at login and refresh** — rejected: the access token would live up to 15 minutes,
  and the owner decided the access falls at once.
- **Consuming the invitation on deactivation** — rejected: the pending state is derived from it, so
  a reactivated guest would look active without ever having had a password.
- **Filtering the e-mail in scheduling** — rejected: it would need the account state across the
  bounded context, for a rule that is identity's.
- **`PATCH /users/{user_id}` with `is_active`** — rejected: that route needs the requirement of
  *creating* the account, a different authority, held by the manager.
- **Leaving the manager unable to create hr** — rejected here: it changes a matrix the owner fixed
  on 2026-12-02 as a side effect. It remains a product option.

## Consequences

- Any new path that authenticates a person or uses their login must go through `effective_actor` or
  read `is_active`; any new write that may remove an owner must take the queue.
- A manager can create an hr account and, with it, deactivate managers and employees of his own
  units, accounts he can already demote. Removing the exemption closes it, at the price of the
  manager no longer creating or editing hr. Product question, reversible in one line.
- An hr account can only be deactivated by the owner. Widening the reach is one entry in the table.
- The e-mail of a disabled account stays taken: inviting it again is refused, and the way back is
  reactivation.
- Residue: a password set in the same instant as the deactivation may be stored. It opens nothing
  while the account is disabled.

## References

- Issues #259, #269, #328; ADRs cited above; [ADR 4.6.0001](./4_6_0001-publication-emails-the-affected-staff-after-commit-when-the-restaurant-opts-in.md).
