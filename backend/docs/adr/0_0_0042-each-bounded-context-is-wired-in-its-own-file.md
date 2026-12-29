---
title: ADR 0.0.0042 — Each bounded context is wired in its own file, and one file reads the order
description: Architecture Decision Record
when-use: Reference before adding a bounded context, before wiring something one module reads from another, or before importing a feature adapter outside its own wiring file
keywords: [adr, composition-root, dependency-injection, wiring, import-linter, check-layout, issue-380]
status: accepted
created_at: 2026-12-29
updated_at: 2026-12-29
adr_id: 0.0.0042
decision: The composition root is split by bounded context; `composition/<module>.py` is the only file that imports the adapters of that module, `composition_root.py` calls them in an explicit order and passes the facades between them, and the application container is grouped by module
context_stage: issue-380-composition-root-by-context
bounded_context: transversal
---

# ADR 0.0.0042 — Each bounded context is wired in its own file

> Short ADR (Nygard form) for an N2 change of `docs/COMO-TRABALHAMOS.md` §1.

> **Note (2026-12-29) — issue #194:** §1 gains `wire_<module>_usage`, for the facade that says whether a record is in use; it does not depend on staff and runs before it ([ADR 0.0.0043](./0_0_0043-a-staff-record-that-another-module-cites-is-not-deleted.md)).

## Status

`accepted` — 2026-12-29 (issue #380). Convention, no product fork. Changes where the wiring of
[ADR 0.0.0001](./0_0_0001-hexagonal-from-day-one.md) lives, not the rule.

## Context

- `composition_root.py` wired eleven bounded contexts in one function of 1,300 lines, in a file of 3,280.
  It had passed the statement limit of ruff and carried a `noqa`. Every new module conflicted there.
- With all the repositories of all modules in one scope, a module could be given the repository of
  another by a typo. ADR 0.0.0034 says it reads the facade of the owner, and only the review checked.
- No import-linter contract said who may import a feature adapter. A test per bounded context did.

## Decision

1. **One file per module**, `composition/<module>.py`, with the container of its use cases, `wire_<module>`,
   `wire_<module>_http` (its routes) and, when it has a scheduled job, `wire_<module>_command`.
2. **`composition_root.py` is the assembly point.** It calls them in an order that can be read, passes what
   one reads from another as a parameter, and imports no feature. `ApplicationDependencies` is grouped by
   module: `deps.staff.create_employee`.
3. **What is common is wired once** in `composition/common.py` (`Common`: settings, engine, clock, id
   generator, e-mail sender). The owner of a facade builds it. Those of identity travel together in
   `IdentityFacades`, because every module needs some of them; the others are one parameter each.
4. **The boundary is checked in two places.** The import-linter contracts `adapters-wired-by-composition` and
   `composition-only-by-root` say that only the package imports adapters and only the assembly point imports
   the package. Rule 6 of `scripts/check_layout.py` says that the file of one module imports its own module,
   `common` and the `application.facade` of the others, that each feature has its file, and that the charter
   (only dataclasses, only wiring functions, no `raise`) holds in all of them.
5. **The order of the routes is part of the published OpenAPI document**, so `build_http_wiring` lists blocks
   of routes. Inventory, billing and delivery have more than one because routes of other modules came in
   between. A new module goes at the end.

## Alternatives considered

- A package `composition_root/` with the assembly point in `__init__.py` — rejected: `__init__.py` carries no
  code here (rule 9), and the path cited by ADRs and tests would die.
- `features/<module>/composition_root.py` — rejected: the wiring needs `shared/infrastructure` and the settings,
  and the module would then have a file that every layer contract has to exempt.
- Keep the container flat (`deps.staff_create_employee`) — rejected: the assembly point would repeat 175
  fields, and a new module would edit them there again.
- A registry that modules enter by themselves, or a dependency injection framework — rejected: the order and
  the edges between modules would stop being readable, and a missing one would show only at run time.

## Consequences

- A new module is one new file and three lines in `composition_root.py`: the container, the call and its routes.
- Tests and scripts that read the container changed `deps.<module>_<field>` to `deps.<module>.<field>`.
- `wire_dependencies`, `wire_command_dependencies` and `build_http_wiring` keep their signatures.
- A test that replaces a class used in the wiring patches the file of the module, not `composition_root`.

## References

- Issue #380; [LAYOUT §6](../LAYOUT.md).
- [ADR 0.0.0034](./0_0_0034-module-map-and-data-ownership-for-steps-9-to-13.md),
  [ADR 0.0.0020](./0_0_0020-identity-use-cases-authorize-their-own-target.md),
  [ADR 0.0.0037](./0_0_0037-only-identity-issues-actors-and-commands-act-as-a-system-actor.md).
