---
title: Runbook — Operate the pilot
description: Step-by-step procedure to start, check, back up, restore and update the Restaurant Hub API
when-use: Before the first deploy, to configure the environment; on every release; when the API or the database is down; for the periodic restore drill
keywords: [runbook, operation, health, backup, restore, postgres, deploy, cors, pilot]
status: draft
created_at: 2026-12-28
updated_at: 2026-12-28
runbook_id: operate-pilot
triggers:
  - First deploy or change of an environment variable
  - New release
  - The uptime monitor reports `/health` down
  - Data loss, or the periodic restore drill
estimated_duration: ~20min
---

# Runbook — Operate the pilot

> Runbooks are written and consumed in **English**. They describe operational procedures executed by humans or agents.

## Purpose

Keep the pilot running and recoverable: how to configure and start the API, know that it is healthy, take a backup, prove that it restores, and update the version. `status: draft` because the hosting provider is not chosen (Stage 6.1): the steps marked **[pending hosting]** have no command yet.

## Triggers

When to execute this runbook:
- First deploy, or a change in an environment variable → Step 1
- The monitor reports `/health` down → Step 2
- Before every release with a migration, and on schedule → Step 3
- Periodic drill, or real data loss → Step 4
- New release → Step 5

## Prerequisites

- [ ] A checkout of `backend/` with the environment installed (`make setup`)
- [ ] The Docker CLI, or `pg_dump`/`pg_restore` 16 in the `PATH` (then add `--native` to the commands)
- [ ] `DATABASE_URL` of the target environment **in the environment of the shell**, never typed as an argument; it wins over the `.env`
- [ ] The database reachable from the machine that runs the command. If it runs in a compose without a published port, publish it on `127.0.0.1` only and use `localhost` in `DATABASE_URL`

## Procedure

### Step 1 — Configure and start

| Variable | Value in production | If it is wrong |
|---|---|---|
| `APP_ENV` | `production` | the default is already `production` |
| `DATABASE_URL` | `postgresql+psycopg://…` | `/health` answers 503 |
| `JWT_SECRET_KEY` | a generated secret (see `.env.example`) | **nothing stops the boot today**: the default is public, check it by hand |
| `CORS_ALLOWED_ORIGINS` | the https origin of the SPA; empty if the SPA is on the API origin | wildcard or http: the boot refuses. Wrong origin: the browser blocks the SPA |
| `APP_BASE_URL` | the https URL of the SPA | http: the boot refuses. Wrong host: invitation links lead nowhere |
| `FORWARDED_ALLOW_IPS` | the address of the proxy in front of the API (read by uvicorn) | the request limits of the routes without login count every customer and every courier as one (ADRs 11.4.0001 and 12.4.0001), and anyone can lock the login of an account by its e-mail (ADR 0.0.0038) |
| `DEBUG` | `false` | the error page exposes internals |
| `POS_CREDENTIAL_KEYS` | `id:key`, generated as in `.env.example`; keep it **outside** the database backup (ADR 10.3.0001) | empty: the owner cannot save the PDV keys (503). Malformed: the boot refuses. Lost: the owner saves the keys again |

The production image still refuses to boot until the real `EmailSender` is wired (Stage 6.2, ADR 0.0.0030).

**[pending hosting]** where the variables are stored and how the process starts.

**If it fails:** the refusal message lists every variable to fix.

### Step 2 — Check the health

```bash
curl -i https://<api-host>/health
```

**Expected output:** `200` and `{"status":"ok"}`.

**If it fails:**
- `503` and `{"status":"unavailable"}`: the process is up, the database is not. The cause is in the API log, in the line `healthcheck: banco inacessível`. Do not restart the API: it reconnects by itself.
- No answer: the process or the network is down.

Point the uptime monitor at this URL with the `GET` method (`HEAD` is not served) and a timeout of 5 s or more. The route is at the root, outside `/api`: a reverse proxy that forwards only `/api` must forward it too. Do not use it as a liveness probe that restarts the container: a database outage would become a restart loop.

**[pending hosting]** the monitor and who it alerts.

### Step 3 — Take a backup

```bash
uv run python scripts/postgres_backup.py backup --output-dir backups
```

**Expected output:**
```
Backup de <host>:<port>/<database> em backups/<database>-<UTC timestamp>.dump (<n> bytes).
```

The file is only given the `.dump` name after `pg_restore` has read all of it. It holds personal data and password hashes: keep it encrypted and private, never in the repository or in a chat.

**If it fails:** the message of `pg_dump` is above the last line; no file is left behind.

**[pending hosting]** the daily schedule, the copy outside the provider of the database, and the retention.

### Step 4 — Restore

The restore only writes into an empty database and creates it when it is missing. It cannot overwrite data.

```bash
uv run python scripts/postgres_backup.py restore backups/<file>.dump --database restaurant_hub_restored
```

**Expected output:**
```
backups/<file>.dump restaurado em <host>:<port>/restaurant_hub_restored.
```

**In a drill:** run the Verification section against the restored database, drop it, and record the date and the time it took in the table at the end of this file.

**In a real loss:**
1. Stop the API, so that nobody writes into the damaged database.
2. If the damaged database still answers, take a backup of it first (Step 3).
3. Restore under a new name, as above. On a new server whose `DATABASE_URL` already names the empty target, add `--confirm-current-database`.
4. Run the Verification section.
5. Point `DATABASE_URL` at the restored database, apply the migrations if the release is newer than the backup (Step 5), run Step 6, and start the API. The backup brings back customer data that had already been erased.
6. Keep the damaged database until the restaurant has confirmed its data.

