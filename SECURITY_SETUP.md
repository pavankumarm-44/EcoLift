# v1.0 security update

Migration `009_final_refinement` adds material snapshots, scoped portal revisions, milestone notices, admin notification scope and hashed cash handover challenges. Department read guards now restrict admin sections, export and booking details; viewer has no assigned department. Cash OTPs expire in five minutes; retention cleanup removes expired challenges after one day. Nine migrations and eight opt-in PostgreSQL tests in v1.0. See V1_ACCEPTANCE.md; old broad-read and eight-migration statements below are historical. No production security audit or live backup/restore performed.

---

# EcoLift v0.8 — security, sustainability and production acceptance

## Baseline and deployment

Latest GitHub commit observed before the build: `1fcb9cd5afaec7aa0e640387b33c5b171a86f3d2` (v0.6.0). The v0.6 core source hashes were compared with that commit. The supplied v0.7.0 full ZIP (not yet observed in GitHub) is the direct baseline for this release. This ZIP includes the full v0.7 logistics implementation and migrations 001 through 008. No Git push, database write, deployment or provider action was performed during the build. If local changes exist, preserve them and reconcile them before replacement.

Create a Neon staging branch or dedicated test database first; take an encrypted backup or snapshot. Retain `.git`, `.env`, and private local data; never commit secrets or backups. Render uses the existing configuration, including `DATABASE_URL` and a persistent random `SECRET_KEY` of at least 32 characters. Keep `SESSION_COOKIE_SECURE=true` on HTTPS. The migration is additive, versioned and serialized by PostgreSQL advisory lock. `/health` and `/health/db` should return `0.8.0`; the database check requires migration `008_sustainability_security`. If deploying directly from v0.6, both 007 and 008 apply automatically. Do not manually edit migration markers. Pause booking/dispatch/financial updates before a rollback; old code ignores new operational and security rules. A database restore can lose post-backup records and must be a reviewed recovery decision.

## Sustainability setup

1. Owner or operations admin: Dashboard → Sustainability & recycling. Add real, authorized recycling partners and facility information; do not represent the partner as verified unless you actually checked its documentation.
2. Complete a pickup through the worker workflow, including measured weight and photo/handover evidence. Select a date range that includes its pickup date.
3. Record actual material splits with a genuine facility receipt or handover reference and destination. Recycled/reused/composted outcomes require an active partner. The total active material allocations cannot exceed the measured weight; estimated booking quantities never count as diverted.
4. Owner can void an incorrect material entry with a reason and record a replacement; audit and original ledger entry are retained. The aggregate and customer points are recalculated from current non-voided entries.
5. Optional owner-configured environmental factor: record a documented avoided-emissions estimate in kg CO2e per kg of a specific material and destination. Record source, geography, baseline, method and date in the source field. No default factors are supplied; do not claim offsets or certified impacts. Factor values are snapshotted per movement; historical entries are not changed by editing current factors. Carbon estimates apply only to covered material weight. Collection totals and diversion percentages are based on measured collections; no measurements = no percentage. Report CSV contains active material records for the selected pickup-date period; it does not represent all financial transactions.
6. Customer dashboard → My recycling impact. One non-monetary point per whole kilogram recorded as diverted. Starter (0–24), Advocate (25–99), Champion (100+). No vouchers, redeemable credits, cash or implied discounts.

## Account protections

