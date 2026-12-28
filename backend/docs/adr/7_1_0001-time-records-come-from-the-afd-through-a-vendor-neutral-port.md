---
title: ADR 7.1.0001 — Time records are read as AFD, from the RHiD cloud API, behind a vendor-neutral TimeRecordSource port
description: Architecture Decision Record
when-use: Reference before writing the Control iD adapter, changing the TimeRecordSource port, choosing the sync cursor or the idempotency key, or storing anything that identifies a person of the time clock
keywords: [adr, timeclock, control-id, rhid, idclass, idface, afd, nsr, port, sync, cursor, cpf, lgpd, assum-1]
status: accepted
created_at: 2026-12-28
updated_at: 2026-12-28
adr_id: 7.1.0001
decision: 'timeclock reads raw punches in the AFD layout of Portaria MTP 671/2021, fetched in v1 from the RHiD cloud API (AFD 671 download) by NSR cursor, behind a TimeRecordSource port that knows no vendor name, no punch direction and no CPF; a punch is unique by (source, NSR), its instant is absolute, and the person is an opaque keyed hash of the document, linked to the employee record inside timeclock.'
context_stage: 7.1-controlid-spike
bounded_context: timeclock
---

# ADR 7.1.0001 — Time records are read as AFD through a vendor-neutral port

> ⚠️ **Note (2026-12-28):** the port law of §Decision 3 "a malformed punch line fails the batch"
> was **reversed** by issue #339 (Stage 7.3): the line is reported and the rest is read. See the
> dated note at the end; the body is not edited.

## Status

`accepted` — 2026-12-28 (Stage 7.1, issue #327), on evidence and convention
(`evidence-resolution`). It rests on public documentation only: nothing was called with a real
account. What only the pilot can confirm is the closed list of `attendance.md` §8; an answer there
that contradicts this ADR supersedes the affected point.

## Context

ASSUM-1 presumes the pilot's Control iD is readable through a cloud API. Read on 2026-12-28, the
manufacturer publishes three APIs, and they are different products:

| Channel | What the documentation states | Consequence |
|---|---|---|
| **RHiD cloud API** (Swagger 2.0, version 0.0.1, `/v2/api.svc`) | `POST /login` takes e-mail and password and returns a JWT for the `Authorization: Bearer` header. `GET /report/afd/download671` returns the AFD of one device: "o intervalo entre 'dataIni' e 'dataFinal' não pode exceder 90 dias; 'limit' não pode exceder 50000", from `nsrInicial`. For REP-P, "o 'idEquipamento' deve ser o idCompany somado a 99000000"; `/report/afd_coletor_marcacao/download671` gives the AFD of one REP-P collector. `GET /person` lists `id`, `cpf`, `name`, `registration`; `GET /device` lists devices with `lastSyncDate`. | Reachable from anywhere; no equipment access. |
| **iDClass local API** (REP) | HTTPS on the device's own address, self-signed certificate; `login.fcgi` returns a session; `get_afd.fcgi?mode=671` takes `initial_nsr` or `initial_date`. | Same file; needs a process inside the restaurant's network. |
| **Access-line local API** (iDFace) | `load_objects.fcgi` on `access_logs`: `id`, `time` ("Horário da ocorrência em Unix Timestamp"), `user_id`, `event`. | Access log, not a time record: no NSR, no CPF. |

Neither RHiD nor iDClass documents a webhook, a rate limit or the token/session lifetime. The iDFace
datasheet places it as "Coletor compatível com o software RHiD (REP-P) conforme Portaria MTP
671/2021"; the RHiD manual says devices reach it through iDCloud "sem necessidade de intervenção do
usuário".

Portaria 671, art. 81: "Todos os tipos de sistema de registro eletrônico de ponto devem gerar o
Arquivo Fonte de Dados". Its layout (version 004, 2026-07-31) has punch records of type 3 (REP-C,
REP-A) and 7 (REP-P) holding NSR, date-time with offset, and the CPF. **There is no in/out field.**

## Decision

1. **The integration format is the AFD 671, not a vendor's JSON.** One parser serves the RHiD
   download, the iDClass local download and a file uploaded by hand.
