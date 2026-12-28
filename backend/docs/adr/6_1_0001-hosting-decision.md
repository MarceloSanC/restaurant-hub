---
title: ADR 6.1.0001 — Host the pilot on one VPS with Docker Compose, Postgres in the same stack and the SPA on the same origin
description: Architecture Decision Record
when-use: Reference before Stage 6.2 (deploy pipeline) and 6.3 (backup, runbook), before Stage 7.1 decides how the Control iD clock reaches the API, before moving the database to a managed Postgres, and when Step 13 sizes the central SaaS
keywords: [adr, hosting, deploy, vps, paas, docker-compose, postgres, btree-gist, backup, control-id, spa, cost]
status: proposed
created_at: 2026-12-14
updated_at: 2026-12-14
adr_id: "6.1.0001"
decision: 'Proposed: the pilot runs on one VPS with Docker Compose (reverse proxy serving the SPA and routing /api to the runtime image, Postgres 16 in the same compose, one-shot migrate service), images pulled by digest, a nightly verified pg_dump copied off-site; managed PaaS and a local install in the restaurant are the alternatives, and the host choice is the owner''s.'
context_stage: 6.1-hosting-study
bounded_context: shared
---

# ADR 6.1.0001 — Pilot hosting: one VPS with Docker Compose

> ADRs are written and consumed in **English**, even when the rest of the project docs are in
> Portuguese. Issue #305.

## Status

`proposed` — 2026-12-14. The technical facts below (extension support, clock reachability,
backup) were closed by evidence (`evidence-resolution`). The choice of host and the money spent
on it are a business preference (class P): the owner accepts or swaps the recommended option.

2026-12-28: the owner deferred the choice. For now everything runs locally; Stage 6.2 waits for a
host to be chosen, and this ADR stays `proposed` until then.

## Context

The pilot is one restaurant with two units, a few dozen employees (overview ASSUM-5): one
FastAPI process, one PostgreSQL 16 database well under 1 GB, and the SPA in `frontend/` (a static
`npm run build`, API origin in `VITE_API_BASE_URL`). Docker exists since day one so that both
cloud and local install stay possible (overview §6). Forces:

- **Step 13** turns the product into a self-service SaaS for many restaurants; tenancy is
  row-level in one Postgres (roadmap ROADMAP-3). The scale target used below is ~10 restaurants.
- **`btree_gist`.** Migration `0006_scheduling` runs `CREATE EXTENSION IF NOT EXISTS btree_gist`
  (ADR 4.4.0001 §3); a host that refuses it forces the day-ledger fallback (ADR 4.4.0001,
  Alternative B).
- **Control iD (Step 7).** The clock lives on the restaurant LAN. The overview assumes a cloud API
  (ASSUM-1), still unvalidated (Stage 7.1).
- **Who reads it.** Managers work in the restaurant; employees read "my schedule" from their own
  phones, outside the restaurant network.
- Solo developer: every option is weighed by the operational work it adds.

### Monthly cost (prices read 2026-12-14; BRL at PTAX sell 2026-12-11: USD 5.7407, EUR 6.1919)

| Option | Pilot | ~10 restaurants | Backup included |
|---|---|---|---|
| **A. PaaS — Render** | web `0.5c-512mb` US$7 + Postgres `0.1c-256mb` US$6 + 1 GB × US$0.30 = **US$13.30 ≈ R$76** | web `1c-2g` US$25 + Postgres `0.5c-1g` US$19 + 5 GB = **US$45.50 ≈ R$261** (US$70.50 ≈ R$405 with the Pro workspace for 7-day PITR) | PITR 3 days (Hobby) / 7 days (Pro) |
| **B. VPS — Hetzner** (recommended) | CPX12 (1 vCPU AMD, 2 GB, 40 GB NVMe) €9.99 in Helsinki (€11.99 in Germany) + server backup €2.00¹ = **€11.99 ≈ R$74** (excl. VAT) | CPX22 (2 vCPU, 4 GB) €16.99 + €3.40 = **€20.39 ≈ R$126** | our nightly dump + provider snapshots |
| B'. VPS — DigitalOcean | 2 GiB Droplet US$12 + daily backups 30% = **US$15.60 ≈ R$90** | 4 GiB plan not priced here | same as B |
| B''. VPS in Brazil — Hostinger KVM 1 | 1 vCPU, 4 GB, 50 GB: **R$29,99** promo (24-month prepay R$719,76), **R$59,99** on renewal | same plan fits (4 GB) | not checked |
| **C. Local install** | no hosting fee; hardware, no-break and remote-access tool not priced | ten machines, ten installs, ten networks | only what we ship off-site |

¹ Hetzner shows the backup only as "starting at: € 1.0980" on the €5.49 plan, i.e. 20%; applied
to the larger plans by inference.

