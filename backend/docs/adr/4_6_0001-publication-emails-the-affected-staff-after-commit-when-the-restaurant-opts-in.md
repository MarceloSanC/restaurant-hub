---
title: ADR 4.6.0001 — With the restaurant's notify_on_publish on, publishing a schedule e-mails the login address of each active employee whose own shifts in it changed, after the save, absorbing any failure
description: Architecture Decision Record
when-use: Reference before changing who is "affected" by a publication, the content or channel of the publication e-mail, how its failure is handled, where notify_on_publish is stored, or how scheduling reads a login e-mail
keywords: [adr, scheduling, notification, email, email-sender, publish, settings, after-commit, staff, identity]
status: accepted
created_at: 2026-12-14
updated_at: 2026-12-28
adr_id: 4.6.0001
decision: 'notify_on_publish is a NOT NULL boolean column of scheduling_settings (migration 0011, existing rows off, default off) carried whole by GET/PUT /scheduling-settings (strict, required on PUT); when it is on, PublishScheduleUseCase, after the save, sends one EmailMessage through the shared EmailSender to the login e-mail of every active employee whose shifts in that schedule, as "my schedule" shows them, were introduced, changed or removed by the batch; the e-mail is resolved through StaffMember.user_id (staff facade now exposes it) and a new read-only port LoginEmailDirectory served by an adapter that receives UserRepository.find_by_id from the composition root; every failure of the lookup or of a send is logged without address and absorbed; no debounce.'
context_stage: 4.6-schedule-notifications
bounded_context: scheduling
---

# ADR 4.6.0001 — E-mail to the affected staff on publication

> ADRs are written and consumed in **English**, even when the rest of the project docs are in
> Portuguese. Short ADR (Nygard form): one written for an N2 change of `docs/COMO-TRABALHAMOS.md` §1.

## Status

