# EcoLift v1.0.0 — Final refinement release candidate

Current release: **v1.0.0**. Read [V1_ACCEPTANCE.md](V1_ACCEPTANCE.md) first for all changes, exact dashboard paths, deployment, cash OTP, role isolation and staging acceptance. Based on verified core files from GitHub commit `701fd9a1312812d922aed92a5fba562df84493bf`. Existing Flask/Jinja/vanilla JS/Neon/Render stack and brand assets retained. New additive migration `009_final_refinement.sql`, no new mandatory dependencies or credentials. Health checks must report `1.0.0`.

The remainder of this README is historical release documentation; v1.0 policies supersede older single-pickup, broad admin access, payment, notification and UI instructions. See also PAYMENT_SETUP.md, COMMUNICATION_SETUP.md, LOGISTICS_SETUP.md and SECURITY_SETUP.md for provider and maintenance setup.

---

# EcoLift v0.7.0 — Advanced logistics and automation

**Current release: v0.7.0.** Based on verified GitHub commit `1fcb9cd5afaec7aa0e640387b33c5b171a86f3d2` (v0.6.0). Existing design, shared CSS, logo, and PWA preserved. New logistics features and setup: [LOGISTICS_SETUP.md](LOGISTICS_SETUP.md). [COMMUNICATION_SETUP.md](COMMUNICATION_SETUP.md) and [PAYMENT_SETUP.md](PAYMENT_SETUP.md) remain applicable. Historical instructions below are retained for reference; use the latest release instructions first. No new environment variables are required.

---

# EcoLift v0.6.0 — Notifications and communication

**Current release: v0.6.0.** Based on GitHub commit `d848c9194275113628d154154aef012c78893ee1` (v0.5.0), with core files verified against the preceding full ZIP. Existing CSS, logo, landing page, booking screens and PWA manifest retained. See [COMMUNICATION_SETUP.md](COMMUNICATION_SETUP.md) for current configuration, deployment, acceptance checks and rollback. [PAYMENT_SETUP.md](PAYMENT_SETUP.md) remains applicable. The historical release documentation below is retained for existing features; older version and communication limitations are superseded.

# EcoLift v0.5.0 — Payments and financial management

**Current release:** v0.5.0. See [PAYMENT_SETUP.md](PAYMENT_SETUP.md) for gateway configuration, deployment and acceptance tests. The v0.4 documentation below is retained for historical features; older version-specific deployment instructions and payment limitations are superseded by this release. Existing UI, logo and PWA are retained. Cash workflows are available without gateway credentials. Online payment is optional, after collection, and disabled until configured. Do not enable live mode before testing with a separate database and test credentials.

# EcoLift v0.4.0 — Worker application experience

**You book. We collect.** Flask / Jinja2 / vanilla HTML, CSS and JavaScript / Psycopg 3 / Neon PostgreSQL / Gunicorn / Render.

Source baseline: GitHub `main` commit `7cf6e7c8d7d431cdb5a4ce9fc9990eaacdc5ebc5` (v0.3.0). Verified core and changed release file hashes against the previous full ZIP; used that ZIP as the local baseline. Existing stylesheet, public/customer pages, login, logo and PWA manifest retained. No repository write performed.

## Deploy using GitHub and Render (browser only)

1. Back up the Neon database before deployment. Prefer a Neon branch/staging database for the first test. Do not reset or delete existing data.
2. Extract this ZIP. Upload **all** files and folders inside the extracted root to the root of your existing EcoLift repository. Include hidden `.python-version`, `.gitignore` and `.env.example`; do not upload real secrets or `.env` files. Preserve folder paths. Prefer a fresh local clone and copy the contents of the ZIP into the clone root (not templates/ or tests/). Preserve `.git`, `.env` and private local data. Commit as `Release v0.4.0 - Worker application experience`.
3. On Render, verify your web service tracks `main`, uses `pip install -r requirements.txt` as build command and `gunicorn --bind 0.0.0.0:$PORT --workers 2 --threads 2 --timeout 60 app:app` as start command. Existing services may require updating settings manually; `render.yaml` is the intended configuration.
4. Keep the existing `DATABASE_URL`, `BOOTSTRAP_ADMIN_EMAIL`, `BOOTSTRAP_ADMIN_PASSWORD`, `SERVICE_PINCODES` and `BOOKING_CAPACITY_PER_SLOT`. Ensure `SECRET_KEY` is a persistent high-entropy secret at least 32 characters; generate a new one if the old value is weak. Changing it invalidates current login sessions. Keep `SESSION_COOKIE_SECURE=true` on Render. No secret values should be committed.
5. Deploy. Startup automatically runs numbered additive migrations in a single transaction under a PostgreSQL advisory lock. Startup fails if migration fails instead of serving an incompatible schema.
6. Visit `/health` (version `0.4.0`) and `/health/db` (connected, migration applied). Test the acceptance checklist below before moving to v0.5.

