# Security (PLT-08)

Scope (Annex B-1): PLT-08 "MFA, encryption, backups, pen test". This page lists the controls in place with the
code that implements them, how data is encrypted at rest, the backup schedule and restore drill, the automated
security tests and their results, and a checklist for the external penetration tester.

## Controls in place

| Area | Control | Where |
|---|---|---|
| Sign-in | bcrypt password hashes; 5 failed attempts lock the email for 15 minutes (also for unknown emails, so lockout does not reveal which accounts exist) | `backend/app/core/security.py`, `backend/app/modules/auth/router.py` (`_check_lock`) |
| MFA | TOTP (authenticator app). Roles marked "Require MFA" must enrol when `MFA_ENFORCE=true`; secrets stored encrypted | `auth/router.py` (`/auth/mfa/*`), `auth/deps.py` (`current_user`) |
| Sessions | HS256 JWT bearer tokens, `ACCESS_TOKEN_HOURS` lifetime, token kind (`typ`) checked, `token_version` revokes every session on deactivate / role change / password reset | `core/security.py`, `auth/deps.py`, `admin/users.py` |
| Authorisation | Every `/api` route depends on `current_user` / `require(module, action)` (staff) or `portal_user` (customer); a fixed allow-list of public routes, enforced by a test that walks every route | `core/rbac.py`, `tests/test_security.py` |
| Data scope | Company and country scope on every list (`scope_filter`); reps see their own visits, engineers their own jobs, portal users only their customer's records | `core/rbac.py`, `field/common.py`, `service/common.py`, `portal/views.py` |
| Customer portal | Separate token kind (`typ: "portal"`), staff routes refuse customer accounts and portal routes refuse staff tokens; email domain re-checked on every request | `auth/deps.py` (`portal_user`, `_load`) |
| Startup guard | Outside `DEMO_LOGIN=true` the API refuses to start with an empty, default or short (< 32 chars) `JWT_SECRET`, or with `TEAMS_CLIENT_STATE` / `BLOOM_WEBHOOK_SECRET` unset, short (< 16 chars) or on the public development defaults, in every mode (mock included, because the webhook routes are public). With `DEMO_LOGIN=true` it starts but logs a warning for each dev webhook secret. The Bloom and Teams webhooks also refuse the dev secrets themselves unless `DEMO_LOGIN=true`, so a staging host with demo login off never accepts forged events | `backend/app/core/startup_checks.py` (called from `app/main.py` lifespan) |
| Transport | TLS terminated by the host (Emergent / Vercel). HSTS header on every API response | `core/headers.py` |
| Headers | `Strict-Transport-Security`, `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy`, `Cache-Control: no-store` | `core/headers.py` |
| CORS | Explicit origins (`CORS_ORIGINS`), no credentials (bearer tokens only) | `app/main.py` |
| Uploads | Type allow-list per use, magic-byte check for images, 15 MB cap (50 MB audio) read without loading oversized bodies, stored in GridFS, download needs module access to the owning record | `core/files.py`, `modules/files/router.py` |
| Webhooks | Microsoft Graph: `clientState` shared secret; Bloom: HMAC-SHA256 signature; public website form: rate limit per IP and email | `support/router.py`, `marketing/sync.py`, `public/router.py` |
| Audit | Every write and sign-in (ok and failed) in `audit_log` with actor, before/after | `core/audit.py` |
| Exports | Spreadsheet formula injection guard | `core/export.py` |
| AI | Prompt-injection signals escalate to a person; sensitive values redacted before any provider call (AI-11) | `ai/safety.py`, `ai/llm.py`, `docs/ai-data-protection.md` |
| Money | Idempotency keys on replays, single conditional updates for money-moving state changes | `core/idempotency.py`, module code |

## Encryption at rest

- **Database storage:** production MongoDB runs on managed storage (Emergent-managed MongoDB or MongoDB Atlas). Atlas
  encrypts every cluster's storage volumes at rest (AES-256) by default, and backups/snapshots are encrypted as well.
  For Emergent-managed MongoDB, confirm with Emergent that the volume is encrypted at rest (client/Bloom action,
  listed below). Local development MongoDB is not encrypted and holds synthetic data only.