Off-site copy of the dumps: Backblaze B2 "First 10GB storage is always free", then
$6.95/TB/30 days; Cloudflare R2 free tier 10 GB-month — the pilot's dumps fit in the free tier
of either. SPA: free on Render static sites and Cloudflare Pages when served apart from the API.
Rejected cheap databases: Supabase Free pauses "after 1 week of inactivity"; Neon Free keeps 6
hours of history. Data volume (< 1 GB) is an estimate from ASSUM-5, not a measurement.

## Decision

Recommended option **B: one VPS with Docker Compose**, Hetzner CPX12 for the pilot (Hostinger
KVM 1 if the owner wants a Brazilian location and BRL billing). The shape mirrors the homolog
deploy of the owner's `order-hub` (`backend/deploy/homolog/` and runbook `deploy-homolog.md`
there), which already runs this way:

1. **Compose of production** (Stage 6.2): a reverse proxy (Traefik, as in `order-hub`, or Caddy)
   with TLS; the `runtime` stage of `backend/Dockerfile`; `postgres:16-alpine`, the image CI
   already runs the migrations against (`.github/workflows/ci.yml`); a one-shot `migrate`
   service before the API starts. Secrets from files, never from the image.
2. **Postgres on the same host.** It owns its superuser, and btree_gist ships with the image, so
   no fallback is needed. Moving to a managed Postgres later is `pg_dump`/`pg_restore`.
3. **SPA on the same origin.** The proxy serves `frontend/dist` and routes `/api` to uvicorn;
   `VITE_API_BASE_URL` is the public origin and the CORS allowlist stays empty.
4. **Backup and restore** (Stage 6.3): nightly `pg_dump --format=custom`, checked with
   `pg_restore --list` before old dumps are pruned (the `order-hub` `backup-db.sh` +
   `crontab.example` pattern), copied off-site (B2 or R2), plus the provider's server backup; a
   restore drill documented in the runbook.
5. **Remote update** (Stage 6.2): CI publishes the image to GHCR; the deploy pins it by digest,
   runs `migrate`, then `up -d`; rollback is the previous digest.
6. **Control iD** (Stage 7.1 decides): no inbound port at the restaurant. Either the Control iD
   cloud (RHiD/iDCloud) has a usable API, or a small collector on a restaurant machine reads the
   punches from the clock over the LAN and sends them to the API over outbound HTTPS.
7. **Step 13**: this compose already is the central multi-tenant SaaS (ROADMAP-3). Growth is a
   larger plan (CPX22 → CPX32), then the database to a managed Postgres; nothing is merged.

```
[decision:E] H-BTREE — O Postgres de cada opção permite CREATE EXTENSION btree_gist ao usuário da aplicação?
Escolha: sim em todas as opções avaliadas; o fallback do ADR 4.4.0001 (Alternative B) não é acionado · Alternativas: tabela de dias (fallback) · Degrau (C): —
Base: postgresql.org/docs/16/btree-gist.html "This module is considered "trusted", that is, it can be installed by non-superusers who have CREATE privilege on the current database." · render.com/docs/postgresql-extensions "To enable any supported extension, run the CREATE EXTENSION command" (btree_gist na lista PG13+) · neon.com/docs/extensions/pg-extensions (btree_gist 1.7 em PG16) · docs.digitalocean.com …/supported-extensions "You can install supported extensions with psql's CREATE EXTENSION command" · VPS: postgres:16-alpine, a mesma imagem em que o CI roda a 0006
Verificado: sustenta — evidence-verifier 2026-12-14, fonte bruta
Configuração candidata: nenhuma · Reversível: sim (o fallback segue registrado no ADR 4.4.0001)
```

```
[decision:E] H-CLOCK — Como o relógio Control iD na rede do restaurante alcança uma API hospedada fora dela?
Escolha: pela nuvem da Control iD (se a 7.1 achar API) ou por um coletor na LAN que lê o relógio e envia por HTTPS de saída; nunca porta do relógio aberta para a internet · Alternativas: redirecionar porta do roteador para o relógio; VPN site-a-site · Degrau (C): —
Base: controlid.com.br/suporte/api_idclass_latest.html "Cada comando é uma chamada HTTPS POST com Content-Type: application/json e possui uma URL própria" (exemplo https://192.168.0.129/login.fcgi; marcações por get_afd.fcgi) — o servidor chama o aparelho; a página não traz URL de servidor configurável, só set_idcloud
Verificado: sustenta — evidence-verifier 2026-12-14, fonte bruta
Configuração candidata: modo push da API de acesso, se o aparelho do piloto for da linha de controle de acesso · Reversível: sim (a 7.1 fecha)
```