## Optional settings

Use Render environment variables, not GitHub secrets in source files. Defaults: minimum booking INR 99, special fee INR 50, bulk fee INR 100; estimated conversions 5 kg/bag and 0.2 kg/litre. These are prototype assumptions, not approved business tariffs or measured densities. Override defaults via `MINIMUM_BOOKING_VALUE`, `SPECIAL_SERVICE_FEE`, `BULK_SERVICE_FEE`, `ESTIMATED_KG_PER_BAG`, `ESTIMATED_KG_PER_LITRE`. Admin pricing overrides stored in PostgreSQL take precedence for minimum and fees. Admin PIN and per-date slot overrides take precedence over environment defaults. Existing catalogue rates are preserved; the Dry Waste group uses the existing dry_mixed rate. Verify rates and service PIN coverage before real customers use the application.

In-app alerts are stored immediately. Email uses a durable outbox with five delivery attempts. Set `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD`, `SMTP_FROM` for a real mail service and confirm connectivity from your Render plan. `SMTP_AUTO_SEND=true` attempts one queued email after a successful notification-generating request; otherwise use the admin 'Send queued emails' button or run `flask --app app send-emails` periodically in a suitable worker/scheduler. Email delivery is not verified in this build; failed messages remain recorded for investigation. SMTP delivery may be delayed, and an interrupted SMTP/database transaction can result in a duplicate message.

## Install on mobile

- Android: visit your HTTPS Render URL in Chrome, tap **Install app** or browser menu > Install app / Add to Home screen.
- iOS: open the HTTPS URL in Safari, tap Share > Add to Home Screen; enable Open as Web App if offered.
- Desktop: use the install prompt/menu in a supporting browser.
- Installation depends on browser support and HTTPS. This is a PWA, not a native APK/IPA or app-store release. The service worker caches only public assets and an offline notice. Bookings, logins, photos and customer data require an internet connection and are not cached offline.

## What is included

All C01–C12 and B01–B10 remain in the implementation, and A01–A14 are addressed by the new operations console. Acceptance testing is pending. See RELEASE_NOTES.md and ROADMAP.md. The header logo is an HTML element styled using CSS and a cropped WebP of the provided artwork to maintain visual fidelity. The SVG favicon embeds the cropped original truck icon as a PNG; it is not a hand-redrawn vector. App icons are PNG at 192 and 512 pixels plus Apple touch icon. The logo and icon use the supplied designs, with surrounding whitespace cropped.

### Acceptance checklist (staging first)

- Sign in as existing customer/admin/worker. Existing bookings and addresses should remain intact. New registration, profile and address CRUD/default selection must work.
- Confirm paper/plastic/cardboard appear as one Dry Waste choice; historic booking categories and prices remain unchanged.
- Create standard pickups with kg, bags and litres. Check estimate against stored server price and minimum. Verify passed and full slots cannot be booked; attempt simultaneous bookings with a capacity of 1 and duplicate submission with the same token.
- Create one pickup without a photo, with valid images, and with empty/corrupt/oversize files; invalid files should be rejected. Verify another customer cannot fetch booking details, photo URLs or invoices. Test admin and assigned worker access.
- Modify/reschedule a pending/confirmed/assigned pickup: changes reset to requested and remove assignment. Cancel another pickup; capacity should be released. Verify in-progress/completed pickups cannot be changed.
- Create daily, weekly and monthly schedules; check every date appears, series links work and one unavailable date rolls back the entire request. Test special/bulk approval; verify hazardous waste is excluded.
- Confirm, assign a worker, accept the assignment, check in on the scheduled date, start and complete a pickup with the new verification fields. Confirm a worker cannot access another worker's jobs. Check timeline updates in two tabs, customer notifications, completed invoice and feedback.
- Submit support ticket and reply as admin. Confirm customer's ticket and notification update. Configure SMTP and verify actual delivery to test inbox.
- Check mobile 320px/375px, tablet 768px and desktop widths. Test navigation, keyboard access, photo selection, quote, and responsive layout. Install on Android/iOS and reopen from home screen. Test offline fallback and verify no private pages are cached.
- Review health, Render logs, migration markers and database backups. Keep the prior Git commit available for rollback.

