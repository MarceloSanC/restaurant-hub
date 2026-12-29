---
title: ADR 13.5.0002 — The public sign-up hides which accounts exist, limits attempts and is off by default
description: Architecture Decision Record
when-use: Reference before changing the answer, the e-mails or the attempt limit of the public sign-up, adding a limit to another public route, or placing the API behind a proxy
keywords: [adr, billing, signup, enumeration, rate-limit, 429, proxy, origin, security, public-route]
status: accepted
created_at: 2026-12-28
updated_at: 2026-12-28
adr_id: 13.5.0002
decision: The sign-up does the same work and gives the same 202 whether or not the e-mail has an account, counts attempts per origin and per e-mail in Postgres and answers 429 above the limit, and its routes exist only when the server is configured to open them
context_stage: 13.5-self-signup
bounded_context: billing
---

# ADR 13.5.0002 — No enumeration, limited attempts, off by default

> Short ADR (Nygard form) for an N2 change of `docs/COMO-TRABALHAMOS.md` §1.

## Status

`accepted` — 2026-12-28 (Stage 13.5, issue #367). Closed by evidence and convention (records below).

## Context

- Issue #367: the answer does not reveal whether the e-mail has an account; attempts are limited per
  origin and per e-mail; when off, the route answers as if it did not exist.
- **No public route has a limit today.** The gap was left for Step 6 by Stage 2.5 (concept §13), so
  there is nothing to reuse.
- The API runs as one process today, and hosting is undecided
  ([ADR 6.1.0001](./6_1_0001-hosting-decision.md)): the shape of the proxy is unknown.

## Decision

1. **Same work, same answer.** Both paths look the account up with the same single query, store the
   sign-up and send one e-mail; only the text differs. A pending or deactivated account counts as
   taken ([ADR 0.0.0036](./0_0_0036-account-deactivation-is-a-flag-every-access-path-reads.md)), and
   the notice also tells its holder what to do. Free e-mail: the confirmation link. Taken e-mail: a notice that the
   account exists, with the login and reset pages. The answer is 202 with an empty body. A failure to
   send is absorbed and logged by type, without the address, as in the password reset.
2. **The confirmation has one error** for an unknown, expired or already used link, and for an e-mail
   that got an account in the meantime.
3. **The e-mail carries nothing typed by the requester.** Otherwise the route would deliver a
   stranger's text to any mailbox.
4. **Attempts are counted in Postgres**, per origin and per normalized e-mail, in a one-hour window.
   Defaults: 10 per origin, 3 per e-mail (settings). Checking and recording are one transaction
   under one lock, so a burst does not pass the limit. Attempts are deleted when they leave the
   window. Refused attempts are not counted.
5. **Above the limit: 429, with the same body for both limits**, and equal for free and taken e-mails.
6. **The origin is the peer address the server reports**, never a header read by the application. An
   IPv6 address counts by its /64 network. Without an address, all requests share one count.
7. **Off by default** (`SIGNUP_ENABLED`): the routes are not mounted, so the answer is the
   framework's own 404. Turning it on without `SIGNUP_TERMS_VERSION` stops the boot.
8. **The confirmation route has no limit**: its token has 256 random bits.

```
[decision:E] signup-enumeration — may the answer or its time differ when the e-mail has an account?
Escolha: same work, status and body in both cases · Alternativas: 409 for a taken e-mail; 202 with no e-mail sent to the existing account · Degrau (C): n/a
Base: OWASP ASVS 5.0.0, 6.3.8 (level 3) "Verify that valid users cannot be deduced from failed authentication challenges, such as by basing on error messages, HTTP response codes, or different response times. Registration and forgot password functionality must also have this protection." The OWASP Authentication Cheat Sheet, "Account creation", gives "A link to activate your account has been emailed to the address provided." as an example of a correct response, and leaves generic messages to the criticality of the application; the decision rests on the ASVS and on the issue
Verificado: parcial→corrigido — evidence-verifier, 2026-12-28: ASVS sustenta; the Cheat Sheet was cited as a rule and is now cited as an example
Configuração candidata: nenhuma · Reversível: sim
```

```
[decision:C] signup-limits — what is counted, where, and what does the refusal say?
Escolha: per origin and per e-mail, in Postgres, 429 · Alternativas: in-memory counter; limit only at the proxy; silent 202 above the e-mail limit · Degrau (C): 4
Base: OWASP ASVS 5.0.0, 2.4.1 (level 2) "Verify that anti-automation controls are in place to protect against excessive calls to application functions that could lead to data exfiltration, garbage-data creation, quota exhaustion, rate-limit breaches, denial-of-service, or overuse of costly resources." · RFC 6585 §4 "The 429 status code indicates that the user has sent too many requests in a given amount of time" · uvicorn@0.51.0 uvicorn/config.py: `os.environ.get("FORWARDED_ALLOW_IPS", "127.0.0.1")`. No source fixes the numbers: they are settings
Verificado: sustenta — evidence-verifier, 2026-12-28, the three sources
Configuração candidata: other limits per environment; the same counter on login and password reset · Reversível: sim
```

## Alternatives considered

- In-memory counter — rejected: it resets on every deploy and multiplies by the number of processes.
- Limit only at the reverse proxy — rejected as the only measure: there is no proxy yet, and it does
  not know the e-mail. It is still welcome in Stage 6.2.
- Reading `X-Forwarded-For` here — rejected: a client that writes the header would choose its origin.
- CAPTCHA — deferred: it is an external dependency, and the route is closed.

## Consequences

- **Behind a proxy, `FORWARDED_ALLOW_IPS` (or uvicorn's `--forwarded-allow-ips`) must name it**
  (Stage 6.2). Without it every visitor has the
  proxy's address and shares one count: the sign-up closes too early instead of opening.
- Whoever knows an address can spend its three attempts and delay that person's sign-up for an hour.
- A 429 on the e-mail limit shows that the address was used in a recent request, not that it has an
  account.
- Aliases of one mailbox (`name+x@`) count as different e-mails; the origin limit still holds.
- The other public routes (login, password reset) remain without a limit.

## References

- Issue #367; [ADR 13.5.0001](./13_5_0001-self-signup-is-a-pending-record-until-the-email-is-confirmed.md);
  [ADR 0.0.0030](./0_0_0030-app-env-defaults-to-production-and-refuses-the-console-sender.md).
- OWASP ASVS 5.0.0, <https://github.com/OWASP/ASVS/tree/v5.0.0/5.0/en>, chapters V2 and V6.
- OWASP Authentication Cheat Sheet,
  <https://cheatsheetseries.owasp.org/cheatsheets/Authentication_Cheat_Sheet.html>.
- RFC 6585, <https://www.rfc-editor.org/rfc/rfc6585.html>.

## Nota — a disponibilidade do cadastro é pública, e o login ganhou limite

**2026-12-29 — issue #425 ([ADR 0.0.0038](./0_0_0038-login-attempts-are-limited-per-origin-and-new-passwords-have-a-minimum-length.md)).**
`GET /signups/availability` existe também com o cadastro desligado, e diz isso; as duas rotas de
§Decision 7 continuam sem existir. O login e o pedido de redefinição têm limite desde então, o que
encerra a última linha de §Consequences, com o contador em memória, de janela de um minuto. Nota
*append-only*; o corpo acima não foi editado.