- **Application-level field encryption:** the most sensitive fields are encrypted by the app before they reach the
  database (Fernet, AES-128-CBC + HMAC-SHA256), so they stay unreadable in the database, in backups and to anyone with
  database access but no key: MFA secrets (`users.mfa_secret_enc`), employee government ids (`employees.gov_ids_enc`)
  and bank details (`employees.bank_enc`). Code: `backend/app/core/security.py` (`encrypt`/`decrypt`),
  `backend/app/modules/hr/common.py` (`encrypt_fields`, masked by default when shown).
- **Key:** `FIELD_ENCRYPTION_KEY` (Fernet key), or derived from `JWT_SECRET` when unset. In production set it
  explicitly, keep it in Bloom's password vault, separate from backups. A restore without the same key loses those
  fields. Never rotate `JWT_SECRET` while `FIELD_ENCRYPTION_KEY` is unset (the derived key would change).
- **Backups:** archives hold the encrypted fields as ciphertext; store archives on encrypted storage (Atlas backups or
  an encrypted bucket).

## Backups and restore

- `backend/scripts/backup.sh [dir] [retention_days]`: `mongodump --uri "$MONGO_URL" --db "$DB_NAME" --gzip
  --archive=<dir>/jb-<UTC timestamp>.archive.gz`, writes to a `.partial` file first, fails non-zero on any error or an
  empty archive, then deletes its own archives older than the retention (default 14 days, `BACKUP_RETENTION_DAYS`).
- `backend/scripts/restore.sh <archive> <target_db> [--force]`: restores into any database name (namespaces are
  remapped); refuses the live `$DB_NAME` unless `--force` (which drops existing collections first).
- `backend/scripts/verify_restore.py <source_db> <target_db> [--drop-target]`: compares document counts per
  collection, exits non-zero on any difference, can drop the scratch database afterwards.
- **Schedule:** daily backup at 02:00 Asia/Manila, 14 days kept on the host plus a weekly copy kept off the host for
  12 weeks. On Atlas, use its continuous cloud backup (point-in-time) as the primary and `backup.sh` as the portable
  copy. Restore drill monthly during the parallel run and before go-live (runbook section 5).

**Restore drill, 2026-12-05 (dev database, local MongoDB 8.3):**

| Step | Result |
|---|---|
| `backup.sh` | 23 MB archive of 521,006 documents in 126 collections, 3.7 s |
| `restore.sh <archive> jb_elite` (no `--force`) | Refused, exit 4 |
| `restore.sh <archive> jb_elite_restore_drill` | Restored in 51 s |
| `verify_restore.py jb_elite jb_elite_restore_drill` | 118 collections identical; 8 differed only by rows other test runs wrote to the live dev DB after the dump (source newer by 1 to 63 rows: audit_log, visits, files, job_runs, ...), none fewer, so nothing was lost |
| Indexes | 321 in source, 321 restored |
| Encrypted fields | MFA secrets present as ciphertext in the restored copy (readable only with the same `FIELD_ENCRYPTION_KEY`) |
| Clean-up | Scratch database dropped, archive deleted |
| Failure path | A mongodump error exits 1 and leaves no archive. Against an unreachable host mongodump kept retrying for minutes, so schedule it under a time limit (`timeout 30m backup.sh ...`) and alert on any non-zero exit |

Run the staging drill on a quiet database (or right after the backup) so the count check is exact.

## Automated security tests

`tests/test_security.py` (runs with the API suite):

| Test | Checks |
|---|---|
| Route inventory | Walks every route of `create_app()` in-process: each `/api` route has a staff or portal auth dependency, or is on the documented public allow-list (health, sign-in and MFA step, demo sign-in (off in production), branding, Teams and Bloom webhooks, portal access request / invite / login, website inquiry). Stale allow-list entries fail too |
| Headers | Security headers on a success and on a 401; CORS never allows credentials |
| Lockout | 5 wrong passwords lock the account; the right password is refused while locked; unknown emails behave the same |
| Uploads | Executable, HTML and a fake PNG are refused (415); a 16 MB upload is refused (413) |
| Token kinds | Staff token refused on portal routes, portal token refused on staff routes, forged and `alg: none` tokens refused |
| IDOR | A rep cannot open another rep's visit; an engineer cannot open another engineer's work order; a portal user cannot open another customer's order (and lists only show their own) |
| Startup guard | Weak `JWT_SECRET` blocks start outside demo mode; live Teams / Bloom need their own webhook secrets; demo/dev unaffected |

