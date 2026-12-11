# EcoLift v0.2.1 — Original-style UI refresh

**You book. We collect.** Flask / Jinja2 / vanilla HTML, CSS and JavaScript / Psycopg 3 / Neon PostgreSQL / Gunicorn / Render.

Source baseline: GitHub `pavankumarm-44/EcoLift`, `main`, commit `e3b565c87ac7000021dfa59275cebe1acb21db20` (v0.2.0). The prior clean-root package was used; app.py, database.py, main.css and base.html blob hashes were matched to that commit before editing. Visual reference: v0.1.0 commit `428a58637a84a46c59b95e7526da0b73245069d0`. No database schema changes or booking logic changes in this update.

## Deploy using Git and Render

1. Back up the Neon database before deployment. Prefer a Neon branch/staging database for the first test. Do not reset or delete existing data.
2. Extract this ZIP into a separate temporary directory. In your existing Git working copy, preserve `.git`, local `.env` and any private local data. Remove old tracked project files (including any nested duplicate source folders), then copy the entire extracted root contents into the Git root. Check that `app.py`, `database.py`, `booking_rules.py`, `templates/`, `static/`, `migrations/` and `tests/` are directly under that root. Run `git add -A`, review `git status`, commit as `Release v0.2.1 - Restore original UI`, and push to main. Never upload real secrets.
3. On Render, verify your web service tracks `main`, uses `pip install -r requirements.txt` as build command and `gunicorn --bind 0.0.0.0:$PORT --workers 2 --threads 2 --timeout 60 app:app` as start command. Existing services may require updating settings manually; `render.yaml` is the intended configuration.
4. Keep the existing `DATABASE_URL`, `BOOTSTRAP_ADMIN_EMAIL`, `BOOTSTRAP_ADMIN_PASSWORD`, `SERVICE_PINCODES` and `BOOKING_CAPACITY_PER_SLOT`. Ensure `SECRET_KEY` is a persistent high-entropy secret at least 32 characters; generate a new one if the old value is weak. Changing it invalidates current login sessions. Keep `SESSION_COOKIE_SECURE=true` on Render. No secret values should be committed.
5. Deploy. Startup automatically runs numbered additive migrations in a single transaction under a PostgreSQL advisory lock. Startup fails if migration fails instead of serving an incompatible schema.
6. Visit `/health` (version `0.2.1`) and `/health/db` (connected, migration applied). Test the acceptance checklist below before moving to v0.3.

## Optional settings

Use Render environment variables, not GitHub secrets in source files. Defaults: minimum booking INR 99, special fee INR 50, bulk fee INR 100; estimated conversions 5 kg/bag and 0.2 kg/litre. These are prototype assumptions, not approved business tariffs or measured densities. Override via `MINIMUM_BOOKING_VALUE`, `SPECIAL_SERVICE_FEE`, `BULK_SERVICE_FEE`, `ESTIMATED_KG_PER_BAG`, `ESTIMATED_KG_PER_LITRE`. Existing catalogue rates are preserved; the Dry Waste group uses the existing dry_mixed rate. Verify rates and service PIN coverage before real customers use the application.

In-app alerts are stored immediately. Email uses a durable outbox with five delivery attempts. Set `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD`, `SMTP_FROM` for a real mail service and confirm connectivity from your Render plan. `SMTP_AUTO_SEND=true` attempts one queued email after a successful notification-generating request; otherwise use the admin 'Send queued emails' button or run `flask --app app send-emails` periodically in a suitable worker/scheduler. Email delivery is not verified in this build; failed messages remain recorded for investigation. SMTP delivery may be delayed, and an interrupted SMTP/database transaction can result in a duplicate message.

## Install on mobile

- Android: visit your HTTPS Render URL in Chrome, tap **Install app** or browser menu > Install app / Add to Home screen.
- iOS: open the HTTPS URL in Safari, tap Share > Add to Home Screen; enable Open as Web App if offered.
- Desktop: use the install prompt/menu in a supporting browser.
- Installation depends on browser support and HTTPS. This is a PWA, not a native APK/IPA or app-store release. The service worker caches only public assets and an offline notice. Bookings, logins, photos and customer data require an internet connection and are not cached offline.

## What is included

All C01–C12 and B01–B10 feature IDs are represented in the implementation; acceptance testing is still pending. See RELEASE_NOTES.md and ROADMAP.md. The header logo is an HTML element styled using CSS and a cropped WebP of the provided artwork to maintain visual fidelity. The SVG favicon embeds the cropped original truck icon as a PNG; it is not a hand-redrawn vector. App icons are PNG at 192 and 512 pixels plus Apple touch icon. The logo and icon use the supplied designs, with surrounding whitespace cropped.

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

Use Python 3.12, install `pip install -r requirements.txt`, configure a staging PostgreSQL DATABASE_URL and a persistent SECRET_KEY; set `SESSION_COOKIE_SECURE=false` only for local HTTP testing. Run `python app.py`. No npm or Node build step required. Run `python -m unittest discover -s tests -v`.

## Verification performed

13 automated pricing, recurrence, slot-cutoff and template-render tests passed. All Python sources compiled and JS syntax checked. Templates compiled and representative fixtures rendered with Jinja2 StrictUndefined. Chromium navigation was blocked by environment policy, so visual/browser and PWA install tests could not be completed. Flask/Psycopg runtime packages and a connected Neon database were unavailable, so SQL execution, migrations, Flask routes, real email and end-to-end workflow have not been verified. Do not call this release production-ready until staging tests pass.