## Local development (optional)

Use Python 3.13.4 (see .python-version), install `pip install -r requirements.txt`, configure a staging PostgreSQL DATABASE_URL and a persistent SECRET_KEY; set `SESSION_COOKIE_SECURE=false` only for local HTTP testing. Run `python app.py`. No npm or Node build step required. Run `python -m unittest discover -s tests -v`.

## v0.3 operations console

Sign in with your existing admin account, open Dashboard, then **Operations & fleet**. The migration treats existing administrators as owners; only owners can create other administrators or change administrator roles. Roles restrict writes (owner, operations, finance, support, viewer). All admin roles have broad read access to operations records, including contact information; assign accounts only to trusted staff. No public admin registration is available. Vehicle assignment is optional to preserve the existing worker-only workflow. For vehicle dispatch use the new Bookings & dispatch section; an unavailable, over-capacity or already assigned vehicle is rejected. Worker assignment conflict checking remains in place. Price changes apply to new bookings and modifications, not previous snapshots. Refund management is a manual approval/recording workflow, not a payment gateway. No money is transferred by this app. The CSV reports show booking values, not collected revenue.

### v0.3 acceptance tests (use a staging Neon branch)

1. Confirm `/health` and `/health/db` return 200 and version 0.4.0. Check the `003_admin_operations` marker, then verify the existing booking, user, photo, address and notification records are intact.
2. Open all 13 admin sections as the owner. Search bookings by date/status/customer/PIN, approve a special request, confirm, assign and reassign a worker and vehicle. Try assigning one vehicle or worker twice at the same slot, and assigning a vehicle with insufficient capacity. These must fail. Complete a collection from the assigned worker portal using the v0.4 workflow.
3. Create and edit a vehicle; try setting maintenance or reducing capacity below an active job. Create/edit workers; try disabling a worker with an active job. Confirm historical bookings remain available. Modify or cancel a pickup and verify its dispatch resources are released.
4. Add a test service PIN, create an address and booking there, close the PIN and verify new bookings are refused while existing records are preserved. Set a slot capacity to zero and verify no new reservations are possible; try reducing a busy slot below its existing reservations. Test parallel booking submissions against the override.
5. Change minimum, special/bulk fees and a category rate. Verify live quote, submitted server price and saved price snapshot agree; verify old booking totals remain unchanged. Restore the approved rates after testing.
6. Cancel a test booking with a reason. Create a refund request, reject invalid amounts and duplicate requests, approve a request, and record a test-only external reference. Do not transfer real funds. Export date-filtered reports and inspect results, including formula-like text escaping.
7. Create operations, finance, support and viewer accounts; test direct POST requests without the required permission, including legacy admin routes, and ensure customer/worker users cannot access admin URLs. Verify an owner cannot deactivate/demote their own account. Check audit records and ensure secrets are not logged.
8. Search and edit a customer, try deactivation with an active pickup, resolve the booking and verify deactivation prevents sign-in. Repeat v0.2 acceptance checklist and confirm PWA installation on mobile.

## Verification performed

20 unit/template test methods passed, including representative rendering of all 13 new sections under owner and viewer roles (26 render cases). Python compilation and JavaScript syntax checks passed. Existing stylesheet, branding assets, public/customer/worker templates and PWA manifest were byte-for-byte unchanged from v0.2.0. Flask and Psycopg are not installed in the build environment; there was no connected PostgreSQL/Neon or Render environment. Runtime routes, database migration execution, concurrency, browser rendering and live installation remain unverified. Treat this as a release candidate. Do not mark Phase 3 production-complete until staging acceptance tests pass.


## v0.4 worker experience

