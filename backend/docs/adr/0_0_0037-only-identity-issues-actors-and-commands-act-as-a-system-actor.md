---
title: ADR 0.0.0037 — Only identity issues actors, and a command without a user acts as a system actor bound to one restaurant and one purpose
description: Architecture Decision Record
when-use: Reference before writing a CLI, worker or scheduled command that calls a use case; before adding a permission to a system purpose; before building an AccessPrincipal outside identity; or when a new bounded context writes its AccessGuard translator
keywords: [adr, transversal, identity, access-guard, system-actor, least-privilege, authenticity, identifier, non-http-driver, issue-75, issue-76]
status: accepted
created_at: 2026-12-28
updated_at: 2026-12-28
adr_id: "0.0.0037"
decision: 'IdentityAccessFacade.authorize refuses, before any repository, an actor identity did not issue (ActorNotIssuedError) and an empty, blank or NUL target identifier (InvalidIdentifierError), so every bounded context inherits both rules without changing its translator. A command without a user gets its actor from IdentitySystemActorFacade.issue(purpose, tenant_id): bound to one existing restaurant and to one SystemPurpose, a closed set whose members each carry a fixed minimal permission set. No HTTP module can issue it.'
context_stage: 0.0-global
bounded_context: transversal
---

# ADR 0.0.0037 — Only identity issues actors, and a command without a user acts as a system actor

## Status

`accepted` — issues #75 and #76, on evidence and convention (records below). The requirement that
the system actor be named, bound to one restaurant and limited to a closed minimal permission set
per purpose came with the task.

**Partially supersedes** [ADR 0.0.0016](./0_0_0016-staff-access-guard-is-an-adapter-over-an-identity-access-facade.md)
§Decision 2, in what `IdentityAccessFacade.authorize` checks before deciding, and **extends**
[ADR 3.6.0002](./3_6_0002-boundary-identifier-validation.md) to drivers that are not
HTTP. It answers the wait in [ADR 0.0.0020](./0_0_0020-identity-use-cases-authorize-their-own-target.md)
§Decision 5 ("the system or delegated actor of issue #75"), and with it the choice that
`docs/domain/timeclock/attendance.md` §9 left to Stage 7.5: the scheduled sync uses the actor, not an
exclusion.

## Context

1. Every use case outside identity takes an opaque `actor` and authorizes its own target through its
   bounded context's `AccessGuard`, whose translator calls `IdentityAccessFacade`. The translator
   refuses with `TypeError` what is not an `AccessPrincipal`. It accepted any `AccessPrincipal`,
   including one a driver built by hand with an owner's id.
2. The next drivers are not HTTP: the time clock sync (Stage 7.5, over the use cases of 7.4) and the sales sync
   (Stage 10.4), one restaurant at a time. They have no user, and `IdentityGuard` only issues
   actors from a Bearer token.
3. Identifiers were validated only at each HTTP edge. From any other driver, `unit_id="\x00"`
   reached `units.find_by_id` in identity and came back as a raw driver error.
4. Several bounded contexts are being written in parallel, each with a copy of the translator. A rule
   placed in the translators would have to be copied into each one, and could be forgotten in one.

## Decision

1. **The rule lives in the facade.** `IdentityAccessFacade.authorize` first checks that identity
   issued the actor, then validates the target identifiers, then decides. No translator changes. A
   test derived from the folders runs every `local_access_guard.py` against these rules, so a new
   bounded context is covered when its folder appears.
2. **Issuance leaves a mark that construction cannot.** `AccessPrincipal.issued_by_identity` is a
   dataclass field with `init=False`, written only by the two issuing functions of
   `dtos/access_principal.py`. An actor built by hand does not have it, and `dataclasses.replace`
   does not copy it, so changing the tenant of an issued actor also loses it. The import-linter
   contract `identity-principal-issuers` names who may import the module.
3. **The system actor.** `IdentitySystemActorFacade.issue(purpose, tenant_id=...)` checks that the
   restaurant exists and returns an `AccessPrincipal` bound to it. `SystemPurpose` is a closed enum
   (`timeclock_sync`, `sales_sync`) with a total map to permissions, pinned by a test with the
   explicit list; `manage_platform`, `manage_tenant` and `manage_users` are forbidden in it. **Both
   sets start empty, which denies everything**, because the two permissions are born with their
   modules: `manage_attendance` for `timeclock_sync` (Stage 7.4) and `manage_sales` for `sales_sync`
   (Stage 10.1), one each.
4. **`AuthorizeActionUseCase` still decides**, in `authorize_system`: permission of the purpose,
   declared tenant equal to the actor's, unit declared unless the permission is tenant-wide, unit in
   the tenant. No bypass. It consults no account, so a token whose subject is the text
   `system:sales_sync` is just an unknown account (401). `system:<purpose>` is the author that the
   command's records keep.
5. **Issue #76: the application validates the authorization target; the driver validates the rest.**
   The facade refuses the three inputs of ADR 3.6.0002 (empty, blank, NUL) in `tenant_id` and
   `unit_id`. The HTTP edges of the bounded contexts outside identity keep their own check, which
   covers every identifier of the request and answers in their own vocabulary. Another driver that takes identifiers from outside validates the
   others (employee, product) at its entry, as ADR 3.6.0002 requires of the HTTP one.
