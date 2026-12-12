# v1.0.0 — Final refinement release candidate

Based on GitHub `701fd9a` (v0.8.0), core hashes verified against previous full ZIP. New three-step multi-category booking wizard and weight presets, dedicated customer order history, signed-in Home routing, premium dashboard layout and department-scoped admin reads/writes, collection proof preview, multi-pickup worker dispatch with aggregate capacity, cash handover OTP, four main finance metrics, three customer milestones, installation detection and one-second scoped live revision polling. Additive migration 009; preserves existing data, prices and branding. See V1_ACCEPTANCE.md for behavior, limitations and exact staging tests. 86 unit/template tests passed, eight PostgreSQL tests skipped (dedicated database not available), 80 isolated Chromium layout cases plus five keyboard checks and mocked booking/install/live-refresh interactions passed. No actual Flask/Neon/provider deployment test; release candidate only. No GitHub push performed.

---

# v0.7.0 — Logistics and automation

Baseline: `1fcb9cd5afaec7aa0e640387b33c5b171a86f3d2` (v0.6.0). L01 slot-aware nearest-neighbour planning, L02 actual coordinate schematic and external map/directions links, L03 consent-based active job device readings, L04 approximate ETA only with a fresh reading and verified pin, L05 admin-triggered automatic zone assignment with worker/vehicle eligibility and conflict checking, L06 depot/PIN/worker/vehicle zones, L07 seven-day booked-slot utilization, L08 measured and estimated collection analytics, L09 deduplicated operational alerts with optional scheduled scan. No UI redesign, no new required API credentials or packages. Additive migration `007_logistics.sql`; two new Python modules, two new templates, scoped CSS, GPS/ETA JS, tests and setup guide. Exact worker locations are only for dispatch-authorized staff, not customers. No GPS history or fabricated location; foreground-only sharing. 59 unit/template tests passed (13 new); all Python files compile and JavaScript syntax checks pass. Staging Neon migration, Flask runtime, actual browser geolocation and end-to-end deployment have not been verified. Route order is heuristic, ETA not road/traffic-aware, and automated dispatch is admin-triggered. See LOGISTICS_SETUP.md. No GitHub push performed.

---

# v0.6.0 — Communication release

N01 email verification; N02 password reset; N03 booking email updates; N04 SMS; N05 WhatsApp; N06 administrator alerts; N07 worker alerts; N08 notification centre. External sends require provider credentials and acceptance tests. No UI redesign. New migration `006_communications.sql`, three communication Python modules, three new templates, one new test module and setup documentation. Modified app.py, auth/profile/notifications/admin templates, service worker cache version, tests and environment example. 46 unit/template tests passed; no live Flask/PostgreSQL/provider acceptance tests were run. See COMMUNICATION_SETUP.md for limitations and rollback. No GitHub push performed.

# EcoLift v0.5.0 — Phase 5 finance

Baseline GitHub commit: 02d3d901bb923be3d1f7da5cde5441500e54f4f8 (v0.4.0); key and changed source hashes matched the previous full release ZIP.

P01/P02: hosted Razorpay standard checkout (UPI when available); P03: authenticated server-side capture reconciliation and signed webhook; P04: worker/admin cash reporting, finance verification; P05: verified PDF receipts with test mode label; P06: approved normal online refunds with provider idempotency and verification, manual verified cash refunds; P07: booking payment events and transaction view; P08: owner/finance dashboard and CSV, test funds separate; P09: cash handover accounting.

New: finance_operations.py, payment_gateway.py, payment_rules.py, migrations/005_payments_finance.sql, templates/payment.html, templates/finance.html, templates/worker_cash.html, tests/test_payment_rules.py, PAYMENT_SETUP.md. Updated: app.py, admin_operations.py, templates/admin.html, templates/admin_operations.html, templates/worker.html, templates/booking_detail.html, static/sw.js, .env.example, README.md, RELEASE_NOTES.md, migrations/README.md, tests/test_templates.py. No stylesheet, logo, landing, auth or customer dashboard redesign.

