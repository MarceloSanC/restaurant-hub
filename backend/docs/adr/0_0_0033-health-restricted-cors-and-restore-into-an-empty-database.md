---
title: ADR 0.0.0033 — Public `/health`, CORS by configured origin, boot refusal of development URLs, and a restore that only writes into an empty database
description: Architecture Decision Record
when-use: Reference before changing `GET /health`, the CORS policy, a boot-time configuration check, or how the Postgres backup is taken and restored
keywords: [adr, health, healthcheck, cors, app-base-url, boot, fail-closed, backup, restore, pg_dump, postgres, issue-329]
status: accepted
created_at: 2026-12-28
updated_at: 2026-12-28
adr_id: "0.0.0033"
decision: '`GET /health` is public, at the root, and answers only `ok` (200) or `unavailable` (503) within 3 s, probing the database through its own pool-less engine, one probe at a time. CORS allows only `CORS_ALLOWED_ORIGINS`, without credentials. Outside development/test the boot refuses a wildcard or non-https origin and a non-https `APP_BASE_URL`. `scripts/postgres_backup.py` dumps with `pg_dump` from the compose image, reads the archive back before naming it, and restores only into an empty database, asking for an explicit flag when that database is the one in `DATABASE_URL`.'
context_stage: 0.0-global
bounded_context: transversal
---

# ADR 0.0.0033 — `/health`, restricted CORS and a restore that never overwrites

> ADRs are written and consumed in **English**, even when the rest of the project docs are in
> Portuguese. Short ADR (Nygard form, at most two pages): one written for an N2 change of
> `docs/COMO-TRABALHAMOS.md` §1.

## Status

`accepted` — decided in issue #329, the part of Stage 6.3 that does not depend on the hosting
choice (Stage 6.1). The forks were closed by evidence or convention; no business fork was left.

## Context

The pilot needs a way to be watched, restored and exposed to a browser safely. Until here there
was no health route, CORS mirrored any origin with credentials (a `FIXME` in `middlewares.py`),
`APP_BASE_URL` defaulted to the API port, where the invitation link leads nowhere, and there was
no backup. The hosting provider is not chosen, so nothing here may assume one.

## Decision

1. **`GET /health`.** Outside `/api/v1`, no credential, in the public allowlist of
   `tests/e2e/test_deny_by_default.py`. The body is one field, `status`; the cause of a failure
   goes to the server log. The probe opens a new connection (`connect_timeout` 2 s, the minimum
   psycopg honours) instead of borrowing from the application pool, which has no connect timeout
   and could hand out a socket to a host that vanished. The response has a 3 s ceiling, because the
   connect timeout counts per resolved address and does not cover DNS. One probe runs at a time, so
   an anonymous burst cannot exhaust the Postgres connections.
2. **CORS.** `CORS_ALLOWED_ORIGINS`, comma separated, normalised to the form of the `Origin`
   header; a value that could never match (path, partial wildcard, no scheme) fails validation. The
   default is the local Vite preview. `allow_credentials` is off: the SPA sends the token in
   `Authorization`, which does not need it. With it on, Starlette 1.3.1 sends
   `Access-Control-Allow-Credentials` even to an origin that is not allowed.
3. **Boot refusal.** `refuse_local_configuration` runs in `create_app` and, outside
   `development`/`test`, refuses a wildcard or non-https origin and a non-https `APP_BASE_URL`
   (the link in the e-mail carries a one-time credential). An empty origin list is accepted: the
   SPA may be served from the API origin. The defaults serve development and are refused in
   production, so a deploy that forgets a variable stops, as in ADR 0.0.0030. The set of local
   environments is one constant, shared with the `ConsoleSender`.
4. **Backup.** `pg_dump --format=custom` runs in a container of the compose image: `pg_dump`
   refuses a server newer than itself, and a newer client may write an archive the server cannot
   load. `--native` uses the binaries of the `PATH`. The connection goes through `PG*` variables,
   never through arguments. The file keeps a `.partial` name until `pg_restore` has read all of it.
5. **Restore.** Only into an empty database of the `DATABASE_URL` server, created when missing, in
   one transaction. There is no overwrite option. When the target is the database in
   `DATABASE_URL` itself (a new, empty server), `--confirm-current-database` is also required.
   Recovery is "restore under a new name, check, point the application at it".

## Alternatives considered

- **Separate liveness and readiness routes** — rejected: no orchestrator to consume them yet.
- **Probe through the application pool** — rejected: with the pool exhausted it waits 30 s, and a
  stale socket waits for TCP to give up.
- **Refusal as a `Settings` validator** — rejected for the reason in ADR 0.0.0030: migrations and
  scripts build `Settings` too and do not read these fields.
- **`pg_restore --clean` over the live database** — rejected: it destroys the only copy before the
  new one is proven, and leaves behind objects that the dump does not know.
- **A password file (`PGPASSFILE`)**, which the PostgreSQL manual prefers to `PGPASSWORD` —
  rejected: it would write the secret to disk and mount it into the container.
- **Finding `pg_dump` in the `PATH` automatically** — rejected: the version used would depend on
  the machine, and the mismatch would show up at restore time.

## Consequences

- Production needs `CORS_ALLOWED_ORIGINS` and `APP_BASE_URL` set; Stage 6.2 owns it. A pilot served
  over plain http in the restaurant network would be refused, and would need this ADR reopened.
- Opening the local preview from a phone now needs its LAN origin in `CORS_ALLOWED_ORIGINS`.
- Moving the refresh token to a cookie (request #6 of the frontend) needs `allow_credentials`.
- A database outage makes `/health` answer 503: it must not drive an automatic restart of the app.
- The restore test needs the Docker CLI, which the devcontainer does not have: there it fails, and
  `make check` runs on the host or in CI.
- The default `JWT_SECRET_KEY` is still not refused; it stays with Stage 6.2, as ADR 0.0.0030 says.

## References

- Issue #329; Stage 6.3; requests #8 and #9 of `frontend/docs/backend-requests.md`; ADR 0.0.0030.
- PostgreSQL 16 manual: `pg_dump` ("cannot dump from PostgreSQL servers newer than its own major
  version"), libpq connection parameters and environment variables.
- `docs/runbooks/operate-pilot.md`.