* Existing CSRF checks, role and ownership rules, password hashing, secure cookies, single-use email links, versioned sessions and upload normalization remain. Owner can create/revoke scoped admin accounts; deactivation or role change revokes old sessions. Prior broad administrative read access in some v0.3 screens is retained; review staff access before production.
* Login: persistent keyed hashes of submitted account identifier and connection IP. Per account, at most 10 attempts in a fixed 15-minute window; per connection IP, at most 120 requests per 15 minutes. A successful login clears its account counter; an expired window resets automatically. This is a bounded temporary lockout, not permanent account disablement. On proxy hosting, connection IP may be shared; do not trust spoofable forwarded headers. Monitor false lockouts before deployment. Recovery email flow works for active accounts including administrators, but requires configured and verified email delivery. Email verification remains optional to avoid locking out existing users. Require verified identities operationally before granting production roles.
* Emergency owner recovery if email is unavailable: on a trusted private machine or authorized private service shell with the same DB settings, run `flask --app app recover-owner` and enter the existing owner email and new password at the hidden prompt. This is an intentional local operator action, not a public HTTP route; it revokes old sessions/account tokens and creates a numeric-ID audit record. Never use shared shell transcripts or place passwords on command lines. Confirm recovery works on staging. The original bootstrap password is not used to overwrite existing accounts.
* Public terms/privacy pages are prototype drafts, not legal certification. Set operator identity, support contact, applicable service rules, local obligations, privacy legal bases, processor details and actual retention periods before public commercial use. Obtain appropriate user consent and legal review.

## Sanitized monitoring

Owner dashboard → Security & reliability shows the latest 100 recorded application errors, migration markers and privacy requests. HTTP 5xx responses carry `X-Request-ID`; application logging uses only endpoint identifier, error category and random request ID, not request URLs, form bodies or SQL exceptions. Monitor Render health failures and set infrastructure alerts in your hosting account. DB outages may prevent persisting the error; sanitized app logs remain. Render, reverse proxy, PostgreSQL, provider and Gunicorn infrastructure logs are outside application control: disable raw URL/access logs (especially reset tokens), scrub secrets, limit access/retention and configure monitoring separately. Do not enable Flask debug in production.

## Backup automation and restore drill

Install a PostgreSQL client version compatible with your Neon server (`pg_dump`, `pg_restore`) on a trusted machine with a private durable encrypted volume. Prefer a direct (non-pooled) Neon endpoint. Set `BACKUP_DATABASE_URL` privately, not in the repository or shell history. Use a restricted backup identity where possible. Run:

```bash
python scripts/database_backup.py backup --directory /private/encrypted/ecolift-backups
```

The helper uses private PostgreSQL client environment variables, writes a restricted temporary custom-format archive, checks it with `pg_restore --list`, then renames it to a UTC-stamped filename. It does not automatically upload or encrypt the file. The destination must be outside the repository; use OS disk encryption or encrypted backup storage and restrict permissions. Do not store backups on Render's ephemeral filesystem. Archive listing is not a restore test. Schedule the command daily with Windows Task Scheduler or cron on a trusted host using a protected environment and encrypted storage; configure alerts, retention and off-site replication there. Example Unix cron (adjust paths and use a protected service account/environment):

```cron
15 2 * * * /private/ecolift/.venv/bin/python /private/ecolift/scripts/database_backup.py backup --directory /private/encrypted/ecolift-backups
```

This schedule is an example, not an enabled task. Keep daily and weekly backups according to your approved policy; monitor last-success timestamps, verify encrypted copies and test restores regularly. Neon snapshots/branches are complementary; actual retention and restore capabilities depend on your account.

Restore only to a **new empty isolated staging database** with a distinct host/database identity. Set `RESTORE_DATABASE_URL` privately; leave `BACKUP_DATABASE_URL` identifying the source. Stop any staging services first. The helper refuses source identity and nonempty staging and uses a single transaction without `--clean` or destructive SQL.

```bash
python scripts/database_backup.py restore-staging --file /private/encrypted/ecolift-backups/ecolift-YYYYMMDDTHHMMSS.dump --confirm EMPTY-STAGING
```

Inspect staging row counts, migration markers, account access, recent bookings, proof/photos, payments and material outcomes. Use staging credentials for all gateway/provider tests; disable outgoing communications to real users. Never point the live app at the restored database until an authorized recovery decision has accounted for writes since backup. Neither backup nor restore has been executed during the build.

## Retention and privacy request workflow

