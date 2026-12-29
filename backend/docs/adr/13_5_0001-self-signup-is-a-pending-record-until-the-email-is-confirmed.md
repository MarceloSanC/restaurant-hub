---
title: ADR 13.5.0001 — A public sign-up is a pending record until the e-mail is confirmed
description: Architecture Decision Record
when-use: Reference before changing the public sign-up, what the confirmation link creates, the order of its writes, or where the acceptance of the terms is stored
keywords: [adr, billing, signup, self-signup, trial, confirmation, terms, owner, invitation]
status: accepted
created_at: 2026-12-28
updated_at: 2026-12-28
adr_id: 13.5.0001
decision: The public request stores only a pending sign-up in billing; the link in the e-mail stores the trial and then creates restaurant and owner through the identity facade, and hands over the invitation link where the owner defines the password
context_stage: 13.5-self-signup
bounded_context: billing
---

# ADR 13.5.0001 — Sign-up pending until confirmed

> Short ADR (Nygard form) for an N2 change of `docs/COMO-TRABALHAMOS.md` §1.

## Status

`accepted` — 2026-12-28 (Stage 13.5, issue #367). Closed by convention (record below).

## Context

- Issue #367: restaurant, owner and 14-day trial are born together or not at all; an abandoned
  sign-up leaves no valid restaurant; two simultaneous submissions do not create two restaurants;
  the owner defines the password by the same path as an invitation.
- No transaction spans two bounded contexts
  ([ADR 2.6.0002](./2_6_0002-unit-of-work-scope-identity-only-no-cross-bc-transaction.md)), and
  `identity` cannot call `billing`
  ([ADR 0.0.0034](./0_0_0034-module-map-and-data-ownership-for-steps-9-to-13.md)).
- The e-mail is unique across the platform. An account created before confirmation would let a
  stranger reserve somebody else's address and block a real invitation to it.
- A restaurant without a stored subscription is in a trial with no end
  ([ADR 13.1.0001](./13_1_0001-subscription-status-is-computed-from-stored-dates.md)): created
  without its trial, it would never expire.

## Decision

1. **The public request creates nothing in identity.** It stores a row in `signups` (billing):
   restaurant name, owner name, e-mail, the accepted terms version and instant, the fingerprint of
   a one-off link, its expiry, and the id the restaurant **will** have. The link goes only in the
   e-mail and lives as long as an invitation (`INVITATION_TOKEN_TTL_HOURS`).
2. **The confirmation writes the trial first, then the restaurant.** In billing, one transaction
   stores the confirmation instant and the trial, which starts on the day of the confirmation. Then
   `IdentitySignupFacade` creates restaurant, owner and invitation token in one identity unit. A
   failure between the two leaves a trial of a restaurant that does not exist, which no reader
   sees (lists start from the restaurants, ADR 13.2.0001 §4); the same link completes it. The
   opposite failure, a restaurant without its trial, cannot happen.
3. **What spends the link is the account, not a flag.** The confirmation is refused when the e-mail
   already has an account, which includes the one it has just created and a deactivated one. Two
   clicks at once are decided by the primary key of the restaurant and the unique e-mail, inside the
   identity unit; the gateway translates both refusals to the refusal of a dead link, so the loser
   never sees the restaurant id.
   Several pending sign-ups of the same e-mail may coexist: only the first confirmed one becomes a
   restaurant.
4. **The password follows the invitation path.** The confirmation answers with the setup link of the
   owner's pending account (ADR 0.0.0018), as the hand-over channel of
   [ADR 3.5.0002](./3_5_0002-pending-account-and-setup-link-as-in-hand-credential.md) does. Whoever
   holds the confirmation link has already proved access to the mailbox. No second e-mail, and no
   password in billing.
5. **The acceptance is kept as version and instant**, in the sign-up row, with the name and e-mail
   of who accepted. The text of the terms is not in the repository. The request must name the version
   in force (`SIGNUP_TERMS_VERSION`), or it is refused with 409.
6. **Abandoned sign-ups are deleted.** Each new request deletes the unconfirmed rows whose link
   expired. Confirmed rows stay: they are the record of the acceptance.
7. **The names are validated at the request**, not only at the confirmation: a name that identity
   refused later would leave a link that always fails.
8. **Four use cases do not authorize**, and are named exclusions of the
   [ADR 0.0.0020](./0_0_0020-identity-use-cases-authorize-their-own-target.md) rule: the two public
   ones of billing, and `CheckEmailRegisteredUseCase` and `OpenRestaurantUseCase` of identity,
   reachable only through the facade. There is no actor: the authority is the link in the mailbox.

### What this ADR spends

- **"Only the platform creates a restaurant"** (`tenancy-and-access.md` §3.5; decision 12 of
  `overview.md` §3) stops holding while the sign-up is on. A restaurant still never exists without
  an owner, and its owner still comes from an invitation.
- **"Whoever grants a role holds it"**
  ([ADR 2.4.0003](./2_4_0003-authorization-composition-at-boundary.md) §5): the confirmation is the
  third path that issues `owner` outside the composition, and the first with no actor. What remains:
  the role is a literal in the use case, the restaurant is a new and empty one, and the e-mail is the
  one that received the link. No request can name a role or an existing restaurant.
- **"The setup link never leaves in a response"**: second exception, after ADR 3.5.0002. The reason
  that rejected it in ADR 0.0.0018 (the admin would hold the owner's credential) does not apply: here
  the answer goes to the holder of the mailbox. The response is marked `x-credential` (no-store).

```
[decision:C] signup-atomicity — what exists before the e-mail is confirmed, and in which order are the two contexts written?
Escolha: pending row in billing; trial before restaurant · Alternativas: pending account created at the request; restaurant before trial; one transaction across contexts · Degrau (C): 1
Base: ADR 2.6.0002 §2 (no cross-BC transaction) · ADR 13.1.0001 §3 (no row is a trial without an end) · ADR 3.5.0002 (setup link handed over)
Verificado: não verificado (§4.2) — the base is this repository, read in this session
Configuração candidata: nenhuma · Reversível: sim
```

## Alternatives considered

- Restaurant and pending owner at the request, as the admin does — rejected: it reserves the e-mail
  of people who never asked, and every abandoned form is a restaurant in the admin's list.
- Restaurant first, trial after — rejected: a failure in between gives a trial that never ends.
- Confirmation and password in one call — rejected: billing would carry a password, and there would
  be two ways to define one.
- Do nothing (the admin keeps creating restaurants) — rejected: it is the purpose of Step 13.

## Consequences

- A confirmation interrupted between the two writes and never repeated leaves one confirmed sign-up
  and one trial with no restaurant. Harmless, and visible in the table.
- An owner who confirms and closes the page before defining the password recovers through the public
  password reset, as any invited account.
- The owner's name lives in the sign-up row: accounts have no name in identity.
- **Personal data.** An unconfirmed row holds a name and an e-mail until its link expires, and an
  attempt holds the network address and the e-mail for one hour. Both are deleted by the next
  request, accepted or refused; the project has no scheduler, so with no new request, or with the
  sign-up turned off, they stay until somebody deletes them. A confirmed row has no term: it is the
  proof of the acceptance, and how long to keep it is a question for the owner of the platform.
  Backups carry all of it.

## References

- Issue #367; [ADR 13.5.0002](./13_5_0002-public-signup-hides-accounts-and-limits-attempts.md);
  [ADR 0.0.0018](./0_0_0018-restaurant-owner-is-provisioned-by-invitation.md);
  `docs/domain/billing/subscription.md` §8.

## Nota — a conta passa a ter nome

**2026-12-29 — issue #437 ([ADR 0.0.0039](./0_0_0039-an-account-has-an-optional-name-shown-to-whoever-reads-what-it-recorded.md)).**
"Accounts have no name in identity" (§Consequences) deixou de valer: a confirmação leva o nome informado no
cadastro para a conta do dono, que pode trocá-lo ou apagá-lo. A linha do cadastro guarda o nome como foi
informado, com a prova do aceite. Nota *append-only*; o corpo acima não foi editado.
