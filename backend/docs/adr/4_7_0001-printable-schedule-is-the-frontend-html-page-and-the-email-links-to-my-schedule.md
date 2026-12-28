---
title: ADR 4.7.0001 — The printable schedule is the frontend's HTML page, and the publication e-mail links to "my schedule"
description: Architecture Decision Record
when-use: Reference before adding server-side rendering of the schedule (PNG/PDF), changing the print sheet, or changing the link in the publication e-mail or the frontend route it points to
keywords: [adr, scheduling, print, html, pdf, png, renderer, email, link, frontend, permissions]
status: accepted
created_at: 2026-12-28
updated_at: 2026-12-28
adr_id: 4.7.0001
decision: 'The Stage 4.7 "image" of the schedule is the HTML print sheet the SPA already has (/u/{unit}/escala/{schedule}/imprimir), printed or saved as PDF by the browser in A4 landscape; the backend gains no ScheduleRenderer port, no endpoint and no rendering dependency. The publication e-mail (ADR 4.6.0001) ends with a link to {APP_BASE_URL}/minha-escala?semana={first day of the schedule}, not to the print sheet, because the sheet reads the whole unit under view_schedule and the employee role holds only view_own_schedule.'
context_stage: 4.7-schedule-image
bounded_context: scheduling
---

# ADR 4.7.0001 — Printable schedule and the link in the publication e-mail

> ADRs are written and consumed in **English**, even when the rest of the project docs are in
> Portuguese. Short ADR (Nygard form): one written for an N2 change of `docs/COMO-TRABALHAMOS.md` §1.

## Status

`accepted` — 2026-12-28 (Stage 4.7, issue #325). Decision 1 is a product fork (class P) closed by
the product owner on that date: "HTML imprimível". Decision 2 follows from the role map (E).

## Context

The roadmap left the format of the "image/table generated on demand" open (server-side PNG ×
printable HTML) and sketched a `ScheduleRenderer` port with a `GET` endpoint. Since then the SPA got
a print page for the whole unit, reading `GET /units/{u}/schedules/{id}`. The issue also asks the
publication e-mail of Stage 4.6 to carry a link its recipient can open.

## Decision

1. **The browser renders.** The sheet is the SPA page `/u/{unit}/escala/{schedule}/imprimir`:
   employees × days with unit, period, version, time range, function, days off, weekly total and
   open positions. It prints in A4 landscape with a 10 mm margin (named `@page`, so other printed
   screens keep their orientation), always in the light theme's colours; the table header repeats
   on every page and a row is never split. To share it, the manager saves it as PDF. The backend
   gains nothing for this: no `ScheduleRenderer`, endpoint or dependency.
2. **The e-mail links to "my schedule".** The body ends with
   `{APP_BASE_URL}/minha-escala?semana={first_day}` (ISO date of the schedule's first day), also
   when the employee has no shifts left. [decision:E] `role.py`: `EMPLOYEE` holds
   `view_own_schedule` and not `view_schedule`, so the print sheet answers 403 to the e-mail's main
   audience; every restaurant role holds `view_own_schedule`. Without a session, the SPA sends the
   reader to the login and back to the same path and query.
3. **Same failure rule.** The link is built inside the block that ADR 4.6.0001 §3 absorbs, and the
   body stays plain text (§5). `base_url` is injected by the composition root from the same setting
   as the invitation links.

## Alternatives considered

- PNG or PDF rendered on the server — rejected by the product owner: a rendering dependency (a
  headless browser or a drawing library) and a second layout to maintain, for the same sheet.
- Link to the print sheet — rejected: 403 for the employee role.
- Give the employee `view_schedule` — rejected: it would expose the whole unit to every login, which
  the domain doc (§3.8, "Minha escala") rules out for now.
- Do nothing — rejected: the e-mail would leave the reader to find the screen alone.

## Consequences

- There is no image file: sharing in a chat takes one "save as PDF" step, and nothing can attach the
  schedule to a message automatically (already a non-goal).
- "Day off" on the sheet means "no shift in this unit's schedule on that day"; someone with a record
  in another unit may be working there.
- The path `/minha-escala` and the `semana` parameter become a contract between the two stacks:
  renaming them breaks e-mails already sent. Both sides carry a comment and a test.
- `APP_BASE_URL` must be the web application's address in each environment, as the invitations
  already require.

## References

- Issue #325; roadmap Stage 4.7; `docs/domain/scheduling/shift-scheduling.md` §3.8.
- ADR 4.6.0001 (publication e-mail), ADR 4.5.0001 (scheduling permissions in the role map).
- `features/scheduling/application/use_cases/_publication_notice.py` › `my_schedule_link`;
  `frontend/src/features/schedules/SchedulePrintPage.tsx`; `frontend/src/index.css` (`@page schedule`);
  `frontend/src/app/router.tsx`.