**Results (2026-12-05):** all 9 security tests pass; full API suite 497 passed. The route inventory found 494 routes;
15 are public, all expected (webhooks prove themselves with a shared secret or HMAC). No IDOR, token-kind or header
gap was found. Holes found and fixed in this pass:

- The app started in production mode on the development `JWT_SECRET` default (and so also the derived field
  encryption key), and the Teams/Bloom webhooks accepted their public development secrets in live mode. Fixed with
  the startup guard (`core/startup_checks.py`) and regression tests.
- Uploads were read into memory in full before the size check. Now read at most one byte past the limit
  (`core/files.py`).
- Noted, not changed: PDFs are not checked for the `%PDF` signature (only images are); lockout is per email, so an
  attacker can lock a known account for 15 minutes (standard trade-off; monitor `auth.login_failed` in the audit log).

## Penetration test checklist (for the external tester)

Target: staging (`DEMO_LOGIN=false`, `MFA_ENFORCE=true`, real secrets). Accounts: one per role plus two portal users
of different customers, provided by Bloom. Out of scope: Emergent/Vercel infrastructure, Microsoft 365 and Anthropic
services, denial-of-service load. Based on OWASP ASVS 4.0 Level 2:

- **V2 Authentication:** password policy and reset flow, lockout and its bypass (case, whitespace, unicode emails),
  MFA enrolment and bypass (skipping `/auth/mfa/verify`, reusing `mfa_token`, TOTP replay), portal invite and
  set-password tokens (single use, expiry).
- **V3 Session management:** JWT tampering (alg, kid, signature), expiry, revocation after deactivate / role change /
  password reset, token in URL (`?token=` on file and export downloads: check logs and Referer leakage).
- **V4 Access control:** horizontal (other rep, engineer, company, country, customer) and vertical (staff role to
  admin, portal user to staff) on every module; object ids in URLs (visits, work orders, tickets, orders, invoices,
  files, exports); approval self-approval; portal section visibility.
- **V5 Validation and encoding:** NoSQL injection in filters and search (`$` operators in JSON bodies and query
  strings), regex DoS in search, XSS in stored text rendered by the web app and in emails, CSV/formula injection in
  exports, prompt injection through emails, Teams messages and portal text.
- **V8 Data protection:** sensitive data in responses (masked HR fields, password hashes, MFA secrets), caching
  headers, data in logs and audit rows, AI prompts (redaction).
- **V9 Communications:** TLS configuration and HSTS on the app, API and website domains.
- **V10/V12 Files and resources:** upload type and size bypass, polyglot files, path traversal in names, GridFS
  download authorisation, SSRF through any URL field (machine data, courier tracking).
- **V13 API and web services:** CORS, method override, mass assignment on PATCH/PUT bodies, rate limits on sign-in,
  public inquiry and webhooks, webhook signature bypass and replay (Graph `clientState`, Bloom HMAC).
- **V14 Configuration:** security headers, verbose errors and stack traces, debug or demo endpoints enabled
  (`/auth/demo-*`, mock simulators), dependency vulnerabilities (`pip-audit`, `yarn audit`).
- **Mobile (MASVS L1):** token storage on device, offline queue contents, certificate handling, deep links.

Report findings with ASVS reference, severity (CVSS), steps and evidence. Bloom fixes and adds a regression test to
`tests/test_security.py` for each.

## Open items

| Item | Owner |
|---|---|
| Confirm Emergent-managed MongoDB encryption at rest and its backup feature, or move production to Atlas | Bloom with Emergent / client |
| Schedule `backup.sh` daily on the host (or Atlas backup) and the off-host weekly copy | Bloom |
| Set production secrets: `JWT_SECRET` (32+ chars), `FIELD_ENCRYPTION_KEY`, `TEAMS_CLIENT_STATE`, `BLOOM_WEBHOOK_SECRET`; keep them in the password vault | Bloom |
| Engage the external penetration tester on staging (client to pick or approve the firm) | Client |
| Run the restore drill on staging before go-live | Bloom |
