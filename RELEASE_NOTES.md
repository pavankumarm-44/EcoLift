# EcoLift v0.2.1 — Original-style UI refresh

- Restore the v0.1 light forest-green landing page, CSS truck illustration, typography direction, pill buttons, dark service section and split authentication layout.
- Restore light dashboard headings, numbered account links and desktop booking history table (stacked rows on narrow screens). Retain all v0.2 booking, support, notification and administration controls.
- Add original app-install showcase and FAQ inspired by the service presentation of zerobin.in. No ZeroBin assets, affiliations, rewards, GPS or rapid-pickup claims are used.
- Keep the original supplied EcoLift logo, SVG favicon and mobile icon assets byte-for-byte.
- Use system font fallbacks if Manrope / DM Sans are not installed; no external font requests are made under the current CSP.
- Bump app version, manifest colors and service-worker static cache version. No changes to booking logic, database.py, SQL migrations, dependencies or deployment commands.

## Changed files
`app.py` (version only), `templates/base.html`, `templates/index.html`, `templates/customer_dashboard.html`, `templates/auth.html`, `static/css/main.css`, `static/sw.js`, `static/manifest.webmanifest`, `README.md`, `RELEASE_NOTES.md`.

## Verification
13 existing unit/template tests passed; Python and JavaScript syntax checks passed. Headless Chromium isolated HTML fixtures: 55 page/viewport combinations at 320, 375, 768, 1024 and 1440 px, with no document horizontal overflow or uncaught JS errors. Mobile menu, install help and quote display exercised with mock data. Live browser navigation was blocked by the environment, so this was not an end-to-end Flask/Neon/Render test. No live mobile PWA installation or email verification.

## Deployment
Full replacement archive with files directly at ZIP root. Preserve .git, .env and private local files. Check `/health` reports 0.2.1; check `/health/db` returns connected; then exercise existing booking and admin/worker flows. Rollback: redeploy the previous working commit. No new schema changes. Do not mark v0.2 accepted until deployment and live testing pass. Next planned feature release remains v0.3.

---

# EcoLift v0.2.0 release candidate

Baseline commit: 428a58637a84a46c59b95e7526da0b73245069d0. This complete replacement package is prepared for user-managed GitHub upload. No repository changes were pushed by the assistant.

## Feature coverage — Phase 1 + 2

| IDs | Implementation |
|---|---|
| C01 | Edit profile |
| C02, C03 | Multiple address CRUD, default, serviceability and soft delete |
| C04 | Date picker, availability API, server slot capacity + IST cutoff |
| C05, C06, B10 | Reschedule, cancel and modify before collection; release old assignment |
| C07 | Stored events + timeline polling every 20 seconds while page visible |
| C08 | Booking details, price snapshot, collection instructions, photos and series |
| C09 | Download service invoice PDF for completed pickups; not tax invoice or proof of payment |
| C10 | Completed-pickup feedback (1–5 stars) |
| C11 | Customer tickets + admin replies |
| C12 | In-app booking notifications + persistent SMTP outbox; real delivery requires configuration |
| B01 | Dry Waste groups paper, plastic, cardboard; historic records preserved |
| B02 | kg/bags/litres estimates with configurable conversion |
| B03 | Up to 3 photos, 4 MB each; normalized JPEG in PostgreSQL; permission-checked serving |
| B04 | Gate/floor/special instructions |
| B05, B06 | Server-calculated category/quantity/service charge + configurable minimum |
| B07 | Special handling and eligibility review before confirmation |
| B08 | Daily/weekly/monthly series, 2–12 occurrences, all-or-nothing capacity reservation |
| B09 | Bulk request up to estimated 1000 kg, subject to eligibility review |

PWA install flow, manifest, service worker, mobile/desktop responsive CSS, supplied logo and favicon. In-app notification centre does not include SMS, WhatsApp, push notifications or actual payment integration; these belong to future phases.

## Files to replace

`.env.example`, `.gitignore`, `.python-version`, `README.md`, `RELEASE_NOTES.md`, `app.py`, `database.py`, `requirements.txt`, `render.yaml`, `migrations/README.md`, all existing `templates/*.html`, `static/css/main.css`, `static/js/main.js`. Preserve `instance/.gitkeep`.

## New files

`booking_rules.py`, `ROADMAP.md`, `migrations/001_baseline.sql`, `migrations/002_customer_booking.sql`, `templates/macros.html`, `templates/booking_detail.html`, `templates/support.html`, `templates/notifications.html`, `static/manifest.webmanifest`, `static/sw.js`, `static/offline.html`, `static/icons/brand-logo.webp`, `static/icons/favicon.svg`, `static/icons/app-192.png`, `static/icons/app-512.png`, `static/icons/apple-touch-icon.png`, `tests/test_booking_rules.py`, `tests/test_templates.py`.

## Validation

13 unit and template tests passed; Python/Jinja/JS syntax checks passed. Browser navigation restricted by environment; no live database, Flask route, SMTP or installation verification. This is a release candidate, not a verified production deployment. See README acceptance checklist.
