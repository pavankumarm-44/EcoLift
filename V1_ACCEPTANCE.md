# EcoLift v1.0.0 — acceptance and deployment

**Release candidate for the final roadmap**, based on GitHub commit `701fd9a1312812d922aed92a5fba562df84493bf` (v0.8.0). Core source file hashes were compared with the prior complete ZIP before editing. This is a complete replacement source package. No repository push or live deployment was performed.

## What changed

| Requested improvement | Implementation |
| --- | --- |
| Premium, organized dashboards | Revised spacing, cards, grouped operations sidebar, clean owner home, dedicated support and finance workspaces, worker shortcuts. Existing logo/branding and public service identity retained. |
| Booking reference screenshots | Three-step responsive wizard with multi-select waste cards and Small (5 kg), Medium (10 kg), Large (15 kg) upper-bound presets, exact quantity override, live estimate, address/photo step, date/time/recurrence step. Retain existing active categories and admin-configured per-kg rates/fees/minimum; no unapproved sanitary/hazardous collection or new pricing. Up to four selected categories divide total estimated weight equally; line snapshots are stored in `material_lines`. Rates apply separately to the allocated weights and the minimum/fee apply once per pickup. Existing single-category records are preserved. |
| Order history | Customer Home shows recent collection and service workspaces; Orders opens dedicated filterable history. Admin order management is Operations & fleet → Bookings & dispatch; worker Daily job history remains separate. |
| Home navigation | Signed-out Home opens marketing landing page. Signed-in Home and logo lead to the appropriate portal. Redundant Dashboard navbar item removed. |
| Admin evidence | Owner/operations order details display worker name, recorded actual weight, outcome, recipient, failure reasons and private evidence image/link; worker reports show evidence previews. Customer-uploaded photos stay available to authorized collection users. |
| Department access | Owner sees all workspaces. Operations sees bookings, dispatch, fleet, workers, service areas, slots, cancellations, reports, logistics and sustainability. Finance sees payments, refund and pricing pages only. Support sees tickets, customers and communication queues. Viewer has no department until assigned a role. All tabs, CSV routes and sensitive booking details are guarded server-side; operational booking charge can still be seen in booking operations. Finance does not see addresses, pickup photos, GPS or operational workspaces. |
| Multiple pickups | A worker may have multiple jobs in a date/slot, default max 5 (1–20 via optional `WORKER_MAX_PICKUPS_PER_SLOT`). A vehicle assigned to that worker may service multiple jobs in the slot if the combined estimated weight fits. Different workers cannot share the vehicle during that slot. A worker can start only one active pickup at a time; finish/fail before starting another. Vehicle-less manual assignment remains available and is not a vehicle capacity guarantee. Automatic dispatch follows same workload and capacity rules. |
| Cash handover | Worker reports full cash received, then generates one-time six-digit handover code when physically handing cash over. Owner/finance enters actual counted amount and code and confirms receipt. Successful verification sets payment paid and store handover recorded atomically. Code bound to booking, worker, amount and nonce; HMAC stored, five-minute expiry, five incorrect attempts, 60-second regeneration delay, one use. Legacy already-verified worker cash can be handed over via OTP; old direct store cash without a worker can be reconciled by authorized finance with actual counted amount. |
| Finance summary | Four primary totals: worker-reported cash, cash received at store, live online receipts, total gross verified store cash plus live online. Pending handover, refunds and gateway test amounts remain secondary details. No test amounts or unverified worker cash counted in gross verified collections. Refunds retain previous controls. |
| Notifications | Customer service feed shows only created, in transit and completed milestones once each per booking. Historical records are retained; obsolete queued customer service messages are cancelled. Account verification/reset emails are unaffected. Admin and worker alerts remain. Cancellation, payment, support and other status changes are shown in portal details rather than customer service notifications. |
| Install app | Hide install controls in standalone mode and after appinstalled, persist a browser-local install hint, reveal on a new browser install prompt. Uninstall detection and installed-app detection across browsers/profiles are browser-dependent. |
| Automatic updates | Visible supported dashboards/order pages poll scoped revision endpoint approximately every second, fetch a fresh server-rendered page only when revision changes, and replace the main content without reloading the tab. Hidden tabs slow/pause; failures back off; unsaved form changes are preserved and can be refreshed explicitly. Booking/GPS form pages are not replaced. Tracking page retains existing GPS/ETA polling, logistics refreshes at least every 20s while idle. Latency depends on Render/Neon and network; benchmark the deployment. |

## Deploy

1. Back up Neon; create a staging database branch and staging Render service first. Do not overwrite or drop production tables. Preserve `.git`, `.env`, and private local data when replacing your working tree. The ZIP root contains `app.py`, migrations, static, templates and tests (no outer folder).
2. Existing `DATABASE_URL`, persistent `SECRET_KEY` (at least 32 random characters), and existing configuration remain. Keep `SESSION_COOKIE_SECURE=true` on HTTPS. New worker workload limit is optional; no additional mandatory dependency or secret.
3. Commit and push yourself, then deploy via Render. Build: `pip install -r requirements.txt`; start: `gunicorn --bind 0.0.0.0:$PORT --workers 2 --threads 2 --timeout 60 app:app`; health path `/health/db`. Migration `009_final_refinement` is additive; prior eight migration files are untouched. Health endpoints must report `1.0.0`; verify all nine migration markers. Refresh cached PWA assets; service-worker cache version changed.
4. Keep payment gateway test mode and outgoing communications disabled or directed at test recipients on staging. Review the changed notification policy and customer pricing estimates before commercial use.