`accepted` — 2026-12-14 (Stage 4.6, issue #307). Decisions 2 and 5 are product forks (class P)
delegated to the implementing session; the recommended option was taken and is marked "delegated".
Decision 4 is shaped by a boundary of the session brief (identity was not to be touched while PR
#284 is in flight) and names its follow-up. The rest follows from the cited ADRs and code (E/C).

## Context

The domain doc (`docs/domain/scheduling/shift-scheduling.md` §3.8) fixes the frame: the option is
per restaurant; only active records are affected; "with a registered e-mail" means a record linked
to a login, because staff stores no contact and "schedule-publication e-mails (Step 4) go to the
login e-mail" (ADR 3.1.0002); the port is the shared `EmailSender` (ADR 2.5.0001, which named this
Stage as its second consumer); the e-mail is an effect of the publication, not part of the
aggregate. It leaves four gaps for this Stage: debounce, who is "affected", what a send failure
does, and the content and storage of the flag. Stage 4.8 (ADR 4.8.0001 §8) left
`notify_on_publish` accepted-and-ignored on the PUT; the frontend contract
(`frontend/src/shared/api/planned.ts` › `SchedulingSettings.notify_on_publish`) carries it as a
boolean on the response and on the PUT.

## Decision

1. **Storage and contract.** `scheduling_settings.notify_on_publish BOOLEAN NOT NULL` (migration
   0011; rows written before it are born off, and the server default is dropped in the same
   migration, `tables.py` rule 8). `SchedulingSettings.notify_on_publish` defaults to off, which is
   also the value of a tenant that never wrote its settings. `GET`/`PUT /scheduling-settings` carry
   it at the top level; on the PUT it is `StrictBool` and **required**, because the PUT replaces the
   whole settings (ADR 4.8.0001 §1) — an omitted flag silently turning the option off would be a
   partial update in disguise. This supersedes ADR 4.8.0001 §8. [decision:C] rung 1 — ADR 4.8.0001
   §1 "replaces the whole settings"; `schemas.py` strict types for every settings field.
2. **Affected (delegated: who sees a change in their own schedule).** An employee is affected when
   the set of their shifts **in the published schedule**, as "my schedule" shows them
   (`MyShiftResult`: band, assignment, start, end, job function, worked minutes), differs before and
   after the batch — an allocation introduced, removed, or changed directly or through its band
   (time range, break). A change the employee does not see (demand quantity, workload counting)
   affects nobody. Alternatives: everyone allocated in the schedule (noisy: one fix mails the whole
   team), or "changed since the last e-mail" (needs a sent-state the Stage does not have).
3. **Failure is absorbed, after the save.** The e-mail is sent after `ScheduleRepository.save`
   returned — the save is the commit; a rollback cannot unsend an e-mail (ADR 2.6.0002 §3). A
   failure of the login lookup or of any send neither undoes nor refuses the publication: the
   response is the same, the error is logged with `schedule_id`, `employee_id` and the exception
   class only (no address, no message, no `exc_info` — the `request_password_reset` precedent), and
   the remaining sends go on. Propagating would answer 500 for a committed publication and invite a
   retry that hits the version conflict. [decision:C] rung 1 — ADR 2.6.0002 §3;
   `request_password_reset.py` (absorb and log by class).
4. **Recipient lookup without touching identity.** The staff read facade now exposes the record's
   `user_id` (`StaffRecord.user_id`, `StaffMember.user_id`, law **L-ST7**); concept 4.4 D-USERID kept
   it out only because no consumer needed it. A new read-only port `LoginEmailDirectory.login_emails
   (tenant_id, user_ids) -> Mapping[user_id, e-mail]` (laws **L-LE1** tenant, **L-LE2** batch) is
   served by `LocalLoginEmailDirectory`, which imports nothing from identity: it receives the account
   lookup as a callable, wired by the composition root as `users.find_by_id`, and reads the account by
   shape (`email.value`, `tenant_id`) — the `LocalAccessGuard` precedent of receiving a callable. The
   cleaner seam is an `IdentityFacade` read of the login e-mail; it is the follow-up once PR #284
   (which rewrites the facade) is merged, and it changes only the composition root and this adapter's
   constructor. The port is classified as non-writing in rule 10 of `check_layout`.
5. **Content and cadence (delegated: plain text, one e-mail per publication).** Subject "Sua escala
   de DD/MM/AAAA a DD/MM/AAAA mudou"; plain-text body with the employee's name and their shifts in
   that schedule after the batch (civil day of the start — a 01:00 band belongs to the previous
   operational day but is worked on the next calendar day —, start–end, function), or "Você não
   tem mais turnos nesta escala." No HTML (ADR 2.5.0001 non-goal), no debounce: each effective publication is one
   e-mail per affected employee; an ineffective batch saves nothing and sends nothing.

## Alternatives considered

- Notify every allocated employee of the schedule — rejected: one fix mails the whole team.
- Propagate the send failure (the invitation's rule) — rejected: the publication is committed, the
  manager cannot act on it, and the retry hits a version conflict.
- Add `IdentityFacade.login_email` now — deferred: identity is being rewritten by PR #284; the seam
  is one callable.
- Keep the flag optional on the PUT with default off — rejected: whole-settings PUT (§1).
- Debounce/outbox — rejected for v1: needs a sent-state and a worker the Stage does not have.

## Consequences

- The publish request now performs up to N synchronous sends after the save; N is the affected
  employees with login, small in the pilot. A slow provider slows the response, not the commit.
- A delivery failure is visible only in the log; there is no retry or sent-state. A failure of the
  batch lookup drops every e-mail of that publication, not only the failing account's.
- The e-mail does not name the unit or the restaurant: their names live in identity, which this
  Stage does not read. A login with records in two units gets two e-mails told apart only by their
  shifts — a candidate for the identity-facade follow-up of §4.
- Scheduling's adapter depends on the *shape* of identity's `User` (`email.value`, `tenant_id`), not
  on its types; a rename there breaks the contract suite, not the import-linter.
- The staff facade's records carry the login id; its consumers already were authorized to read them.

## References

- Issue #307; roadmap Stage 4.6; `docs/domain/scheduling/shift-scheduling.md` §3.8.
- ADR 2.5.0001 (EmailSender in shared), ADR 2.6.0002 §3 (side effects after commit), ADR 3.1.0002
  (login e-mail), ADR 4.8.0001 §1/§8 (whole settings; flag left to this Stage), concept 4.4 §7
  D-USERID.
- `features/scheduling/application/use_cases/_publication_notice.py`,
  `features/scheduling/application/ports/out/login_email_directory.py`,
  `features/scheduling/adapters/out/identity/local_login_email_directory.py`.

## Nota — §4: o e-mail de login passa a ser lido pela `IdentityFacade`

**2026-12-27 — issue #322.** O follow-up que §4 nomeia, feito como ele previu: `IdentityFacade`
ganha a leitura `login_emails(tenant_id, user_ids) -> {user_id: e-mail}`, sobre o use case
facade-only `GetLoginEmailsUseCase` (nota de mesma data no
[ADR 0.0.0020](./0_0_0020-identity-use-cases-authorize-their-own-target.md)). O filtro de tenant
(L-LE1) e o lote (L-LE2) passam a ser cumpridos por identity, dono da conta: conta desconhecida,
de outro restaurante ou sem restaurante fica fora do mapa. `LocalLoginEmailDirectory` recebe a
fachada no construtor e só repassa; o `composition_root` liga a **mesma** instância da fachada que
serve o gateway de staff e deixa de montar o chamável sobre `users.find_by_id`. Com isso a
consequência *"Scheduling's adapter depends on the shape of identity's `User`"* deixa de valer: o
adapter importa só `identity.application.facade`, pelo par já nomeado no `bc-independence` (ADR
4.5.0003), e não lê a entidade. O port `LoginEmailDirectory`, as suas leis, a classificação na
regra 10 e a absorção da falha (§3) não mudam. O e-mail continua sem nome de unidade e de
restaurante; essa leitura fica para quando o produto pedir. Nota *append-only*; o corpo acima não
foi editado.

## Nota — §5: o e-mail ganha o link da "Minha escala"

**2026-12-28 — Stage 4.7, issue #325.** O corpo passa a terminar com
`{APP_BASE_URL}/minha-escala?semana={primeiro dia da escala}`, montado dentro do mesmo bloco que §3
absorve; continua texto puro. O porquê do destino está no
[ADR 4.7.0001](./4_7_0001-printable-schedule-is-the-frontend-html-page-and-the-email-links-to-my-schedule.md).
Nota *append-only*; o corpo acima não foi editado.
