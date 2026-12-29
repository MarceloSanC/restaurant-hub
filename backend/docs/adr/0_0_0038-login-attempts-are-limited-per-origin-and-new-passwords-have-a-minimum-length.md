---
title: ADR 0.0.0038 — Login attempts are limited per origin, never per e-mail alone, and new passwords have a minimum length
description: Architecture Decision Record
when-use: Reference before changing the attempt limit of the login or of the password reset, the rule for new passwords, or before placing the API behind a proxy
keywords: [adr, identity, billing, login, password, password-reset, rate-limit, 429, lockout, enumeration, brute-force, security, signup]
status: accepted
created_at: 2026-12-29
updated_at: 2026-12-29
adr_id: 0.0.0038
decision: The login and the password reset count attempts per network origin and per origin plus e-mail before looking the account up, and every password that is created or changed has 12 to 128 characters of any kind
context_stage: issue-425-identity-hardening
bounded_context: transversal
---

# ADR 0.0.0038 — Limited login attempts and a minimum for new passwords

> Short ADR (Nygard form) for an N2 change of `docs/COMO-TRABALHAMOS.md` §1.

## Status

`accepted` — 2026-12-29 (issue #425). Closed by evidence and convention (records below).

## Context

- The login and the password reset had no attempt limit
  ([ADR 13.5.0002](./13_5_0002-public-signup-hides-accounts-and-limits-attempts.md) §Consequences).
- The server accepted any password, the empty one included. The screen already asks for 12 to 128
  characters (frontend ADR 0.0.0002); another client was not held to it.
- Issue #425: the limit must not reveal whether an account exists, nor let someone lock another
  person's account by knowing the e-mail.
- `RequestLimiter` and `network_origin` exist in `shared`
  ([ADR 11.4.0001](./11_4_0001-the-table-code-names-the-restaurant-and-opens-only-the-current-service.md) §6):
  one-minute windows in the memory of the process.

## Decision

1. **Two counts, both before the account is looked up:** the network origin, and the origin together
   with the normalized e-mail. The e-mail is never counted alone. Defaults per minute (settings):
   login 60 and 10; password reset 20 and 2. The login and the reset count apart. Every attempt
   counts, the successful one too.
2. **Above the limit: 429 with `Retry-After`** and one message for both counts, equal with and without
   an account. The password is not checked, so a correct one gets the same answer.
3. **A new password has 12 to 128 characters**, counted as code points, with no composition rule. It is
   kept as typed. A byte the database or UTF-8 refuses is an invalid character.
4. **The rule is a type, `NewPassword`**, in the two commands that write a password: the account
   created by someone else and the setup link, which is the path of the invitation, the reset, the
   employee login, the provisioned restaurant and the public sign-up. The login takes free text: who
   has an account keeps the password they have.
5. **A refused password is 422 before the setup token is read**: it neither spends the token nor tells
   whether it is valid.
6. **`GET /signups/availability` is public and always mounted**: `{is_open, terms_version}`, both read
   from the settings. Closed, `terms_version` is `null`. `POST /signups` still does not exist when the
   sign-up is off (ADR 13.5.0002 §7); the screen now learns it before the form is sent.
7. **Text the database cannot store is 422 or an unknown value, never 500.** An e-mail or a name with a
   NUL byte or a lone surrogate, and an e-mail above 254 characters, are refused; a token with one is an
   unknown token. An e2e test sweeps every text field of the identity and sign-up routes.
8. **Redeeming a link, refreshing and logging out stay without a limit**: their tokens have 256 random
   bits, as in ADR 13.5.0002 §8.

```
[decision:E] login-attempts-per-origin — what is counted, so that no one can lock another's account?
Escolha: the origin, and the origin with the e-mail · Alternativas: the e-mail alone; the origin alone; an increasing wait per account · Degrau (C): n/a
Base: OWASP ASVS 5.0.0, 6.1.1 (level 1) "Verify that application documentation defines how controls such as rate limiting, anti-automation, and adaptive response, are used to defend against attacks such as credential stuffing and password brute force. The documentation must make clear how these controls are configured and prevent malicious account lockout." · OWASP Authentication Cheat Sheet, "Account Lockout": "When designing an account lockout system, care must be taken to prevent it from being used to cause a denial of service by locking out other users' accounts." · No source fixes the numbers: they are premises, not measurements, and are settings
Verificado: sustenta — evidence-verifier, 2026-12-29; only the ASVS speaks of documentation, the Cheat Sheet speaks of the design of the lockout
Configuração candidata: other limits per environment · Reversível: sim
```

```
[decision:E] login-limit-hides-accounts — may the limit differ when the account exists?
Escolha: count before the lookup, same 429 · Alternativas: count only failures of existing accounts · Degrau (C): n/a
Base: OWASP ASVS 5.0.0, 6.3.8 (level 3) "Verify that valid users cannot be deduced from failed authentication challenges, such as by basing on error messages, HTTP response codes, or different response times. Registration and forgot password functionality must also have this protection."
Verificado: sustenta — evidence-verifier, 2026-12-29
Configuração candidata: nenhuma · Reversível: sim
```

```
[decision:C] password-minimum — 8, 12 or 15 characters?
Escolha: 12, with a maximum of 128 · Alternativas: 8; 15 · Degrau (C): 1 (frontend ADR 0.0.0002)
Base: the sources disagree. OWASP ASVS 5.0.0, 6.2.1 (level 1) "Verify that user set passwords are at least 8 characters in length although a minimum of 15 characters is strongly recommended." · NIST SP 800-63B-4 §3.1.1.2 "Verifiers and CSPs SHALL require passwords that are used as a single-factor authentication mechanism to be a minimum of 15 characters in length." · Maximum: ASVS 5.0.0, 6.2.9 (level 2) "Verify that passwords of at least 64 characters are permitted."
Verificado: sustenta — evidence-verifier, 2026-12-29; the ASVS does not tell apart a password used with a second factor, and 128 is an inference from "at least 64"
Configuração candidata: 15, in `NewPassword` and in the screen together · Reversível: sim
```

```
[decision:E] password-composition — must a password mix kinds of character?
Escolha: no rule, kept exactly as typed · Alternativas: upper case, digit and symbol; Unicode normalization · Degrau (C): n/a
Base: OWASP ASVS 5.0.0, 6.2.5 (level 1) "Verify that passwords of any composition can be used, without rules limiting the type of characters permitted. There must be no requirement for a minimum number of upper or lower case characters, numbers, or special characters." · 6.2.8 (level 1) "Verify that the application verifies the user's password exactly as received from the user, without any modifications such as truncation or case transformation." · NIST SP 800-63B-4 §3.1.1.2 "Each Unicode code point SHALL be counted as a single character when evaluating password length." The same section says that a verifier that accepts Unicode "SHOULD" normalize it to NFC before hashing; the ASVS rule above was preferred, because the passwords already stored were not normalized
Verificado: parcial→corrigido — evidence-verifier, 2026-12-29: the normalization that NIST recommends was missing, and is now stated
Configuração candidata: nenhuma · Reversível: sim
```

## Alternatives considered

- Counting the e-mail alone — rejected: whoever knows it locks the account from anywhere, which the
  issue forbids. NIST SP 800-63B-4 §3.2.2 asks for a cap of 100 consecutive failures for each
  authenticator of an account, which then is disabled; it is not met, on purpose.
- The Postgres counter of ADR 13.5.0002 — rejected for the login: a write for every attempt. A
  restart that clears a one-minute count changes little. For the reset, which already writes and sends,
  it is the way to a longer window, and stays open (Consequences).
- The rule in the Pydantic schema — rejected: its 422 has a constant body and could not say what is
  wrong, and a command line would skip it.
- `PasswordHasher` taking `NewPassword` — rejected: the type of the command already covers both writers.

## Consequences

- **Declared limit:** guessing one account from many origins is not stopped, only slowed per origin.
- **Declared limit:** on the same network, one device can hold the login of a colleague, or of the
  whole network, for as long as it keeps trying. That includes a customer on the restaurant's Wi-Fi.
  Who is already logged in is not affected (the refresh has no limit), nor is another network.
- **Declared limit:** the reset can still send up to 120 e-mails an hour to one mailbox from one
  origin, against 3 an hour in the sign-up. A one-hour window per mailbox needs the Postgres counter.
- **Declared limit:** the time of the reset still differs when the account exists, because only then it
  writes and sends (Stage 2.5). The limit slows the probing to 20 e-mails a minute per origin.
- **Behind a proxy, `FORWARDED_ALLOW_IPS` must name it** (Stage 6.2). Without it everyone shares one
  origin, and the count per e-mail becomes the lockout this ADR avoids. Nothing stops the boot; each
  429 is a warning in the log.
- With more than one process, each one counts its own and the limit multiplies (ADR 11.4.0001).
- **Declared gap:** ASVS 5.0.0, 6.2.4 (level 1) asks to refuse the 3000 most common passwords that fit
  the minimum. `123456789012` passes today.
- The screen counts UTF-16 units and the server counts code points: a password of emojis may pass one
  and not the other.

## References

- Issue #425; [ADR 2.4.0004](./2_4_0004-security-adapter-parameters.md);
  [ADR 2.5.0002](./2_5_0002-dedicated-single-use-setup-token.md).
- Frontend ADR 0.0.0002, `frontend/docs/adr/0_0_0002-typescript-strict-and-forms.md`.
- OWASP ASVS 5.0.0, chapter V6,
  <https://github.com/OWASP/ASVS/blob/v5.0.0/5.0/en/0x15-V6-Authentication.md>.
- OWASP Authentication Cheat Sheet,
  <https://cheatsheetseries.owasp.org/cheatsheets/Authentication_Cheat_Sheet.html>.
- NIST SP 800-63B-4, <https://pages.nist.gov/800-63-4/sp800-63b.html>.
