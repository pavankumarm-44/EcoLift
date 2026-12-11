# EcoLift v0.3.0 — Admin operations and fleet management

**You book. We collect.** Flask / Jinja2 / vanilla HTML, CSS and JavaScript / Psycopg 3 / Neon PostgreSQL / Gunicorn / Render.

Source baseline: `pavankumarm-44/EcoLift`, `main`, commit `8de9b706f44d13c8864587382298f9055cc08439`. GitHub core source and UI blob hashes matched the prior complete v0.2.0 package. Direct clone was unavailable; the verified matching local package was used as the base. No GitHub changes were made. The existing public, customer and worker UI, logo, CSS and PWA manifest are preserved.

## Deploy using GitHub and Render (browser only)

1. Back up the Neon database before deployment. Prefer a Neon branch/staging database for the first test. Do not reset or delete existing data.
2. Extract this ZIP. Upload **all** files and folders inside the extracted root to the root of your existing EcoLift repository. Include hidden `.python-version`, `.gitignore` and `.env.example`; do not upload real secrets or `.env` files. Preserve folder paths. Prefer a fresh local clone and copy the contents of the ZIP into the clone root (not templates/ or tests/). Preserve `.git`, `.env` and private local data. Commit as `Release v0.3.0 - Admin operations and fleet management`.
3. On Render, verify your web service tracks `main`, uses `pip install -r requirements.txt` as build command and `gunicorn --bind 0.0.0.0:$PORT --workers 2 --threads 2 --timeout 60 app:app` as start command. Existing services may require updating settings manually; `render.yaml` is the intended configuration.
4. Keep the existing `DATABASE_URL`, `BOOTSTRAP_ADMIN_EMAIL`, `BOOTSTRAP_ADMIN_PASSWORD`, `SERVICE_PINCODES` and `BOOKING_CAPACITY_PER_SLOT`. Ensure `SECRET_KEY` is a persistent high-entropy secret at least 32 characters; generate a new one if the old value is weak. Changing it invalidates current login sessions. Keep `SESSION_COOKIE_SECURE=true` on Render. No secret values should be committed.
5. Deploy. Startup automatically runs numbered additive migrations in a single transaction under a PostgreSQL advisory lock. Startup fails if migration fails instead of serving an incompatible schema.
6. Visit `/health` (version `0.3.0`) and `/health/db` (connected, migration applied). Test the acceptance checklist below before moving to v0.4.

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
- Confirm, assign a worker, start and complete a pickup. Confirm a worker cannot access another worker's jobs. Check timeline updates in two tabs, customer notifications, completed invoice and feedback.
- Submit support ticket and reply as admin. Confirm customer's ticket and notification update. Configure SMTP and verify actual delivery to test inbox.
- Check mobile 320px/375px, tablet 768px and desktop widths. Test navigation, keyboard access, photo selection, quote, and responsive layout. Install on Android/iOS and reopen from home screen. Test offline fallback and verify no private pages are cached.
- Review health, Render logs, migration markers and database backups. Keep the prior Git commit available for rollback.

## Local development (optional)

Use Python 3.13.4 (see .python-version), install `pip install -r requirements.txt`, configure a staging PostgreSQL DATABASE_URL and a persistent SECRET_KEY; set `SESSION_COOKIE_SECURE=false` only for local HTTP testing. Run `python app.py`. No npm or Node build step required. Run `python -m unittest discover -s tests -v`.

## v0.3 operations console

Sign in with your existing admin account, open Dashboard, then **Operations & fleet**. The migration treats existing administrators as owners; only owners can create other administrators or change administrator roles. Roles restrict writes (owner, operations, finance, support, viewer). All admin roles have broad read access to operations records, including contact information; assign accounts only to trusted staff. No public admin registration is available. Vehicle assignment is optional to preserve the existing worker-only workflow. For vehicle dispatch use the new Bookings & dispatch section; an unavailable, over-capacity or already assigned vehicle is rejected. Worker assignment conflict checking remains in place. Price changes apply to new bookings and modifications, not previous snapshots. Refund management is a manual approval/recording workflow, not a payment gateway. No money is transferred by this app. The CSV reports show booking values, not collected revenue.

### v0.3 acceptance tests (use a staging Neon branch)

1. Confirm `/health` and `/health/db` return 200 and version 0.3.0. Check the `003_admin_operations` marker, then verify the existing booking, user, photo, address and notification records are intact.
2. Open all 13 admin sections as the owner. Search bookings by date/status/customer/PIN, approve a special request, confirm, assign and reassign a worker and vehicle. Try assigning one vehicle or worker twice at the same slot, and assigning a vehicle with insufficient capacity. These must fail. Complete a collection from the assigned worker portal.
3. Create and edit a vehicle; try setting maintenance or reducing capacity below an active job. Create/edit workers; try disabling a worker with an active job. Confirm historical bookings remain available. Modify or cancel a pickup and verify its dispatch resources are released.
4. Add a test service PIN, create an address and booking there, close the PIN and verify new bookings are refused while existing records are preserved. Set a slot capacity to zero and verify no new reservations are possible; try reducing a busy slot below its existing reservations. Test parallel booking submissions against the override.
5. Change minimum, special/bulk fees and a category rate. Verify live quote, submitted server price and saved price snapshot agree; verify old booking totals remain unchanged. Restore the approved rates after testing.
6. Cancel a test booking with a reason. Create a refund request, reject invalid amounts and duplicate requests, approve a request, and record a test-only external reference. Do not transfer real funds. Export date-filtered reports and inspect results, including formula-like text escaping.
7. Create operations, finance, support and viewer accounts; test direct POST requests without the required permission, including legacy admin routes, and ensure customer/worker users cannot access admin URLs. Verify an owner cannot deactivate/demote their own account. Check audit records and ensure secrets are not logged.
8. Search and edit a customer, try deactivation with an active pickup, resolve the booking and verify deactivation prevents sign-in. Repeat v0.2 acceptance checklist and confirm PWA installation on mobile.

## Verification performed

20 unit/template test methods passed, including representative rendering of all 13 new sections under owner and viewer roles (26 render cases). Python compilation and JavaScript syntax checks passed. Existing stylesheet, branding assets, public/customer/worker templates and PWA manifest were byte-for-byte unchanged from v0.2.0. Flask and Psycopg are not installed in the build environment; there was no connected PostgreSQL/Neon or Render environment. Runtime routes, database migration execution, concurrency, browser rendering and live installation remain unverified. Treat this as a release candidate. Do not mark Phase 3 production-complete until staging acceptance tests pass.
