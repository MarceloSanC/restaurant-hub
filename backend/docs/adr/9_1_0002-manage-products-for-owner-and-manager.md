---
title: ADR 9.1.0002 — One tenant-wide permission, manage_products, for owner and manager, grantable by hr without holding it
description: Architecture Decision Record
when-use: Reference before adding a permission of a new bounded context to the role map, before splitting reading and editing products, or before adding a member to GRANTABLE_WITHOUT_HOLDING
keywords: [adr, catalog, permission, rbac, tenant-wide, grantable-without-holding, hr, manager]
status: accepted
created_at: 2026-12-28
updated_at: 2026-12-28
adr_id: 9.1.0002
decision: 'Identity gains manage_products, tenant-wide, held by owner and manager, required to read and to edit products; hr, employee and platform_admin do not hold it. It joins GRANTABLE_WITHOUT_HOLDING, so hr keeps creating and inviting managers; this exemption is provisional until the sponsor answers, because issue #269 covered only manage_schedule.'
context_stage: 9.1-catalog-products
bounded_context: catalog
---

# ADR 9.1.0002 — Who reaches the products

## Status

`accepted` — 2026-12-28 (Stage 9.1, issue #340). Decisions 1 and 2 are closed.
**Decision 3 is provisional:** it is a product question, issue #269 does not cover it, and the
reversible option was applied while the sponsor answers (question in the PR).

## Context

- The roles are given by the task: owner and manager edit; hr and employee have no access;
  `platform_admin` only when acting as owner (ADR 0.0.0029).
- A product belongs to the restaurant, not to a unit (ADR 0.0.0034). `TENANT_WIDE_PERMISSIONS` is the
  set for such targets (ADR 3.4.0008).
- "One does not grant what one does not hold" (ADR 2.4.0003 §2): creating a `manager`
  requires every permission of `manager`, except the exempt ones (note of 2026-12-02 there). So a
  permission that `manager` holds and `hr` does not takes the creation of managers away from `hr`. It happened with `manage_schedule`, and the sponsor reverted it on
  2026-12-02 (issue #269), through the named exemption `GRANTABLE_WITHOUT_HOLDING`.

## Decision

1. **One permission for reading and editing.** No role reads without editing, so a second one would
   have the same holders.
2. **Tenant-wide.** A manager of one unit edits the catalog of the restaurant, because there is only
   one. This is wider than the general premise of Steps 9 to 13 ("das suas unidades",
   `roadmap.md`): the product has no unit to narrow by. Price and availability per unit, in Stage
   11.3, have one, and that Stage decides their permission.
3. **`manage_products` joins `GRANTABLE_WITHOUT_HOLDING`.** The matrix of who creates whom stays as
   it is today. It is the first tenant-wide member, added by name; the test keeps every other
   tenant-wide permission out.

```
[decision:C] products-permission — which permission guards the products, and what happens to hr creating managers?
Escolha: one tenant-wide manage_products, exempted by name · Alternativas: view/manage pair; reuse manage_tenant; no exemption (hr stops creating managers); give manage_products to hr · Degrau (C): 1
Base: ADR 3.4.0008 §1 and §3 (target is the restaurant, membership by explicit list) · ADR 4.5.0001, note of 2026-12-02 (issue #269, precedent for manage_schedule only) · ADR 2.4.0003 §2 and its note of 2026-12-02
Verificado: parcial→corrigido (evidence-verifier and decision-reviewer, 2026-12-28): the exemption is no longer attributed to the sponsor
Configuração candidata: nenhuma · Reversível: sim (one line in the exemption and in the role map)
```

## Alternatives considered

- **No exemption** — rejected for now: `hr` would lose the creation of managers as a side effect,
  the kind of loss issue #269 undid. It is the answer if the sponsor prefers it.
- **Give `manage_products` to `hr`** — rejected: contradicts "RH sem acesso".
- **Reuse `manage_tenant`** — rejected: only the owner holds it, and the manager must edit.

## Consequences

- `hr` chooses the password or the e-mail of the manager account it creates, and can
  also promote an existing account (ADR 0.0.0035). So it can set up an account that edits the
  products of the whole restaurant, not only of its units. The sponsor accepted the same
  risk for the schedule, not yet for this.
- Every new permission of `manager` that `hr` does not hold raises the same question (`inventory` is
  the next one).

## References

- Issue #340, issue #269; [`tenancy-and-access.md`](../domain/identity/tenancy-and-access.md) §3.4.
- [ADR 2.4.0003](./2_4_0003-authorization-composition-at-boundary.md),
  [ADR 3.4.0008](./3_4_0008-tenant-wide-permissions-exempt-from-unit-scope.md),
  [ADR 4.5.0001](./4_5_0001-scheduling-permissions-in-the-identity-role-map.md),
  [ADR 0.0.0020](./0_0_0020-identity-use-cases-authorize-their-own-target.md).