Tests: 37 unit/template tests, Python compilation, JS syntax checks. No live Flask/PostgreSQL/Razorpay end-to-end tests; production activation requires merchant credentials, staging tests and explicit approval. Use test-mode transactions only on synthetic staging bookings. No bank settlement or statutory accounting. See PAYMENT_SETUP.md.

---

# EcoLift v0.4.0 — Phase 4 worker experience release candidate

Baseline: GitHub `main` commit `7cf6e7c8d7d431cdb5a4ce9fc9990eaacdc5ebc5`. Core and changed v0.3 file hashes matched the previous full ZIP. No GitHub changes pushed. Full replacement source, no `.git` or real credentials.

| Feature | Implementation |
|---|---|
| W01 | Worker profile with name, phone, optional emergency contact and notes |
| W02 | Self-reported daily check-in/out (India date); duplicate and active-job checks |
| W03 | Date-specific availability enforced in dispatch |
| W04 | Accept/decline assignments; accepted state reset on redispatch |
| W05 | External directions link using stored pickup address (not live GPS) |
| W06 | Required authorized collection photo, normalized JPEG in database |
| W07 | Measured kg recorded separately from estimate and stored price |
| W08 | Worker-reported recipient and confirmation checkbox before completion |
| W09 | Failed collection reason, attempt log and return to dispatch |
| W10 | Date-filtered job history, including retained legacy closed bookings |
| W11 | Recent recorded outcomes, measured weight and attendance metrics |
| W12 | Persistent assignment and workflow notifications, existing email outbox |

## New files
- `worker_operations.py`, `worker_rules.py`
- `migrations/004_worker_experience.sql`
- `templates/worker_profile.html`, `templates/worker_availability.html`, `templates/worker_history.html`, `templates/worker_reports.html`
- `tests/test_worker_rules.py`

## Changed files
- `app.py` — v0.4 route registration, availability checks in admin dispatch, worker assignment/removal alerts, stale link handling.
- `templates/worker.html` — worker controls in existing styling.
- `templates/admin.html` — worker reports entry for authorized admins.
- `static/sw.js` — cache version only.
- `tests/test_templates.py`, `README.md`, `migrations/README.md`, `RELEASE_NOTES.md` — fixtures and guidance.

No stylesheet, branding, public/customer page template, manifest or dependency changes. All original v0.3 files included. Existing admin roles retain their previous permissions; new sensitive worker reports are owner/operations only. No new secret variables. Worker completion does not transfer funds, change original price or authenticate the recipient independently. No live GPS or push notification integration. See README for deployment and limitations. 27 unit/template methods passed; no live Flask/PostgreSQL/browser test.

## v0.8.0 — sustainability, security and reliability

Baseline: supplied v0.7.0 ZIP. Latest GitHub commit observed was v0.6.0 `1fcb9cd5afaec7aa0e640387b33c5b171a86f3d2`; the v0.6 core hashes matched. No changes pushed. Additive 008 migration, six tables and duplicate lookup index. The main stylesheet and logo assets remain unchanged. Added measured-material ledger, partner records, configurable factor snapshots, customer impact and non-cash rewards, CSV reporting; login throttling and bounded account lockout, owner recovery CLI, session revocation on role/active changes, duplicate active pickup check under shared operations lock, sanitized errors and request IDs, privacy request queue, retention cleanup, legal draft pages, accessibility-only CSS, backup and empty-staging restore helper. Previous admin roles and email verification are preserved; email verification is still optional. Provider delivery, live PostgreSQL, deployment, actual mobile installation, live backup and restore and external browser compatibility tests require user-side validation. See SECURITY_SETUP.md. Rewards do not represent money; environmental estimates require documented factors and measured diversion outcomes. Deletion requests are reviewed manually, not automatically purged.

Test run: 73 unit/template tests passed; 4 dedicated PostgreSQL integration tests included but skipped without test DB/dependencies; 50 isolated Chromium fixture page/viewport checks and 5 keyboard skip-link focus checks passed; not live browser navigation. Python and JavaScript syntax and ZIP verified separately. No production-ready guarantee.