**If it fails:** the restore is a single transaction, so the target stays empty and the command can be repeated.

### Step 5 — Update the version

1. Take a backup (Step 3).
2. Apply the migrations with the new version's checkout: `make migrate`.
3. Deploy the new image. **[pending hosting]** the command. The runtime image has no `migrations/` folder, so today the migration runs from a checkout (Stage 6.2 decides).
4. Check the health (Step 2).

### Step 6 — Erase expired delivery customer data

Run it at least once a week, and always after a restore. It erases the name, phone, address and note of deliveries typed more than 90 days ago, for every restaurant ([ADR 12.1.0002](../adr/12_1_0002-customer-data-is-kept-for-90-days-and-never-logged.md)). It cannot be undone; the delivery itself stays.

```bash
uv run python scripts/erase_delivery_customer_data.py
```

**Expected output:**
```
Dado de cliente apagado em <n> entrega(s).
```

**If it fails:** nothing was erased, and the command can be repeated.

**[pending hosting]** the schedule. Backups taken before the erasure still hold the data, and their retention is not decided (Step 3).

### Step 7 — Sync the sales and the time clocks

Run each command once a day, after the restaurants close (for example at 06:00). They cover every restaurant ([ADR 10.4.0001](../adr/10_4_0001-scheduled-syncs-reread-the-last-closed-week-and-never-replace-a-file-day.md)). They run from the runtime image, with the same environment variables as the API.

```bash
python -m restaurant_hub.cli sync-sales
python -m restaurant_hub.cli sync-timeclock
```

**Expected output:** one line per linked unit or configured clock, and a summary. Exit code 0.
```
ok restaurante <id>, unidade <id>: 7 dia(s) gravado(s), 0 mantido(s) do arquivo
Resumo: 1 ok, 0 com falha.
```

**If it fails:** exit code 1 means that at least one unit or clock failed, and the others were synced; the `FALHA` lines say which and why. Exit code 2 means that nothing ran. Repeating is always safe. After more than seven days without `sync-sales`, sync the older days on the screen; `sync-timeclock` recovers by itself.

**[pending hosting]** the schedule and the alert on a non-zero exit code.

### Step 8 — Send the table orders to the PDV

Only after Stage 10.6 checked the list of [`daily-sales.md`](../domain/pos/daily-sales.md) §9 with a real key. Set `POS_ORDER_SENDING_ENABLED=true` for the API **and** for the command, and run it every minute ([ADR 11.5.0001](../adr/11_5_0001-table-orders-reach-the-pdv-through-a-stored-submission.md)):

```bash
python -m restaurant_hub.cli send-table-orders
```

**Expected output:** one line per unit with an order due, and a summary. Exit code 0, also when the PDV is down: the order waits, and the team sees it in the till list.
```
ok restaurante <id>, unidade <id>: 2 pedido(s) no caixa, 0 esperando, 0 para a equipe ver
Resumo: 1 ok, 0 com falha.
```

**If it fails:** the exit codes are those of Step 7. Two runs at the same time do not send an order twice. **To stop sending**, set the variable to `false` in both: new orders stop going, and the ones waiting are shown to the team.

**[pending hosting]** the schedule.

## Verification

After a restore, compare with what is known of the restaurant:

```sql
SELECT version_num FROM alembic_version;
SELECT count(*) FROM restaurants;
SELECT count(*) FROM employees;
SELECT max(occurred_at) FROM schedule_changes;
```

Expected:
- the revision is the one of the release that took the backup
- the counts are plausible, and the last change is close to the time of the backup

## Rollback

- **Release without a migration:** deploy the previous image.
- **Release with a migration:** deploy the previous image only if the migration is compatible with it; otherwise restore the backup of Step 5 as in a real loss, which discards what was written since.
- **Restore:** point `DATABASE_URL` back at the previous database.

## Troubleshooting

| Symptom | Likely cause | Resolution |
|---|---|---|
| Boot stops with `a app recusa subir com configuração de desenvolvimento` | `CORS_ALLOWED_ORIGINS` or `APP_BASE_URL` missing or without https | Step 1 |
| The SPA shows a network error and the API log shows `OPTIONS … 400` | the SPA origin is not in `CORS_ALLOWED_ORIGINS` | Step 1 |
| `não está vazio` on restore | the target already has tables | choose another name |
| `server version mismatch` | the server is newer than PostgreSQL 16 | update the image in `docker-compose.yml` and in the script together |
| `Parâmetros da DATABASE_URL sem suporte` | the URL uses an option the script does not forward | use `sslmode`, or extend `QUERY_VARIABLES` in the script |

## Restore drills

| Date | Backup | Duration | Result |
|---|---|---|---|
| — | — | — | none yet: the first one is a condition to close Stage 6.3 |

## Related

- ADRs: [0.0.0033](../adr/0_0_0033-health-restricted-cors-and-restore-into-an-empty-database.md), [0.0.0030](../adr/0_0_0030-app-env-defaults-to-production-and-refuses-the-console-sender.md)
- Other runbooks: [validate-ci-gate](./validate-ci-gate.md)
- Code: `scripts/postgres_backup.py`, `src/restaurant_hub/shared/infrastructure/http/health.py`, `src/restaurant_hub/shared/infrastructure/config/deployment_guard.py`
