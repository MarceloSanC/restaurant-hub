---
title: ADR 9.3.0001 — The NF-e XML is read as hostile input with defusedxml, and only an authorized purchase invoice is accepted
description: Architecture Decision Record
when-use: Reference before changing the XML parser, the size limit or the accepted kinds of invoice, before reading another field of the NF-e, or before adding another source of invoices
keywords: [adr, inventory, nfe, invoice, xml, xxe, defusedxml, security, layout-4.00]
status: accepted
created_at: 2026-12-28
updated_at: 2026-12-29
adr_id: 9.3.0001
decision: 'The port InvoiceReader turns the bytes of a file into a PurchaseInvoice; its adapter parses the NF-e distribution file (nfeProc, layout 4.00) with defusedxml and forbid_dtd=True, refuses more than 1 MiB before parsing, reads quantity and value as exact Decimal, and accepts only model 55, production, authorized (cStat 100 or 150), outgoing and normal invoices; the digital signature is not checked.'
context_stage: 9.3-nfe-xml-reader
bounded_context: inventory
---

# ADR 9.3.0001 — Reading the NF-e

> Short ADR (Nygard form) for an N2 change of `docs/COMO-TRABALHAMOS.md` §1.

## Status

`accepted` — 2026-12-28 (Stage 9.3, issue #352). §1 is closed by evidence (class E), §2 and §3 by
convention over the official layout (class C).

## Context

- A manager uploads a file that came from a supplier by e-mail. It is untrusted input that reaches
  an XML parser inside the API process.
- The layout belongs to the tax authority and changes often: the schema package in force on
  2026-12-28 is `PL_010i_v1.03`, published seven days earlier. Since 2026 the CNPJ, and with it the
  access key, may contain letters.
- The repository is public: tests use invented files only.

## Decision

1. **`defusedxml` with `forbid_dtd=True`, behind a 1 MiB limit checked before parsing.** The NF-e
   uses no DTD, so refusing `DOCTYPE` removes entity expansion and external references at once,
   whatever version of Expat the interpreter links. The limit is twice the 500 KB the tax authority
   accepts for the message, to leave room for the protocol and for indentation.
2. **Only the distribution file (`nfeProc`) of a purchase that is worth something:** layout 4.00,
   model 55, `tpAmb` 1, protocol `cStat` 100 or 150, `tpNF` 1 (the supplier's outgoing invoice) and
   `finNFe` 1 (normal), with the same access key in the invoice and in the protocol. Returns,
   adjustments, complements and the recipient's own entry invoices do not mean "goods arrived from
   this supplier"; they are refused with the reason, and the person records a receipt by hand.
3. **Fields, sizes and number formats are those of the official schema**, checked where they protect
   the database: access key `[0-9]{6}[0-9A-Z]{12}[0-9]{26}`, `cProd` 60, `uCom` 6, `xProd` 120,
   `xNome` 60, `qCom` 11 digits and 4 places, up to 990 items. The commercial quantity and unit
   (`qCom`, `uCom`) are read, because they are what the invoice sells; the taxable ones are not.
   Unknown fields are ignored, so a new field in the layout does not break the reading. The file is
   **not** validated against the XSD: that needs `lxml` and a schema update every few weeks.
4. **The digital signature, the check digit of the key and the recipient are not checked.** Whoever
   uploads can already record any manual receipt in that unit, so a forged file adds no power over
   its stock. What it can do is hold the access key of a real invoice in the restaurant (ADR
   9.4.0001, Consequences). The system does not hold the CNPJ of the restaurant to compare.

```
[decision:E] xml-parser — how to parse an untrusted NF-e?
Escolha: defusedxml with forbid_dtd=True, plus a size limit · Alternativas: stdlib ElementTree trusting the linked Expat; own handler over pyexpat; lxml with resolve_entities=False
Base: OWASP XXE Prevention Cheat Sheet, section Python: "For untrusted XML, use the defusedxml parsing interfaces in place of the corresponding standard-library parsing functions" and "set `forbid_dtd=True` on APIs that offer it when DTDs are unnecessary" · Python 3.12 docs, library/xml, "The defusedxml Package": "Use of this package is recommended for any server code that parses untrusted XML data" · defusedxml@0.7.1 ElementTree.py: `forbid_dtd=False` is the default, so it is passed explicitly
Verificado: sustenta (evidence-verifier, 2026-12-28)
Configuração candidata: nenhuma · Reversível: sim (behind the port)
```

```
[decision:E] nfe-layout — which fields, and what is an authorized invoice?
Escolha: nfeProc 4.00, cStat 100 or 150, limits of the schema · Alternativas: accept the bare NFe; read the taxable unit
Base: schema package PL_010i_v1.03 (Portal da NF-e, 2026-12-21), leiauteNFe_v4.00.xsd and tiposBasico_v4.00.xsd: TChNFe `[0-9]{6}[0-9A-Z]{12}[0-9]{26}`, TNfeProc = NFe + protNFe, det maxOccurs 990 · MOC 7.0, Visão Geral, item 6.3: "Deverá ser disponibilizado para o destinatário o mesmo conteúdo da NF-e enviada para a SEFAZ, complementada com a informação da Autorização de Uso" · MOC 7.0, Anexo I, rule B01: "Tamanho do XML de Dados superior a 500 KB"; table of cStat: 100 "Autorizado o uso da NF-e", 150 "Autorizado o uso da NF-e, autorização fora de prazo"
Verificado: sustenta (evidence-verifier, 2026-12-28)
Configuração candidata: other purposes of invoice (finNFe) · Reversível: sim
```

## Alternatives considered

- Standard library alone — rejected: safe only if the linked Expat is recent, which the
  documentation asks each deployment to check.
- `lxml` — rejected: a large binary dependency for a tree of ten fields.
- Accept the invoice without protocol — rejected: a draft the tax authority may have refused.
- Do nothing (type every item) — rejected: it is what the Stage exists to end.

## Consequences

- One new dependency, pure Python and without transitive ones. Its last stable release is from 2021;
  it is a thin layer over the standard library, and the port isolates it.
- The canceled invoice is not detected: the cancellation is another file, after the authorization.
  The person reverses the invoice (ADR 9.4.0001).
- A new major layout is refused with a clear message until someone reads its schema.

## References

- Issue #352; roadmap Stage 9.3.
- ENCAT. **Pacote de Liberação nº 010i v1.03**, schemas XML da NF-e, 21 dez. 2026; **Manual de
  Orientação do Contribuinte**, versão 7.0, Visão Geral e Anexo I. Available at:
  https://www.nfe.fazenda.gov.br/portal/. Accessed: 28 Dec. 2026.
- OWASP. **XML External Entity Prevention Cheat Sheet**. Available at:
  https://cheatsheetseries.owasp.org/cheatsheets/XML_External_Entity_Prevention_Cheat_Sheet.html.
- PYTHON SOFTWARE FOUNDATION. **XML Processing Modules**, Python 3.12. Available at:
  https://docs.python.org/3.12/library/xml.html.

## Nota — um motivo por recusa

**2026-12-29 — issue #426.** A recusa `invoice_not_accepted` (422) leva também `reason`, um valor por
motivo da §2: `unsupported_layout`, `consumer_receipt` (modelo 65), `other_document`,
`test_environment`, `canceled` (`cStat` 101, 151 e 155), `not_authorized`, `complement`, `adjustment`,
`return`, `other_purpose` e `inbound` (`tpNF` 0 de finalidade normal). O `code` não mudou, porque a tela
de hoje decide por ele. O que se recusa também não mudou: a cancelada já era recusada, só que com a
frase da não autorizada. Os três `cStat` de cancelamento vieram de fontes de terceiros, e não da tabela
oficial; código que falte ali sai como `not_authorized`, e continua recusado. Nota *append-only*; o corpo acima não foi editado.
