---
title: ADR 0.0.0029 — The platform admin acts as owner in a chosen restaurant through a session of its own
description: Architecture Decision Record
when-use: Reference before changing how a platform_admin reaches restaurant data, before adding a claim to the access token, before changing how the authorization resolves the actor, or before touching session rotation
keywords: [adr, identity, platform-admin, impersonation, act-claim, rfc-8693, owner, session, refresh, audit, tenancy, issue-282]
status: accepted
created_at: 2026-12-12
updated_at: 2026-12-12
adr_id: "0.0.0029"
decision: 'A platform_admin opens, through `POST /auth/impersonation`, a refresh session of its own that acts as owner of one chosen restaurant: the access token keeps the admin as `sub`, carries role `owner`, the restaurant as tenant and an RFC 8693 `act` claim naming the admin; the authorization rebuilds that owner principal in memory from the stored admin account (which must still be platform_admin), so no owner row exists and no action is attributed to a real owner. The session row stores the restaurant (`sessions.acting_tenant_id`) so rotation re-issues the same access; logout of that refresh ends only that session. An access session holds only owner permissions, so it cannot open another access nor call platform routes. Start is logged (admin, restaurant, session, instant); no audit table.'
context_stage: 0.0-global
bounded_context: transversal
---

# ADR 0.0.0029 — The platform admin acts as owner in a chosen restaurant