```
[decision:C] H-SPA — Onde servir a SPA na opção recomendada?
Escolha: mesma origem, pelo proxy do compose · Alternativas: Cloudflare Pages ou Render static site em outra origem, com CORS liberando essa origem · Degrau (C): 5
Base: [SEM-FONTE-PRIMÁRIA] — as duas funcionam (env.ts lê VITE_API_BASE_URL); mesma origem dispensa CORS e um serviço externo
Verificado: não verificado (§4.2) — topologia de deploy, fora das quatro classes; a 6.2 pode trocar sem tocar código
Configuração candidata: SPA em CDN se o tráfego crescer · Reversível: sim
```

## Alternatives considered

- **A. Managed PaaS (Render)** — about the same price for the pilot, no server to patch, PITR
  built in. Rejected as the recommendation: more than double B at ~10 restaurants
  (R$261–405 × R$126), the SPA lands on another origin (CORS) or needs a proxy anyway, and the
  `order-hub` deploy knowledge does not carry over. It stays the choice if the owner prefers to
  pay to not operate a server.
- **C. Local install in the restaurant** — the only option where the server reaches the clock
  directly on the LAN, and with no monthly fee. Rejected: employees read their schedule from
  outside the restaurant, so the machine would need to be exposed to the internet anyway;
  backup, power, theft and the restaurant's internet become our availability; every update
  needs remote access into a machine that may be off; and each restaurant becomes a separate
  database to merge before Step 13 (overview §7 already records this tension).
- **Managed Postgres with the app on a VPS** (Neon Launch, DigitalOcean) — btree_gist works, but
  it adds a bill and a network hop for a database under 1 GB. Kept as the Step 13 growth path.
- **Do nothing** — rejected: Step 6 has no deploy target and Stage 6.2 cannot start.

## Consequences

- We operate the server: OS updates, firewall, TLS renewal (automatic with the proxy), disk.
  Stage 6.3 owns backup, healthcheck and runbook; the restore drill is not optional.
- Hetzner (Falkenstein, Nuremberg, Helsinki, Ashburn, Hillsboro, Singapore —
  docs.hetzner.com/cloud/general/locations) and DigitalOcean (docs.digitalocean.com/platform/regional-availability)
  have no South American location: higher latency from Brazil and an
  international transfer of personal data (LGPD art. 33). Hostinger BR avoids both at a
  promotional price that roughly doubles on renewal. The owner weighs this with the choice.
- Prices change: the table is dated and is re-read before Stage 6.2 buys anything.
- The pilot's clock model is not known: the overview says facial recognition; the iDClass API
  is the one cited above. Stage 7.1 confirms the model and whether RHiD exposes an API (no
  public RHiD API documentation was found on 2026-12-14). If neither works, the LAN collector
  becomes a deliverable of Step 7.
- When the owner accepts, status goes to `accepted` and the roadmap row of 6.1 to `done`.

## References

- Issue #305; ADR 4.4.0001 (btree_gist, Alternative B); overview §3 (ASSUM-1, ASSUM-5), §6, §7;
  `roadmap.md` §"Premissas adotadas no Roadmap" › "ROADMAP-3" and §"Tabela de Steps" (Step 6, Step 7, Step 13).
- `order-hub` (same owner): `backend/deploy/homolog/{docker-compose.yml,backup-db.sh,crontab.example}`,
  `backend/docs/runbooks/deploy-homolog.md`.
- Prices (read 2026-12-14): render.com/pricing; hetzner.com/cloud/regular-performance;
  digitalocean.com/pricing/droplets; hostinger.com/br/servidor-vps; supabase.com/pricing;
  neon.com/pricing; backblaze.com/cloud-storage/pricing; developers.cloudflare.com/r2/pricing;
  developers.cloudflare.com/pages/platform/limits. Exchange: Banco Central PTAX (olinda.bcb.gov.br),
  2026-12-11 close.
- Backups: render.com/docs/postgresql-backups ("Hobby: Past 3 days", "Pro or higher: Past 7
  days"); neon.com/docs/introduction/plans; docs.digitalocean.com … /restore-from-backups/.
- Extensions: postgresql.org/docs/16/btree-gist.html; render.com/docs/postgresql-extensions;
  neon.com/docs/extensions/pg-extensions; supabase.com/docs/guides/database/extensions;
  docs.digitalocean.com/products/databases/postgresql/details/supported-extensions/;
  fly.io/docs/mpg/extensions/ (enabled per database in the dashboard);
  docs.aws.amazon.com RDS "Appendix.PostgreSQL.CommonDBATasks.Extensions" (`rds.allowed_extensions`).
- Control iD: controlid.com.br/suporte/api_idclass_latest.html;
  controlid.com.br/docs/access-api-en/push-mode/introduction-to-push/ (access-control line only).
