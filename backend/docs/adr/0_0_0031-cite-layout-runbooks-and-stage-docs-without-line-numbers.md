---
title: ADR 0.0.0031 — Docs cite LAYOUT, runbooks and Stage concepts/technicals by section, never by line number
description: Architecture Decision Record
when-use: Reference before citing docs/LAYOUT.md, a runbook or a Stage concept.md/technical.md from any doc, or before changing what make docs-check enforces about those citations
keywords: [adr, process, docs, layout, runbook, concept, technical, citation, line-number, docs-check, gate, issue-174]
status: accepted
created_at: 2026-12-14
updated_at: 2026-12-14
adr_id: "0.0.0031"
decision: 'Docs cite LAYOUT.md, a runbook and a Stage concept or technical by section plus an optional label (`LAYOUT.md` §2 › `services/`, concept 3.5 §13 › "Vincular login existente"), never by line number. check_adr_code_citations.py gains these targets with the narrow line rule it already applies to code; their anchors are not resolved against HEAD. The quoted-example form and `x.py` at N stay out.'
context_stage: 0.0-global
bounded_context: transversal
---

# ADR 0.0.0031 — Docs cite LAYOUT, runbooks and Stage concepts/technicals by section, never by line number

> ADRs are written and consumed in **English**, even when the rest of the project docs are in
> Portuguese. Short ADR (N2 of `docs/COMO-TRABALHAMOS.md` §1): it changes what `make docs-check`
> enforces.

## Status

`accepted` — decided in issue #174 (finding of the PR #157 audit, issue #154). **Partially
supersedes** [ADR 0.0.0019](./0_0_0019-cite-overview-adrs-and-code-by-stable-anchor.md),
Decision 5, the bullet "Other targets", which left these docs out of every gate. Each fork below is
a convention closed by the precedent of ADRs 0.0.0012, 0.0.0017 and 0.0.0019; none needed the owner.

## Context

1. After ADR 0.0.0019, three kinds of target were still cited by line with no gate: `LAYOUT.md`
   (`LAYOUT.md 38`, twice in the 4.1 technical, plus `§2 (linha 38)` in its references),
   Stage concepts (`concept.md 301–308`, `691–696`, `926–933`, `63–65`, `376–381`, `725` and
   `concept 3.5 §13, linhas 1009–1019`) and the `validate-ci-gate.md` runbook (`:25`/`:337` in the
   1.2 technical). A dated note above a cited line moves the pointer without an error.
2. These targets are not shaped like the domain docs. `LAYOUT.md` loses sections when the rule
   they explained goes away: §8 ("Nota sobre `in` como nome de diretório") left in `ccb97aea`, and
   §6's "Exceção provisória ao item 5" left in `a5d02e85`, while done Stage docs and ADR 3.4.0001
   still point at them. A concept's `§5.16` is item 16 of the invariant list in §5, not a heading.
   A runbook's sections are titles (`§Maintenance`, `§Class 5c`).
3. `concept.md` and `technical.md` repeat in every Stage folder, so the file name alone does not
   say which one is cited. The corpus names them by path (`docs/stages/3.6-staff-http/concept.md`)
   or in prose with the Stage number (`the Stage 3.6 concept`, `concept 4.2 §7`).

## Decision

`[decision:C] 0.0.0031 — how docs cite LAYOUT, runbooks and Stage docs, and which gate checks it`
Escolha: section + optional label, no anchor resolution, in `check_adr_code_citations.py` ·
Alternativas: fold into `check_domain_citations.py` with anchors resolved; a fourth script;
anchors without gate · Degrau (C): 1 (ADR 0.0.0017 Decision 3, "one script per grammar", and ADR
0.0.0019 Decision 3, symbols not resolved for history). Base: issue #174 body; the dry runs below.
Configuração candidata: nenhuma · Reversível: sim (drop the targets from the gate).
Verificado: não verificado (§4.2) — not a port, schema, OpenAPI contract or security rule.

1. **Form.** `` `LAYOUT.md` §2 › `services/` ``, `` `validate-ci-gate.md` §"Maintenance" `` (or
   the title unquoted, as the corpus already writes it), `` `docs/stages/3.2-staff-application/concept.md`
   §4 › "L-E5 —" `` and, in prose, `concept 3.5 §13 › "Vincular login existente"`. The label is
   text of the section at the time of the citation; for a concept, `§N` is the numbered `##`
   heading, and an item of a list in it goes in the label or in prose (`§5 regra 13`).