> ADRs are written and consumed in **English**, even when the rest of the project docs are in
> Portuguese. Short ADR (Nygard form): one written for an N2 change of
> `docs/COMO-TRABALHAMOS.md` §1 (issue #282).

## Status

`accepted` — the product owner asked for the feature and the session that dispatched issue #282
fixed the HTTP contract and the recommended options recorded below (token subject, `act` claim,
log-only audit, no nested access). The remaining forks were closed by convention or by the
existing code, as stated in each item. The number was checked free on `develop`, on every remote
branch and in every open worktree on 2026-12-12.

**Re-addresses** [ADR 2.1.0002](./2_1_0002-platform-admin-without-tenant.md) ("platform access is
not restaurant access"): that remains true for the admin's own session; restaurant access now
exists only through a separate, explicitly opened, restaurant-scoped session.

## Context

- Product request: "the admin account opens a screen to pick one of the registered companies;
  picking one, it logs in as if it were the owner, with full view of everything."
- `platform_admin` holds only `manage_platform` and has `tenant_id = None` (ADR 2.1.0002); it
  cannot read or edit anything of a restaurant.
- Every access decision reloads the actor from the database by the token subject
  (`AuthorizeActionUseCase`, step 1) and checks role, tenant and unit visibility on that `User`;
  `GET /me` reads the account the same way (ADR 0.0.0026). Staff and scheduling decide through
  the identity access facade with the same subject (ADR 0.0.0016).
- The owner sees every unit of its tenant without membership (`User.can_view_unit`).
- Sessions are revocable refresh rows (ADR 2.2.0001); refresh re-issues claims from the stored
  user, so a refresh of an "owner" token issued to an admin would silently become an admin token.
- No persisted audit trail exists in the project; logging is stdlib (`_invitation.py`,
  `request_password_reset.py`).

## Decision

1. **Token.** `POST /auth/impersonation` (`manage_platform`) issues a pair in the login format.
   The access token has `sub` = the admin, `role` = `owner`, `tenant_id` = the chosen restaurant
   and `act: {"sub": <admin>}` — the actor claim of RFC 8693 §4.1. The token does **not**
   impersonate a real owner: whatever the session does (e.g. a schedule's `author_user_id`) is
   attributed to the admin. `AccessTokenClaims.__post_init__` rejects an incoherent `act`
   (different from `sub`, role other than owner, no tenant), and the JWT decode turns that into
   `InvalidAccessTokenError`.
2. **Principal.** Commands that authorize carry `acting_tenant_id`, copied from the verified
   token (`AuthorizeActionCommand`, the five identity commands that act for an actor,
   `GetMyAccountCommand`, `AccessPrincipal`). One helper, `_owner_access.effective_actor`,
   turns the **stored** account into an in-memory `User(role=OWNER, tenant=acting)` — and raises
   401 if that account is no longer `platform_admin`. Every check after that (RBAC, tenant scope,
   unit visibility) runs unchanged on the effective principal. `[decision:C]` reloading and
   re-checking the account is the existing convention of step 1; no `users` row with role owner
   is created for the admin.
3. **Isolation.** The effective owner has the chosen restaurant as tenant, so step 3 and
   `can_view_unit` keep every other tenant out; owner permissions do not include
   `manage_platform`, so an access session gets 403 on `POST /auth/impersonation`,
   `GET /platform/restaurants`, `POST /restaurants` and `POST /restaurants/{id}/owners`.
4. **Session.** The refresh row stores the restaurant in a new nullable column
   `sessions.acting_tenant_id` (FK `restaurants.id`, migration 0009). Rotation re-issues the
   same access while the account is still admin (else `InvalidRefreshTokenError`). Logout of the
   access refresh revokes that one row; the admin's own session is untouched.
   **An access is born only from a live admin session and never outlives it:** the request
   carries the token's `sid`, and `SessionRepository.find_by_id` must return a session of the
   same account that is active and is not itself an access session (else 401). The access
   session expires at `min(now + refresh TTL, source session expiry)`, and rotation keeps that
   expiry instead of renewing it — an absolute cap, so a leaked 15-minute admin access token
   cannot mint owner sessions that last for days or survive the admin's logout.
5. **`GET /me`** gains `impersonated_by` — always present, `null` in a normal session, the admin's
   `{user_id, email}` in an access session, where `role` is `owner` and `restaurant`/`units` are
   those of an owner of the chosen restaurant.
6. **`GET /platform/restaurants`** (`manage_platform`): every restaurant with its units, both
   sorted by name then id. `RestaurantRepository.list_all` is the new read; units are read per
   restaurant (N+1, accepted for an operator screen).
7. **Audit.** One `INFO` log line when an access starts (admin id, restaurant id, session id,
   instant) from `StartImpersonationUseCase`. `[decision:C]` no audit table: the project has no
   persisted audit pattern; the session row (`user_id`, `acting_tenant_id`, `issued_at`) is a
   secondary trace until sessions are purged.

## Alternatives considered

- **Token whose `sub` is a real owner of the restaurant** — rejected: actions would be
  attributed to a person who did not take them; restaurants may have several or no owners.
- **Create a hidden owner account per admin per restaurant** — rejected: fabricates accounts in
  the tenant, which then show up in user lists and survive the access.
- **Trust the token's `role` claim instead of reloading the account** — rejected: the guard has
  always reloaded the actor; a demoted admin would keep acting for the token's lifetime.
- **Refuse refresh for access sessions (no migration)** — rejected: the frontend refreshes every
  15 minutes; the access would drop silently or, worse, rotate into an admin token.
- **Do nothing (admin uses the owner's credentials)** — rejected: credential sharing, no trace.

## Consequences

- The admin can read and change everything of one restaurant, every unit, through the same
  routes and the same authorization path as an owner; no route was special-cased.
- Normal sessions of owner, manager, HR, employee and admin are unchanged (`acting_tenant_id`
  defaults to `None`; e2e and unit tests pin it).
- Risk accepted: re-presenting a revoked access refresh is refresh reuse (ADR 2.2.0001) and
  revokes **all** sessions of the account, including the admin's own session — the frontend must
  drop the access refresh after logout.
- Risk accepted: the access token stays valid until it expires (15 min) after logout, as any
  access token does (ADR 2.2.0001).
- Risk accepted: the log line is the only start-of-access audit, and only as durable as the logs.
- Risk accepted: revoking the admin's own session does not revoke access sessions already opened
  from it; they keep working until their capped expiry (at most the source session's expiry).
- Risk accepted: `acting_tenant_id` defaults to `None` in the commands; a future route that
  forgets to pass it would authorize an access token as the admin itself. Today every route
  passes it, the route guard authorizes first with it, and
  `test_o_acesso_como_dono_do_command_vai_a_todo_pedido` pins the use cases.
- "My schedule" of an access session is empty: the admin is not an employee of the restaurant.

## References

- Issue #282; [ADR 2.1.0002](./2_1_0002-platform-admin-without-tenant.md);
  [ADR 2.2.0001](./2_2_0001-revocable-refresh-session-port.md);
  [ADR 0.0.0005](./0_0_0005-tenant-comes-from-the-token-unless-it-is-the-resource.md);
  [ADR 0.0.0016](./0_0_0016-staff-access-guard-is-an-adapter-over-an-identity-access-facade.md);
  [ADR 0.0.0020](./0_0_0020-identity-use-cases-authorize-their-own-target.md);
  [ADR 0.0.0026](./0_0_0026-a-login-reads-its-own-account-and-units-at-get-me.md).
- RFC 8693 §4.1 — "act" (Actor) claim.