- Worker profile: edit name, phone, optional emergency contact/work notes; email remains administrator-managed.
- Check-in/out is self-reported, one shift per worker per India-calendar date. No GPS or biometric attendance; overnight shifts and admin corrections are not yet supported.
- Availability defaults to available, with date-specific overrides for the next 30 days. Unavailable workers cannot be dispatched for that date. Existing active jobs or shifts must be resolved first.
- Accept the assignment, check in, and start on its scheduled date. A worker may decline an unaccepted assignment or report an accepted/in-progress pickup unsuccessful. Failed/declined pickups return to Confirmed and release the worker and vehicle, but keep their booking slot reservation; operations should review the report and arrange a new pickup date with the customer where needed. The failed attempt is preserved. Legacy in-progress jobs can complete with evidence; legacy assigned jobs require acceptance.
- Directions open Google Maps externally with the pickup address only when clicked; EcoLift does not provide live tracking, optimize routes or request device location.
- Completion requires exactly one normalized waste photo, measured weight 0.01–1000 kg, reported recipient name and worker attestation. This is worker-reported verification, not customer-authenticated OTP/signature or independently verified weighing. Preserve the original price and estimated quantity. Photo bytes are stored in PostgreSQL and access is restricted to the recording worker, booking customer, and authorized operations admins. Avoid photos of faces or private documents.
- Job history is by scheduled date; recent performance counts recorded v0.4 attempts (not older estimated weights). Prior completed bookings remain in daily history where their worker assignment was retained.
- Assignment, cancellation, acceptance and failure/completion notifications use existing persistent in-app alerts and email outbox; SMTP configuration is unchanged. No background push, SMS, or real-time location integration yet.
- Owner and operations admins can access Worker reports & attendance from the existing admin dashboard. New migration `004_worker_experience` is additive. No additional dependencies or environment variables.

### v0.4 acceptance checklist (staging first)

1. Back up Neon. Confirm all four migration markers and health endpoints. Verify old customer/admin pages, records and PWA still work.
2. Create two workers and a test customer. Update a worker profile; mark a future date unavailable. Attempt assignment on that date (must fail), restore availability, assign and verify notification.
3. Try starting before acceptance, before check-in, or on a future date (must fail). Accept a same-day pickup, check in, start. Try checkout while in progress (must fail).
4. Attempt completion with missing/invalid weight, corrupt/empty/multiple/oversize photo, missing recipient or unchecked confirmation (must fail). Submit valid evidence; verify completed status, customer timeline and unchanged original price. Check evidence access as customer, recording worker and operations admin; another worker/customer must get 404; finance/viewer must not access the report or evidence.
5. Decline another assignment; confirm it is released and history persists. Report a failed accepted pickup and check the reason in admin worker reports. Reassign it; ensure acceptance resets. For an overdue job, coordinate rescheduling with the customer.
6. Check out; duplicate check-in/out should not create extra attendance. Verify daily history, measured kg and counts, worker notifications, customer cancellation/modification removal notices, and phone-size layout. Test concurrent accept/assign/complete with separate sessions.
7. Test actual SMTP separately if configured. Test real map directions with a non-sensitive test address.

## v0.4 verification

27 unit/template test methods passed, Python and JavaScript syntax passed. The v0.3 stylesheet, public and customer page templates, logo and PWA manifest are unchanged. Flask/Psycopg and a PostgreSQL/Neon runtime are unavailable in the build environment; live migration, authentication, concurrent writes, Render, browser and actual mobile testing remain pending. Treat this as a release candidate.

## v0.8.0 — final roadmap release

Use the full replacement ZIP, preserve the existing `.git`, `.env` and private data, and back up Neon before deploying. This release includes v0.7 plus the additive `008_sustainability_security.sql` migration. See [SECURITY_SETUP.md](SECURITY_SETUP.md) for sustainability setup, administrative recovery, throttling, privacy/terms, backup/restore and production acceptance. Main stylesheet, logo and PWA manifest are unchanged; a separate accessibility stylesheet provides skip-link/reduced-motion/ledger-table fixes. New routes: Customer dashboard → My recycling impact; Admin → Sustainability & recycling; Owner → Security & reliability; footer → Privacy / Terms / Privacy requests. No new mandatory service credentials. This is a final planned feature release, not a fully validated production deployment.