2. **The v1 channel is the RHiD cloud API**, with a dedicated RHiD operator account of minimum
   access. Which of the two AFD routes and which `idEquipamento` serve the pilot depends on its
   equipment (§8 of the domain doc); that is adapter configuration, not port shape.
3. **The port** (draft; Stage 7.3 owns the final names):

   ```python
   class TimeRecordSource(Protocol):
       def fetch_after(self, source: ClockSourceRef, after: int | None) -> TimeRecordBatch: ...
       def list_people(self, source: ClockSourceRef) -> tuple[ClockPerson, ...]: ...

   # ClockSourceRef:  tenant_id, source_id, timezone (IANA, of the unit it serves)
   # TimeRecordBatch: records, last_sequence, has_more, covered_until (aware)
   # RawTimeRecord:   sequence (NSR), punched_at (aware, whole minute), person_ref
   # ClockPerson:     person_ref, name, registration — shown to link, never stored
   ```

   Port laws: records come ordered by `sequence`; `after=None` means from the beginning; re-reading
   returns the same records; an unknown record type is skipped, a malformed punch line fails the
   batch; nothing is written at the source; authentication, 90-day windows and the 50000 limit are
   the adapter's business; "unavailable" and "credentials refused" are two port errors. The credential and the
   device are resolved by the adapter **from the tenant of the source**; a tenant without its own
   configuration is refused, never served by another's.
4. **Cursor and idempotency are the NSR.** Unique key `(source, sequence)`. The date is not a
   cursor: type 7 carries both the punch time and the recording time and an off-line flag, so a
   late punch arrives with a new NSR and an old time. A replaced device is a new source.
5. **`punched_at` is an absolute instant**, stored with time zone; the unit's zone (ADR 4.1.0005)
   turns it into wall-clock for reconciliation. An AFD in the older layout has no offset: the
   adapter applies the unit's zone.
6. **No CPF leaves the adapter.** `person_ref` is an HMAC-SHA-256 of the tenant id and the normalized
   document, under a server secret of its own. It is stable across channels, survives a person
   re-created in RHiD, and is still personal data. The law sets the principle; the hash is our
   application of it. Changing the secret means re-reading the file from the start and matching old and
   new references by NSR, possible while the source still serves it. The adapter reads only the whitelisted fields of
   `/person` (which also returns card, password and photo fields), never calls
   `/person/withtemplates`, and logs no line of the file.
7. **The link person → employee belongs to timeclock**, by record id, and staff keeps no document
   (ADR 3.1.0002). The RHiD people list is company-wide: a source serves one unit in v1.

```
[decision:E] D-FORMAT — formato de integração das marcações
Escolha: AFD 671 · Alternativas: JSON de apuração do RHiD; access_logs do iDFace
Base: Portaria MTP 671/2021 art. 81 "Todos os tipos de sistema de registro eletrônico de ponto devem gerar o Arquivo Fonte de Dados"
Verificado: sustenta (evidence-verifier, 2026-12-28); REP certificado na Portaria 1510 pode manter o leiaute antigo (art. 96, § 1º)
Configuração candidata: canal por fonte (nuvem, rede local, arquivo) · Reversível: sim (o port não muda)

[decision:C] D-PERSON — o que identifica a pessoa no nosso banco
Escolha: hash com chave do documento, por restaurante · Alternativas: CPF em claro; id de pessoa do RHiD · Degrau (C): 2
Base: Lei 13.709/2018 art. 6º, III "limitação do tratamento ao mínimo necessário"
Verificado: sustenta (evidence-verifier, 2026-12-28); o hash é inferência nossa, não exigência expressa
Configuração candidata: nenhuma · Reversível: sim, enquanto a fonte servir o arquivo desde o início (decisão 6)
```

## Alternatives considered

