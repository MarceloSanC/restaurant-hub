---
title: ADR 10.1.0002 — The sales file is hostile input, refused as a whole with line and reason, and text is neutralised on export, not on import
description: Architecture Decision Record
when-use: Reference before accepting another uploaded file, before changing the sales file model or its limits, or before writing any CSV or spreadsheet export
keywords: [adr, pos, csv, upload, limits, formula-injection, owasp, excel, encoding, personal-data]
status: accepted
created_at: 2026-12-28
updated_at: 2026-12-28
adr_id: 10.1.0002
decision: 'The sales CSV is the raw request body (text/csv, no multipart), read only after authorization and up to 2 MB and 20,000 sale lines; its columns are exactly ours; any defect refuses the whole file with 422 listing line, column and reason without echoing the cell; text that a spreadsheet would run as a formula is stored verbatim and must be neutralised by whoever exports, which a test over src/ enforces.'
context_stage: 10.1-daily-sales-import
bounded_context: pos
---

# ADR 10.1.0002 — Reading the sales file, and the text that becomes a formula

> Short ADR (Nygard form) for an N2 change of `docs/COMO-TRABALHAMOS.md` §1.

## Status

`accepted` — 2026-12-28 (Stage 10.1, issue #353). Closed by evidence and convention (records below).

## Context

- First file upload of the API. `python-multipart`, which FastAPI needs for form files, is not a
  dependency of the project.
- The file is written by hand in Excel, or pasted from a PDV report that may carry customer data.
- A Brazilian Excel saves `;`, decimal comma, `dd/mm/yyyy`, and UTF-8 with BOM or Windows-1252.
- Names such as `+ Bacon` or `- Cebola` are common in a menu, and a cell starting with `=`, `+`, `-` or
  `@` can run as a formula when a spreadsheet opens it.

## Decision

1. **The body is the file.** `POST /units/{unit_id}/sales/imports` takes `text/csv` as the raw body.
   The browser sends the chosen file directly. The `Content-Type` is documented and not enforced:
   browsers on Windows label a CSV by the installed program. Anything else fails at the header.
2. **Limits before parsing.** Authorization comes before the first byte is read. Reading stops past
   2 MB (`413`), counted on what arrives and not on `Content-Length`. Parsing stops past 20,000 sale lines. Estimate,
   not measurement: 500 products a day make 15,000 lines a month, about 1 MB. No report of the pilot
   restaurant was seen yet; both limits are constants.
3. **Our model, all or nothing.** The columns are `dia;codigo;nome;quantidade;valor_total`, in any
   order; one more or one less refuses the file, which is what keeps a column of customer data out.
   Every defect found is reported at once (`422 sales_file_rejected`, the first 50 in `problems`,
   the count in `problem_count`); a broken quote or the line limit ends the reading there. The reason **never repeats the cell**, because the answer reaches
   screens and logs. Ambiguous writing is refused, not guessed: `1.234`, extra decimals, a code that
   Excel turned into `7,89E+12`, the same code twice on one day.
4. **Formula text is stored as typed and neutralised on export.** Only the spaces around a cell are
   dropped, by the file reader. The rule for any future export: a
   text cell whose first character is `=`, `+`, `-`, `@`, tab, CR, LF or a full-width variant
   (`＝＋－＠`) does not leave as is; every field is quoted and inner quotes are doubled, because
   the separator and the quotes can also open a new cell. The exporting Stage picks the prefix for its target
   program: OWASP warns that Excel may drop the usual ones when the file is saved again, and
   recommends a tab inside the quoted field. `tests/unit/test_spreadsheet_export.py` fails when a module of `src/`
   starts writing a spreadsheet, until it is listed there with its own proof. Control characters
   inside a text are refused, so a stored name never holds tab, CR or LF.

```
[decision:E] formula-text — where is text that becomes a formula neutralised?
Escolha: on export, with a test that blocks an unlisted exporter · Alternativas: refuse on import; escape on import · Degrau (C): n/a
Base: OWASP, CSV Injection: "occurs when websites embed untrusted input inside CSV files" and "ensure that no cells begin with any of the following characters" (the risk is in the file produced) · ADR 2.3.0005 (names persisted verbatim)
Verificado: parcial→corrigido (2026-12-28, evidence-verifier: the Excel warning says "may", and separators and quotes also matter; §4 rewritten); completeness read by decision-reviewer
Configuração candidata: nenhuma · Reversível: sim
```

```
[decision:C] sales-upload — how does the file reach the API?
Escolha: raw text/csv body, 200 · Alternativas: multipart form; JSON with the rows parsed by the browser · Degrau (C): 5
Base: RFC 9110 §15.5.14 (413 Content Too Large) · FastAPI docs, Request Files: "To receive uploaded files, first install python-multipart" · uv.lock (python-multipart absent)
Verificado: sustenta (2026-12-28, evidence-verifier: RFC, FastAPI 0.139.0 docs, uv.lock); completeness read by decision-reviewer
Configuração candidata: multipart when a request needs a file and fields · Reversível: sim (one route)
```

## Alternatives considered

- **Refuse formula text on import** — rejected: it would refuse `+ Bacon`, a legitimate product.
- **Escape it on import** — rejected: the stored code would no longer match the PDV code, and the
  screen would show the escape.
- **Import the valid lines and report the others** — rejected by the issue: the day's total would be
  wrong and look right.
- **Sum a repeated code** — rejected: a line pasted twice would double the sale in silence.
- **Parse in the browser** — rejected: the rules would live in the client, and the API would still have to
  check them.
- Do nothing — rejected: the file is the only source of sales until Eyemobile is connected.

## Consequences

- A PDV report has to be brought to our model before sending; the template is
  `docs/domain/pos/daily-sales-template.csv`.
- The file name is not received or stored, and neither is the file.
- Personal data typed inside a product name is not detected.
- The export test is a heuristic: a CSV assembled by hand with string joins and no `text/csv` type
  escapes it.

## References

- Issue #353; `docs/domain/pos/daily-sales.md` §4.
- OWASP. **CSV Injection**. https://owasp.org/www-community/attacks/CSV_Injection. Accessed: 28 Dec. 2026.
- RFC 9110, §15.5.14. https://www.rfc-editor.org/rfc/rfc9110.
- FASTAPI. **Request Files**. https://fastapi.tiangolo.com/tutorial/request-files/.