## Acceptance checklist — actual staging

### 1. Home, UI, login and installation
- Sign out: marketing homepage, install button, register/login, privacy/terms, no broken links or overflow.
- Sign in as each role and click Home and logo. Check role-correct landing and no redundant Dashboard navbar button. Test 320/375/768/1024/1440px, Android/iOS, Chrome/Edge/Firefox/Safari; check keyboard controls and reduced motion.
- Install on supported browser; reopen installed PWA, install controls hidden. On supported browser uninstall and retry install; check the browser's actual install prompt. Some browsers cannot detect installed state outside standalone mode or other profiles. Offline private pages must not be cached.

### 2. Customer and booking
- Create two test customer addresses, edit/default/delete. Open New pickup; select Dry Waste + Organic (default rates ₹30/kg and ₹15/kg), Medium 10 kg, standard; estimate ₹225 with 5 kg allocated to each. Check one selected category, custom kg/bags/litres, min, service fees, back/continue preserving form input. Use actual configured rates if different.
- Complete step 2 (address/instructions/up to 3 photos), step 3 (available date/time and optional recurrence). Verify exact server price and material line snapshots, invalid category rejection, special/bulk approval, unsupported address, full/past slot, invalid photos, duplicate/replay and reschedule overlap checks. Edit a historic single-category booking. Do not permit unapproved sanitary/hazardous materials.
- Home shows only latest order; Orders shows full filterable order history. Create from another browser and check automatic order/status refresh without losing unsaved inputs.

### 3. Department isolation / owner
- Create test owner, operations, finance, support and viewer accounts. Check Home and only appropriate workspaces. Direct GET and POST to forbidden tabs, CSV routes, photos, tracking, proof and admin actions should be denied. Finance payment details work but operational booking detail is denied; operations cannot access finance receipt/finance dashboard. Support tickets and customer list work; support must not see fleet/finance/logistics. Owner accesses every area. Demote a test owner to finance and verify old session revoked. Check historical unrelated notices are not exposed.

### 4. Dispatch, workers, evidence and logistics
- Admin creates a 25 kg vehicle and three 10 kg test orders within the same slot. Assign first two to the same worker and vehicle; third rejected because 30 kg exceeds capacity. Different worker cannot use the same vehicle in that slot. Test limit, available/unavailable dates, maintenance, reassignment, auto-dispatch, slot/PIN configuration and aggregate load.
- Worker accepts both orders, checks in, starts first; attempting to start second while first is active must fail. Complete first with measured weight/photo/recipient/attestation, then start second. Test decline/failure, attendance, history, performance and notifications. On admin order details and worker reports, verify evidence, actual weight, reason and handover name; unrelated accounts denied. Test GPS consent, map pins and ETA, stop, stale readings, zone/route/alert scan and utilization.

### 5. Cash and online payment
- Worker opens Cash collection & handovers → Payment details, reports full synthetic amount. Finance home shows worker cash, pending handover and Verify handover link. Before physical test handover, worker generates OTP. Manager counts test cash, enters amount and OTP; incorrect amount or OTP fails. Test five wrong OTP attempts, expiration, code regeneration and replay. Correct code only once verifies payment and records store handover, customer receipt appears; store/gross totals update, pending balance drops. Legacy worker cash handover remains supported.
- Use synthetic records and Razorpay TEST credentials, not real money. Test online checkout, server verification, wrong signature/replay, payment PDF, refund approval/reconciliation and CSV. Test records do not contribute to live totals. See PAYMENT_SETUP.md for gateway configuration; no live transaction was performed in the build workspace.

### 6. Communication and sustainability
- Customer service alerts: create → in transit → completed, exactly one each per booking, no extra assignment/payment/refund/cancel/support notices. Account verification and password reset still work when provider configured. Admin/worker alerts and customer support ticket replies remain accessible. Test provider queues/opt-in in staging, never real recipients.
- Verify completed measured weight flows into admin sustainability ledger; partner, material allocation, void, factor, impact/points and reports. Test no over-allocation and no invented CO₂e factors.

### 7. Security and reliability
- Run the existing security acceptance checklist, including backup to private encrypted storage and restore to a new empty staging database, rate limits, recovery, migration, data retention, privacy requests, session/CSRF protections, and concurrent submissions. Handover challenge hashes expire and are removed by retention cleanup; never put OTPs in logs. The new challenge, milestone and revision tables must be considered in privacy reviews. Legal pages remain prototype drafts; review before public commercial use.

## Automated tests

PowerShell from project root (staging settings only):

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python -m unittest discover -s tests -v
```

Set `ECOLIFT_TEST_DATABASE_URL` privately to a dedicated PostgreSQL test database with CREATE SCHEMA permission to run eight opt-in integration tests (including new department, multi-category, dispatch and OTP flows). Never use a production URL. The suite isolates data in a disposable schema and disables outbound providers.

Optional browser fixture checks (does not test live Flask):

```powershell
pip install playwright
python -m playwright install chromium
python scripts/browser_smoke.py
python scripts/refinement_smoke.py
```

The build workspace could run unit/strict Jinja tests and isolated Chromium layout/interaction tests but could not install Flask/Psycopg or access a dedicated PostgreSQL/Render instance. Real migration, authentication, dispatch, OTP, payment provider, actual PWA installation, GPS, load/concurrency, backup/restore and live browser compatibility tests remain pending. This release is not a production security certification and no zero-crash guarantee is possible. Do not enable real payments until staging acceptance passes.
