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
