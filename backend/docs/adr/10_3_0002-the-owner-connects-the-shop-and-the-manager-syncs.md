---
title: ADR 10.3.0002 — The owner connects the PDV and links one shop to one unit; the manager syncs, and a synced day replaces what was there
description: Architecture Decision Record
when-use: Reference before changing who touches the PDV connection, before the scheduled sync (Stage 10.4), before allowing several shops per unit, or before changing the statuses of the sync
keywords: [adr, pos, eyemobile, rbac, permission, shop-link, sync, replace, http-status]
status: accepted
created_at: 2026-12-28
updated_at: 2026-12-28
adr_id: 10.3.0002
decision: 'manage_pos_connection, tenant-wide and only of the owner, covers the PDV keys and the link of one shop to one unit; manage_sales covers the sync of a unit for up to 7 days, which reads everything before writing and replaces the days whole through the same port method as the file; failures of the PDV answer 409, 502 or 503 with a code, never 401 or 403.'
context_stage: 10.3-eyemobile-connection
bounded_context: pos
---

# ADR 10.3.0002 — The PDV connection and the manual sync

> Short ADR (Nygard form) for an N2 change of `docs/COMO-TRABALHAMOS.md` §1.

## Status

`accepted` — 2026-12-28 (Stage 10.3, issue #372). That only the owner touches the keys and the manager syncs
their units is given by the issue. That the link is also the owner's, and that a sync replaces a day sent by
file, are recommended options, listed in the PR for the owner.

## Context

- One pair of keys reads every shop of the restaurant.
- [ADR 10.1.0001](./10_1_0001-a-sales-day-is-replaced-whole-under-a-unit-lock.md) left open what happens when file
  and sync bring the same day.
- The sync runs inside the request: the scheduled one is Stage 10.4.

## Decision

1. **`manage_pos_connection`**, tenant-wide
   ([ADR 3.4.0008](./3_4_0008-tenant-wide-permissions-exempt-from-unit-scope.md)), only for the owner: save and
   remove the keys, list the shops, link and unlink. It is not in `GRANTABLE_WITHOUT_HOLDING`. The platform admin has it
   only while acting as owner ([ADR 0.0.0029](./0_0_0029-platform-admin-acts-as-owner-in-a-restaurant.md)), as with the revenue.
2. **The link is the owner's too.** A manager who could link would point their unit at another unit's
   shop and read its revenue.
3. **One shop, one unit**, both ways, by the primary key and a unique constraint: one shop in two units would count
   the revenue twice. Linking checks that the shop exists in the account and keeps its name.
4. **`POST /units/{unit_id}/sales/syncs`** with `first_day` and `last_day`, up to 7 days, none after today in
   the unit's time zone; `manage_sales` on the unit. The use case reads the whole range, with no
   transaction open, and only then calls `replace_days`. A failure leaves every day as it was.
5. **The last one to write wins**, file or sync. The person asked for those days, and the
   answer says which were replaced. **One exception: a day with no sales in the PDV does not replace a day sent by
   file that has sales.** It is kept and listed in `kept_days`. "The PDV has nothing" also happens when the day is older than
   the PDV or the unit is linked to the wrong shop, and the file's sales would be lost. Other empty days are written as zero,
   after checking that the linked shop still exists in the account.
6. **The author of a manual sync is recorded**; the scheduled one will have none.
7. **Statuses.** `409` when someone has to fix the connection: no keys, no link, keys refused, shop gone, shop already linked,
   keys that no longer open. `503` when waiting solves it, or the server has no encryption key. `502`
   when the answer is not what the specification says. Never `401` or `403`, which the client reads as a refusal of the user's own login.
   The 5xx entries are named one by one in the allowlist of `tests/unit/test_status_map.py`.

```
[decision:C] pdv-connection-permission — which permission covers the keys and the link?
Escolha: a new tenant-wide manage_pos_connection, owner only · Alternativas: reuse manage_tenant; put the link under manage_sales · Degrau (C): 2
Base: issue #372 ("Só o dono mexe na chave") · ADR 3.4.0008 (tenant-wide when the target is the restaurant) · ADR 10.1.0003 (manage_sales is per unit)
Verificado: parcial→corrigido (2026-12-28, evidence-verifier: the issue and the two ADRs sustain it; decision-reviewer: the platform admin acting as owner added to §1)
Configuração candidata: nenhuma · Reversível: sim (role map in code)
```

```
[decision:C] pdv-failure-status — how does a failure of the PDV answer?
Escolha: 409, 502 and 503, with code · Alternativas: pass the PDV status on; 200 with an error field · Degrau (C): 3
Base: RFC 9110 §15.6.3 (502: "while acting as a gateway or proxy, received an invalid response from an inbound server it accessed while attempting to fulfill the request") · §15.6.4 (503: "temporary overload or scheduled maintenance, which will likely be alleviated after some delay") · §15.5.10 (409: "a conflict with the current state of the target resource", when "the user might be able to resolve the conflict and resubmit the request")
Verificado: parcial→corrigido (2026-12-28, evidence-verifier: the conditions of 502 and 409 added; reading our server as the gateway is ours)
Configuração candidata: nenhuma · Reversível: sim (error map)
```

## Alternatives considered

- **Refuse to sync over a day sent by file** — rejected for the manual sync: the PDV is the origin of the number,
  and the person chose the days. Stage 10.4 runs without anybody and decides for itself *(2026-12-28: it keeps them, [ADR 10.4.0001](./10_4_0001-scheduled-syncs-reread-the-last-closed-week-and-never-replace-a-file-day.md) §5)*.
- **Several shops per unit** — postponed: the pilot has not said it needs it. It is a change of primary key and a sum.
- **Start the sync and answer 202** — rejected: there is no job runner. That 7 days fit in a request is an estimate (about 30 pages for 300 sales
  a day), to be measured in 10.6; the limit is a constant.
- **Reuse `manage_tenant`** — rejected: each module names its permission, and that one is about units and the
  restaurant record.
- Do nothing — rejected: the roadmap depends on it (10.4, 10.5, 11.5, 12.5).

## Consequences

- Syncing today, or a day whose shift is still open, writes what was sold so far, and nothing marks the day as partial, not even
  in the read facade. Syncing again corrects it, and changes `imported_at`, which is how the stock depletion (9.6) knows it has to look again.
- The frontend shows a generic message for every 5xx; the screen of the sync has to read `code`.
- Of two syncs of the same day at once, the last to write wins, even if it read earlier. The next one corrects it.
- Changing the account keeps the links. If the shop is not in the new account, the sync answers 409 and writes nothing.
- A month takes five requests.

## References

- Issue #372; `docs/domain/pos/daily-sales.md` §7.
- RFC 9110. https://www.rfc-editor.org/rfc/rfc9110.
