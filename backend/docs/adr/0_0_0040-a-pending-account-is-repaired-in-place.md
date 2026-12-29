---
title: ADR 0.0.0040 — A pending account is repaired in place, by correcting the owner's e-mail or issuing the link again
description: Architecture Decision Record
when-use: Reference before changing the e-mail of an account, before issuing a setup link for an existing account, or before returning a setup link in one more response
keywords: [adr, identity, invitation, pending-account, owner, email, setup-link, platform-admin, race, issue-451, issue-172]
status: accepted
created_at: 2026-12-29
updated_at: 2026-12-29
adr_id: 0.0.0040
decision: An account that has not set its password yet is repaired in place, the platform corrects the e-mail of a pending owner and whoever may create an account issues its setup link again, and both actions end every link issued before
context_stage: issue-451-account-repairs
bounded_context: transversal
---

# ADR 0.0.0040 — A pending account is repaired in place

> Short ADR (Nygard form) for an N2 change of `docs/COMO-TRABALHAMOS.md` §1.

## Status

`accepted` — 2026-12-29 (issues #451 and #172). The shape of the owner's repair (correct the pending
account, no new restaurant and no new account) was a product fork, closed by the orchestrator the
sponsor delegated it to. The rest is closed by convention.

## Context

- A mistyped owner e-mail leaves a restaurant with an owner nobody reaches: the public reset goes to the
  same address, and provisioning again creates a second restaurant
  ([ADR 0.0.0018](./0_0_0018-restaurant-owner-is-provisioned-by-invitation.md) §Negative).
- The link handed over in person ([ADR 3.5.0002](./3_5_0002-pending-account-and-setup-link-as-in-hand-credential.md))
  is shown once. Who loses it and does not read e-mail has no way in.
- "Pending" is an open invitation: a non-consumed `INVITATION` token, expired or not
  ([ADR 0.0.0035](./0_0_0035-listing-accounts-and-editing-role-and-units.md)). Whoever received the wrong
  invitation can also have asked for a **reset** at the public route.

## Decision

1. **Only a pending and active account.** An account with a password belongs to someone; changing its
   e-mail or issuing a link would be taking it over. Both answer 409 (`AccountNotPendingError`).
2. **The platform corrects the owner's e-mail** with `PATCH /restaurants/{id}/owners/{user_id}`
   `{"email"}` (`manage_platform`). The invitation goes out by e-mail after the commit; the response has no
   link. The address already stored is accepted and sends the invitation again, which is also the way out
   when the sending fails. An account that is not an owner of the restaurant in the path is 404.
3. **An e-mail that belongs to another account is the 409 the invitation routes already give this role**,
   with the same body, and only after the account proved to be pending. No new oracle: the platform gets the
   same answer from `POST /restaurants/{id}/owners`.
4. **The platform directory lists the owners** (`owners` in `GET /platform/restaurants`: id, e-mail, name,
   status). Without it nobody finds the account to correct after the provisioning screen closes. Only
   owners: the other accounts are seen by acting as owner
   ([ADR 0.0.0029](./0_0_0029-platform-admin-acts-as-owner-in-a-restaurant.md)).
5. **Who may create the account issues the link again** with `POST /users/{user_id}/setup-link`, which
   returns `{"setup_link"}` marked as a credential, so it is never cached. The requirement is the one of
   creating that role in **each** unit of the account; the validity is the one of the link handed over. It
   serves every role, not only the employee's: whoever may create the account can already do so choosing
   its password (`POST /users`).
6. **Except the platform acting as owner over an owner's account**, which is refused (403). The link would
   let the platform sign in as the real owner, without the mark of ADR 0.0.0029, and it would carry the
   owner's credential, against ADR 0.0.0018. The platform has §2 for that account.
7. **Every link issued before ends**, resets included, in the same unit of work.
8. **The order of the writes settles the races.** The open invitation is invalidated first, and the number of
   rows is the proof that the account is still pending: whoever sets the password at the same moment holds
   that row, and the second one finds no invitation. The other tokens end after the e-mail changes, and the
   public reset reads the e-mail again after writing its token, so a reset asked in the middle never sends a
   link to the old address. A redemption by a **reset** token at the same instant can deadlock with the
   repair; Postgres aborts one of the two and nothing is half done.

## Alternatives considered

- Cancel the invitation and invite another address — rejected: it leaves an account without an owner to
  clean up, and needs a deletion that identity does not have.
- Deactivate the restaurant and provision again — rejected: same orphan, twice.
- Let the platform change the e-mail of any owner — rejected: it is taking over an account in use. A person
  who lost the mailbox is another problem.
- Return the owner's link to the platform — rejected in ADR 0.0.0018, Alternative D.
- Remember the channel (e-mail or in person) and reissue only what was handed over — rejected: it needs a
  column to forbid what `POST /users` already allows to the same people.

## Consequences

- No migration.
- The platform directory now carries the owners' e-mails, personal data the platform already typed or reads
  by acting as owner.
- Reissuing over an account that was invited by e-mail ends the e-mailed link; the person gets the new one
  from who issued it.

## References

- Issues #451, #172 and #82; ADR 0.0.0018; ADR 3.5.0002; ADR 0.0.0020 (note of 2026-12-29).
- [ADR 2.5.0002](./2_5_0002-dedicated-single-use-setup-token.md);
  [ADR 2.6.0002](./2_6_0002-unit-of-work-scope-identity-only-no-cross-bc-transaction.md) §3.