6. **HTTP never issues a system actor.** The use case is in the `identity-facade-only-reach` contract,
   and tests sweep every HTTP module and `main.py` for the issuing names, and the two objects the
   HTTP edge receives from the composition root (`ApplicationDependencies`, `HttpWiring`) for a field
   of those types. The first command gets the facade from its own wiring function, never from them.

```
[decision:C] 0.0.0037-1 — where is "identity issued this actor" enforced?
Escolha: in IdentityAccessFacade, by a mark set at issuance · Alternativas: in each translator; a registry of live actors; an HMAC over the fields · Degrau (C): 2
Base: OWASP Authorization Cheat Sheet, Validate the Permissions on Every Request "The technology used to perform such checks should allow for global, application-wide configuration rather than needing to be applied individually to every method or class." · cpython@3.12.13 Lib/dataclasses.py:1569-1575: replace() does not copy an init=False field and raises ValueError if it is in changes
Verificado: parcial→corrigido (evidence-verifier, 2026-12-28: the cheat sheet recommends global configuration, it does not demand a single point, so rung 2 decides; the cpython item was sustained)
Configuração candidata: nenhuma · Reversível: sim (nothing persisted; one module)
```

```
[decision:C] 0.0.0037-2 — as whom does a command without a user act?
Escolha: a named system actor, one restaurant, fixed permissions per purpose · Alternativas: a service account in users; an owner's identity; an exclusion from the authorization rule · Degrau (C): 2
Base: OWASP ASVS 5.0.0 13.2.2 "Verify that communications between backend application components, including local or operating system services, APIs, middleware, and data layers, are performed with accounts assigned the least necessary privileges." · OWASP Authorization Cheat Sheet, Deny by Default "For security purposes an application should be configured to deny access by default."
Verificado: parcial→corrigido (evidence-verifier, 2026-12-28: 13.2.2 speaks of the accounts used between backend components, applied here by analogy to a command calling use cases; Deny by Default was sustained)
Configuração candidata: nenhuma · Reversível: sim (the author text system:<purpose> stays in the records already written)
```

```
[decision:C] 0.0.0037-3 — who validates identifiers outside HTTP (issue #76)?
Escolha: the identity facade for the target, the driver for the rest · Alternativas: every driver alone; validate_identifier in staff's application · Degrau (C): 1
Base: ADR 3.6.0002 §Context "Any validation placed *after* the authorization call is therefore too late by construction"
Verificado: parcial→corrigido (evidence-verifier, 2026-12-28: content sustained, file name of the citation corrected); completeness of the three records by decision-reviewer
Configuração candidata: nenhuma · Reversível: sim
```

## Alternatives considered

- Check in each translator — rejected: one copy per bounded context, and the forgotten one is silent.
- Registry of live actors, or HMAC over the fields — rejected: state or a key to manage, against the
  same threat. In-process code that sets the mark on purpose already reaches the database.
- A service account per restaurant in `users` — rejected: it needs an e-mail and a password nobody
  owns, appears in the account list, and takes a role, which is wider than one permission.
- Issuing as the restaurant's owner — rejected: every permission, and records signed by a person who
  did not act.
- `validate_identifier` in staff's application — rejected: it covers one bounded context, and the raw
  error comes from identity's repository.
- Do nothing — rejected: ADR 0.0.0020 does not let the first scheduled command start without this.

## Consequences

- A test that runs the real chain with a hand-built `AccessPrincipal` now fails; it uses
  `user_principal(...)` from `tests/fakes/features/identity/access_principals.py`.
- The mark protects from mistakes and shortcuts, not from hostile code in the same process.
- Identity's own use cases take `actor_id`, not an actor, so a driver that calls them directly with
  someone's id is still trusted (ADR 0.0.0020 §Consequences). A system actor cannot use them: its id
  is not an account.
- **Identity's own routes keep the gap ADR 3.6.0002 declared**: they authorize through `IdentityGuard`,
  not through the facade, so a NUL in their `unit_id` still ends in a 500. The other operations of the
  facade module (`timezone`, `provision_account`, `login_emails`) do not validate either: their
  callers pass identifiers already authorized or read from the database.
- `manage_attendance` and `manage_sales` also grant reading (the attendance report, the revenue), which
  a sync does not need. They are the narrowest permissions that exist; splitting read from sync
  is the way to narrow the actor, in the module that owns the permission.
- The restaurant is checked when the actor is issued, not on each use. A command issues one actor per
  restaurant and per run.
- The facade is not wired in `composition_root` yet: no command consumes it. The first one wires it
  and adds its permission to the purpose.
  *(2026-12-28, issue #400: wired by `wire_command_dependencies`, for `sync-sales` and `sync-timeclock`,
  [ADR 10.4.0001](./10_4_0001-scheduled-syncs-reread-the-last-closed-week-and-never-replace-a-file-day.md).
  2026-12-29, Stage 11.5: also for `send-table-orders`, with the purpose `table_order_sending` and `operate_ordering`,
  [ADR 11.5.0001](./11_5_0001-table-orders-reach-the-pdv-through-a-stored-submission.md).)*

## References

- Issues #75, #76; ADRs 0.0.0005, 0.0.0016, 0.0.0020, 3.4.0001, 3.4.0008, 3.6.0002, 3.7.0001.
- [OWASP Authorization Cheat Sheet](https://cheatsheetseries.owasp.org/cheatsheets/Authorization_Cheat_Sheet.html);
  [OWASP ASVS 5.0.0 V13](https://github.com/OWASP/ASVS/blob/v5.0.0/5.0/en/0x22-V13-Configuration.md).
