---
title: ADR 11.1.0002 — Every restaurant role operates ordering in its units; owner and manager manage tables
description: Architecture Decision Record
when-use: Reference before restricting who takes orders or runs the kitchen queue, before giving another role access to tables, before restricting who sees the table code, or when employee gains another permission
keywords: [adr, ordering, rbac, permission, employee, operate_ordering, manage_tables, access-guard, grantable-without-holding]
status: accepted
created_at: 2026-12-28
updated_at: 2026-12-28
adr_id: 11.1.0002
decision: 'Two unit-scoped permissions: operate_ordering (see tables, open and close a service, place orders, run the kitchen queue), held by owner, manager, hr and employee in the units they belong to; and manage_tables (create, edit, deactivate a table and change its code), held by owner and manager and added to GRANTABLE_WITHOUT_HOLDING; platform_admin holds neither.'
context_stage: 11.1-ordering-domain
bounded_context: ordering
---

# ADR 11.1.0002 — Who does what in ordering

> Short ADR (Nygard form) for an N2 change of `docs/COMO-TRABALHAMOS.md` §1.

## Status

`accepted` — 2026-12-28 (Stage 11.1). Who operates and who manages tables is given by issue #354. The
shape of the permissions follows
[ADR 3.4.0008](./3_4_0008-tenant-wide-permissions-exempt-from-unit-scope.md) and
[ADR 9.2.0002](./9_2_0002-one-unit-permission-covers-stock-and-renaming-is-the-owners.md).

## Context

- Waiters and cooks log in as `employee`, the role that until now only read its own schedule.
- A table belongs to a unit, so there is no restaurant-wide target here.
- HR creates managers (issue #269) and would lose that if managers held a permission HR lacks.

## Decision

1. **`operate_ordering`, per unit, for every restaurant role.** One permission for the floor and the
   kitchen: the restaurant does not tell cook from waiter by role, and job function
   (`staff`) is not an access rule.
2. **`manage_tables`, per unit, for owner and manager.** Changing the code stops the printed QR code, so
   it goes with the registry.
3. **`manage_tables` joins `GRANTABLE_WITHOUT_HOLDING`**, for the reason of ADR 9.2.0002 §3.
   `operate_ordering` does not need to: every role that creates accounts holds it.
4. **The list of tables shows the code to whoever operates.** It is printed on the table in front of
   them, and ordering with it still needs a service opened by staff.
5. Ordering has its own `AccessGuard` port and a local adapter over the identity access facade; every use
   case authorizes its own target first
   ([ADR 0.0.0020](./0_0_0020-identity-use-cases-authorize-their-own-target.md)), and so does the route.

## Alternatives considered

- Separate permissions for floor and kitchen — rejected for now: the two sets of roles would be equal.
- Deriving the kitchen from the job function — rejected: it would tie access to a list each restaurant
  edits freely.
- Do nothing (reuse `view_own_schedule`, which every role holds) — rejected: it means something else.

## Consequences

- `employee` writes for the first time: any login of the unit can open a table, cancel an order or close
  a service. Who did it is recorded.
- HR operates orders in its units, though it has no access to stock or products.

## References

- Issue #354, issue #269; `docs/domain/ordering/table-orders.md` §6.
- [ADR 4.5.0001](./4_5_0001-scheduling-permissions-in-the-identity-role-map.md).

## Nota — as rotas do cliente na mesa

**2026-12-28 — Stage 11.4, issue #385 ([ADR 11.4.0001](./11_4_0001-the-table-code-names-the-restaurant-and-opens-only-the-current-service.md)).**
As três rotas do cliente não passam por permissão: não há conta, e a entrada é o código da mesa. As da
equipe seguem como acima. Nota *append-only*; o corpo acima não foi editado.
