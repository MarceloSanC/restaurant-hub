---
title: ADR 10.3.0001 — The PDV keys are stored encrypted with Fernet, under a server key named by id, and never leave the server
description: Architecture Decision Record
when-use: Reference before storing any other third-party credential, before rotating the encryption key, before changing the pos connection schema, or when configuring a deployment
keywords: [adr, pos, security, credential, encryption, fernet, key-rotation, cryptography, secret, tenant-isolation]
status: accepted
created_at: 2026-12-28
updated_at: 2026-12-28
adr_id: 10.3.0001
decision: 'Each restaurant has one encrypted record with its PDV keys, sealed with Fernet from the cryptography package under a server key that has an id; the id is stored beside the ciphertext, so old keys keep opening while a new one seals; without a server key nothing is saved; the API only tells that the keys exist and when they were saved.'
context_stage: 10.3-eyemobile-connection
bounded_context: pos
---

# ADR 10.3.0001 — How the PDV credential is stored

> Short ADR (Nygard form) for an N2 change of `docs/COMO-TRABALHAMOS.md` §1.

## Status

`accepted` — 2026-12-28 (Stage 10.3, issue #372). That the keys are encrypted, never returned and
refused without a server key is given by the issue; the mechanism is closed by evidence (record below).

## Context

- Eyemobile gives each client an access key and a secret key, sent as headers in every request. We must
  replay them, so a hash does not serve.
- With them one reads the restaurant's sales and its customers' data, and creates orders.
- Nothing installed encrypts: PyJWT signs, argon2-cffi hashes, and the standard library has no symmetric cipher.
- The JWT secret already reaches the server through the environment (`Settings`).

## Decision

1. **Fernet**, from the `cryptography` package, a new dependency. It is authenticated encryption with
   nothing to configure: the caller chooses no mode and no nonce.
2. **`POS_CREDENTIAL_KEYS`** lists `id:key` pairs separated by commas. The first one seals; all of them open. The id is
   stored in the row (`key_id`), so the row says which key opens it. To rotate: put the new pair first,
   have the rows with the old id saved again, then remove the old pair. The value is a `SecretStr`, read by the
   composition root and not by a `Settings` validator: a malformed one stops the server at start without
   printing it, and does not stop migrations or the backup
   ([ADR 0.0.0033](./0_0_0033-health-restricted-cors-and-restore-into-an-empty-database.md)).
3. **Without a key, saving is refused** (`503`, `credential_encryption_not_configured`) and nothing is written.
   The rest of the module works.
4. **The restaurant is inside the ciphertext.** Fernet has no associated data, so the sealed content
   carries `tenant_id`, checked on opening: a row copied to another restaurant does not open.
5. **One way in.** The keys enter by `PUT` and leave only in the header to Eyemobile. Reading
   the connection gives `connected` and `saved_at`. No DTO or value object shows them in `repr`, and an error
   says neither the value nor the cause.
6. **Only the owner** (`manage_pos_connection`, tenant-wide, ADR 10.3.0002) saves or removes them, and the platform
   admin while acting as owner.

```
[decision:E] pdv-credential-cipher — how are the keys encrypted at rest?
Escolha: Fernet with a key id per row · Alternativas: AES-GCM from the hazmat layer; pgcrypto; MultiFernet without id; a cloud KMS · Degrau (C): n/a
Base: OWASP Cryptographic Storage Cheat Sheet: "Where available, authenticated modes should always be used" and "Where possible, encryption keys should be stored in a separate location from encrypted data" · pyca/cryptography docs, Fernet: "Fernet guarantees that a message encrypted using it cannot be manipulated or read without the key" · PostgreSQL docs, pgcrypto, Security Limitations: "all the data and passwords move between pgcrypto and client applications in clear text" · cryptography@51.0.1 (uv.lock)
Verificado: sustenta (2026-12-28, evidence-verifier: the three sources, and Fernet 51.0.1 without associated data); completeness read by decision-reviewer
Configuração candidata: a cloud KMS holding the server key, when the hosting offers one · Reversível: sim (the owner saves the keys again)
```

## Alternatives considered

- **AES-GCM from `hazmat`** — rejected: it has associated data, which §4 replaces, and leaves the nonce to us. OWASP
  names GCM as first preference; Fernet is CBC with a separate HMAC, the arrangement it gives for when GCM is not used.
- **pgcrypto** — rejected: the server key would travel to the database, where a statement log can keep it.
- **`MultiFernet` alone** — rejected: it tries every key, and no query tells which rows still need the old one.
- **Plain text, protected by the database access** — rejected by the issue: every backup would carry the keys.
- **Environment variables per restaurant** — rejected: a new customer would need a deployment.
- Do nothing — rejected: there is no sync without the keys.

## Consequences

- Whoever has the database, or a backup, does not have the keys. Whoever has the running server does.
- OWASP advises against environment variables for keys. This follows the way the project already
  delivers the JWT secret; the hosting Stage can deliver both from a secret store without changing this.
- Losing the server key loses the credentials, not the sales: the owner saves them again. The key is
  not in the database backup, and must be kept elsewhere.
- Re-sealing is manual. With one pilot restaurant a command for it is not worth writing yet.

## References

- Issue #372; [ADR 10.3.0002](./10_3_0002-the-owner-connects-the-shop-and-the-manager-syncs.md).
- OWASP. **Cryptographic Storage Cheat Sheet**.
  https://cheatsheetseries.owasp.org/cheatsheets/Cryptographic_Storage_Cheat_Sheet.html. Accessed: 28 Dec. 2026.
- PYCA. **Fernet (symmetric encryption)**. https://cryptography.io/en/latest/fernet/. Accessed: 28 Dec. 2026.
- POSTGRESQL. **pgcrypto**, Security Limitations. https://www.postgresql.org/docs/current/pgcrypto.html.