- `GET /apuracao_ponto` (RHiD's computed day) — rejected as the source: it reconciles against the
  schedule registered in RHiD, not ours, one person per call, and its field list is not published.
- iDFace `access_logs` directly — rejected: outside the REP-P trail, no CPF, needs the local network
  or our server speaking the device's push protocol.
- iDClass local API — kept as fallback channel: same format, but needs an agent on site.
- Store the CPF — rejected: a national document held only to join two lists.
- RHiD person `id` as key — rejected: the AFD does not carry it, and it dies with the channel.
- Do nothing — rejected: Step 7 has no input.

## Consequences

- Stage 7.2 depends on this port's records only; adapter, persistence and delivery can progress over
  a fake (`attendance.md` §9).
- In/out must be inferred by pairing (`attendance.md` §4), and corrections made in RHiD do not
  change the AFD punches we read.
- The RHiD Swagger is version 0.0.1 and carries internal review notes: the adapter needs recorded
  fixtures (anonymized) and tolerant error handling — an invalid token is documented as 401 in
  `/login` and as 400 in the AFD routes.
- A third-party credential enters the system: server secret in v1, never a table column in clear.
- If the pilot has no RHiD subscription, the channel becomes the iDClass agent or file upload; the
  port, parser and domain stay.

## References

- Issue #327; `overview.md` §3 › "ASSUM-1"; `attendance.md` (domain); ADR 3.1.0002; ADR 3.5.0001;
  ADR 4.1.0005.
- CONTROL iD. **RHiD API** (Swagger). https://www.rhid.com.br/v2/swagger.svc/swagger.json — SHA-256
  `bebbdbc72d754f25bab18c590a2d605786d069784f5c2951df333ef75fe3a89e`.
- CONTROL iD. **API de Comunicação — iDClass**, versão 4.0.1.
  https://www.controlid.com.br/suporte/api_idclass_latest.html
- CONTROL iD. **API Linha de Acesso** (Lista de Objetos; Modo Ponto; Conexão com iDCloud).
  https://www.controlid.com.br/docs/access-api-pt/
- CONTROL iD. **iDFace datasheet**; **Manual RHiD** (REP › Comunicações; Níveis de Acesso).
  https://www.controlid.com.br/manual/idface-datasheet.pdf ·
  https://www.controlid.com.br/suporte/manual_rhid/
- BRASIL. **Portaria MTP nº 671/2021**, arts. 73–101 (compiled text, file of 08/12/2026) and **Leiaute do
  AFD**, 31/07/2026 (gov.br, "Registro Eletrônico de Ponto - REP").
- BRASIL. **Lei nº 13.709/2018**, art. 6º, III. All accessed on 2026-12-28.

## Nota — §Decision 3: a forma final do port

**2026-12-28 — Stage 7.3, issue #339.** Os nomes do rascunho ficaram. Mudou:

- **Linha estragada não derruba o lote.** O critério de aceite da #339 pede que ela não derrube a
  leitura nem suma. `TimeRecordBatch.issues` a relata com motivo, número da linha e NSR, sem conteúdo.
  Tipo de registro desconhecido também é relatado, não só pulado.
- **O cursor só avança por linha confiável.** Uma linha estragada pode ter o próprio NSR estragado;
  no fim do arquivo ela é relida na próxima vez.
- **`covered_until` pode ser nulo**: "não se sabe". Vem preenchido só na última página, com o arquivo
  completo pelo trailer e com a última comunicação de todos os relógios da fonte. Sem ele não há falta.
- **`ClockPerson.person_ref` pode ser nulo**: pessoa sem CPF no RHiD aparece, mas não se vincula.
- **Quatro erros**, não dois: fora do ar, credencial recusada, resposta fora do contrato e fonte não
  configurada para o restaurante.
- **O leiaute da Portaria 1510** (§Decision 5, sem fuso) não é lido: o canal da v1 baixa sempre o 671.
- **O CRC do REP-C** não tem algoritmo definido no leiaute. O do cabeçalho decide se o arquivo usa
  CRC-16/KERMIT; se não usa, as linhas entram com aviso.

O que a documentação do RHiD não afirma está só em
`backend/src/restaurant_hub/features/timeclock/adapters/out/controlid/assumptions.py`, cada item com o
V correspondente de `attendance.md` §8. Nota *append-only*; o corpo acima não foi editado.