2. **Gate.** `check_adr_code_citations.py` takes the three targets, with the narrow rule 1 it
   applies to code: a number right after the reference (`LAYOUT.md 38`, `concept.md 25`), the
   word `linha`/`line`/`l.` and `#L38`. Unlike code, a 2–4 digit number right after a doc is a line
   even when a word follows (`LAYOUT.md 38 marca`): prose about a doc does not count things
   with the doc's name in front. A single digit right after is a line only with the word (`(1)`
   enumerates). References: `LAYOUT.md` (any path), `LAYOUT §`, every `docs/runbooks/*.md` by file
   name (discovered, so a new runbook needs no gate edit), `concept.md`/`technical.md` by name or
   path, and `Stage N.M concept`, `N.M technical`, `concept N.M`, `concept da Stage N.M`.
3. **Anchors are not resolved.** It is the code grammar of ADR 0.0.0019 Decision 3, not the
   domain one: these docs drop sections (context 2), and resolving against HEAD would fail the
   done Stage docs and accepted ADRs that cite a section of their time. A dry run with the domain
   gate's resolution flagged 103 anchors that do not resolve at HEAD, most of them concept `§5.N`
   list items and the removed LAYOUT §8. This is also why the targets join the
   ADR/code script, whose grammar already is "reference + free locator", and not the domain script.
4. **Conversion.** Every line citation to these targets in `docs/`, outside the technical §7, was
   converted to the content it cited in the commit that wrote the number (`6a32f71c` for
   `shift-scheduling.md` and ADRs 4.1.0004 and 4.1.0006, `66bd49aa` for the 4.3 concept). Accepted
   ADRs 4.1.0004 and 4.1.0006 changed only in the pointer. The 1.2 technical's `:25`/`:337` named no
   target in the sentence and the gate cannot see it; it was rewritten by hand.
5. **Out of the gate, with the reason:**
   - **A target name inside a code span that continues with a space** (`` `concept.md 301–308` ``,
     `` `overview.md 44` ``): the forbidden form quoted as an example. ADRs 0.0.0012, 0.0.0017 and
     0.0.0019 use it that way, and their bodies cannot be edited. The exemption now holds in this
     gate too, but not when the span closes or is a link before the number.
   - **`` `x.py` at 113 ``** (a preposition between the code file and the number): the corpus has
     none, and the Portuguese reading (`` `employee.py` em 100% ``) is coverage, not a line.
     A rule would have to tell them apart with no case to test it on.
   - **A Stage doc named only by the bare word** (`o concept, linha 50`): the gate cannot tell
     which Stage, and "technical" is also an English adjective. The CONVENTIONS form names the
     Stage. Same limit as the other three gates: a line cited without its target is invisible.
   - **The technical §7, fenced blocks, frontmatter and an ADR's `## Errata`**, as in ADR 0.0.0019.
   - **`frontend/docs/`**: not scanned by the backend gates, as before; outside issue #174.

## Alternatives considered

- **Fold into `check_domain_citations.py`, anchors resolved** — rejected: the dry run flagged 103
  anchors (concept `§5.N` items, LAYOUT §8 removed in `ccb97aea`) and dozens of false line hits
  (`§5 regra 13`, `Tasks 03–04`); fixing them means rewriting the history of done Stages.
- **A fourth script** — rejected: same grammar as code citations (reference + free locator + narrow
  line rule), so ADR 0.0.0017 Decision 3 puts it in the existing script.
- **Anchors without gate** — rejected: the next technical that writes `LAYOUT.md 38` brings
  the drift back, as with the roadmap before ADR 0.0.0012.

## Consequences

- A dated note in `LAYOUT.md`, a concept or a runbook no longer moves any citation without error.
- A renamed or removed section of these docs does not fail the gate. The cost is that a stale
  anchor is found by review, not by `make docs-check`; the line number was no better.
- `check_adr_code_citations.py` now owns four targets: ADRs, code, and these process docs.

## References

- Issue #174; issue #154 (finding comment); PR #157.
- [ADR 0.0.0012](./0_0_0012-cite-the-roadmap-by-stable-anchor.md),
  [ADR 0.0.0017](./0_0_0017-cite-domain-docs-by-stable-anchor.md) and
  [ADR 0.0.0019](./0_0_0019-cite-overview-adrs-and-code-by-stable-anchor.md) — the precedents.
- [`CONVENTIONS.md`](../CONVENTIONS.md) §5 "Citação ao LAYOUT, a runbook e a concept/technical de
  Stage" — the rule.
- [`scripts/check_adr_code_citations.py`](../../scripts/check_adr_code_citations.py) and
  [`tests/unit/test_check_adr_code_citations.py`](../../tests/unit/test_check_adr_code_citations.py).