Owner may run **Security & reliability → Run retention cleanup**, or schedule `flask --app app retention-cleanup` daily on a trusted worker with DB credentials. Cleanup removes expired GPS samples, stale rate counters (1/7 days), expired/used account links older than 7 days after scrubbing/detaching associated email payload, operational errors older than 30 days, and terminal delivery records older than 90 days. It does not purge financial records, bookings, proof, active pending messages, user accounts or audit trails. It is not a legal retention policy by itself. Expiry logic blocks use of expired data even before physical cleanup.

Users can open the footer Privacy requests link, confirm their current password and request access/correction/deletion. An owner reviews the request in the private console, records a rationale, and resolves or rejects it after completing the actual action. Submitting or marking a request resolved does **not** automatically delete data or deliver an export. Operators must perform approved actions privately. Use this procedure:

1. Verify account ownership; never request passwords by email. Check active bookings, pending payments/refunds, disputes, required tax/audit retention and applicable legal obligations; document which data must be retained. Establish the appropriate response deadline under the applicable rules.
2. On staging, identify data by `users.id` (not name) and foreign keys. User account/contact: `users`, `customer_addresses`, `worker_profiles`, `notification_preferences`, `account_tokens`, `communication_limits`/`login_limits` (hashed), `privacy_requests`. Booking/service records: `bookings`, `booking_events`, `booking_photos`, `booking_locations`, `worker_live_locations`, `worker_attempts`, `feedback`, `support_tickets`, `notifications`. Messaging: `email_outbox` (including legacy recipient-only rows), `message_outbox`. Payments, audit and sustainability: `booking_payments`, `payment_events`, `refund_requests`, `admin_audit`, `material_movements`. Review references and free-text/proof fields for indirect identification. Other users' data, infrastructure backups and providers are separate; do not include their details in an export.
3. For access requests, produce a minimal relevant export in a private environment, verify the recipient and deliver through a protected channel. For correction, apply confirmed field changes through normal application controls or an authorized transaction and verify. For deletion, resolve active obligations, make a reviewed staged backup, disable the account and increment session version, revoke outstanding tokens/preferences/location sharing, then delete or irreversibly anonymize personal fields and evidence only to the extent approved. Respect foreign keys, worker proof constraints and retention exceptions; preserve nonpersonal financial/collection totals as required. Do not delete the entire database or blindly cascade from `users`. A retained booking or evidence may still identify the user; record residual data and its reason. A full account purge is intentionally not automated.
4. Rehearse the transaction on an isolated staging branch, verify affected record counts and invariants, obtain owner approval and execute against production only when authorized. Review provider deletion and encrypted-backup expiry separately; restored backups must respect prior deletion requests. Record only minimal details in the privacy request resolution, never copies of sensitive data.

## Acceptance checklist

* `python -m unittest discover -s tests -v`: unit and strict Jinja tests. Four real integration tests are skipped unless `ECOLIFT_TEST_DATABASE_URL` identifies a dedicated test DB with CREATE SCHEMA permission. The tests create and clean up a random isolated schema; never provide production credentials. Test migrations, concurrent capacity, simultaneous duplicate submission and account lockout/role controls. Test process disables outbound providers.
* Optional fixture layout smoke: install `playwright`, install Chromium (`python -m playwright install chromium`), run `python scripts/browser_smoke.py`. It uses inline local fixture assets at 320/375/768/1024/1440 px, not a deployed application. Complete actual Chrome, Edge, Firefox, Safari, Android and iOS checks (installability, keyboard navigation, screen reader, color contrast, booking, camera and GPS) before production. No claim of full WCAG compliance.
* On staging verify all previous features: register, login, saved addresses, booking and recurrence, payment test mode and webhook, cash and refund, worker proof, GPS consent/revocation, notifications. Test owner recovery, expired link replay, correct/incorrect login lockout, CSRF and cross-user access. Test material allocations/void, missing factors, report and rewards; run backup+staging restore and retention/privilege review.
* Before real payment or communications: verify provider credentials, billing/permissions, secrets and actual gateway tests. Review privacy and legal content. The build is a source release, not a production security certification.
