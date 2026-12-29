---
title: ADR 0.0.0041 — Every text and every list in a request body has a limit, checked on the way in
description: Architecture Decision Record
when-use: Reference before adding a text or list field to a request body, before choosing where a length limit is checked, or before adding a limit to a value that may already be stored
keywords: [adr, limits, max-length, validation, http, openapi, rehydration, issue-451]
status: accepted
created_at: 2026-12-29
updated_at: 2026-12-29
adr_id: 0.0.0041
decision: Every text, list and map in a JSON request body has a limit, in the schema for identifiers, closed sets, secrets and lists and in the domain for free text; the limit is checked when the value comes in and never when a stored row is read, and a test over the OpenAPI document of the real app fails a new field without one
context_stage: issue-451-account-repairs
bounded_context: transversal
---

# ADR 0.0.0041 — Every input has a limit, checked on the way in

> Short ADR (Nygard form) for an N2 change of `docs/COMO-TRABALHAMOS.md` §1.

## Status

`accepted` — 2026-12-29 (issue #451, request 14 of the frontend). Convention, no product fork. Narrows
[ADR 3.4.0003](./3_4_0003-reject-nul-byte-in-staff-domain-names.md) §2, which
kept long names of employees and job functions valid.

## Context

- A name of 5 MiB was accepted in staff, identity and inventory, and weekly hours such as `1E+200000`
  reached the database and answered 500 (audit of 2026-09-28).
- The newer bounded contexts already limit free text in the domain, which says why it refused. Nothing
  failed when a new field came without a limit.
- Names above any limit may already be stored: the constructor of the entities is also what reads them back.

## Decision

1. **Free text has its limit in the domain** of its bounded context, which answers with the reason. Names
   have 120 characters, as in the public signup.
2. **Identifiers, values of closed sets, presented secrets and lists have theirs in the schema**, with the
   shared values of `shared/application/input_limits.py`. The framework refuses them before the handler.
3. **The limit belongs to the way in.** For values that had none, it is checked where one is created or
   changed (`create`, `rename`, the use case that creates), not in the constructor. A stored row keeps being
   read, copied and edited in its other fields.
4. **Weekly hours go up to 168**, the hours of a week, in at most 40 characters, checked by the converter of
   the HTTP edge.
5. **The rule is a test**, `tests/unit/test_every_input_has_a_limit.py`. It walks the request bodies of the
   real OpenAPI document; a field without a limit in the schema must name the domain check that refuses it,
   and the check is called with a short and a long text.

## Alternatives considered

- Everything in the schema — rejected: the 422 of the framework is a constant body, and whoever types a long
  name would not know why.
- A limit in the constructor of the entities — rejected: a stored row above it would stop loading, together
  with every listing it is in.
- A `CHECK` in the database — rejected: it needs the stored data to be measured and fixed first.
- Only a limit on the size of the request — it does not replace this one: 1 MiB is still too long for a name.

## Consequences

- No migration.
- The text of paths and headers is limited by the HTTP server, not by this test. The bodies that are not JSON
  keep their limit in bytes.
- A key that the schema does not know is still ignored where the request is permissive; its size is not
  measured.

## References

- Issue #451; `frontend/docs/backend-requests.md`, request 14.
- [ADR 0.0.0032](./0_0_0032-the-owner-changes-a-unit-timezone-through-patch.md), note of 2026-12-29: the same
  rule for the name of the unit.
