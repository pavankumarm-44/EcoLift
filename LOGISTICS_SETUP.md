# EcoLift v0.7.0 — Logistics and automation

Baseline GitHub `main`: `1fcb9cd5afaec7aa0e640387b33c5b171a86f3d2` (v0.6.0). All files changed in that commit and the compared core files matched the v0.6 full ZIP. The original v0.2 visual identity, public landing, authentication, customer dashboard, shared CSS, logo and icons remain intact. The new pages reuse the current design and add scoped table styling. No GitHub push was made. No new dependencies or API keys are required. There is no simulated tracking or route data.

## Deploy

1. Back up Neon and ideally create a staging database branch. Test there with synthetic users/bookings. Keep existing Render `DATABASE_URL`, `SECRET_KEY` and provider settings. Do not expose `.env` or secrets. Do not reset the database.
2. Extract the full ZIP into a local Git working directory root; preserve `.git`, `.env` and private data, remove obsolete tracked files if present, and keep `app.py`, `requirements.txt`, `templates`, `static`, `migrations` and `tests` at their correct locations. Commit and push to `main` yourself.
3. Render uses the existing `pip install -r requirements.txt` and `gunicorn --bind 0.0.0.0:$PORT --workers 2 --threads 2 --timeout 60 app:app`. The existing startup runner applies migration `007_logistics` transactionally. Check Render logs and `/health`, `/health/db` (both should be 200 with version `0.7.0`). HTTPS is required for device geolocation in supported browsers.

## Admin setup and route planning (L01/L02/L05/L06)

Sign in as Owner or Operations and open **Admin → Logistics & route planning** (`/admin/logistics`).

- Create a named zone and enter actual depot latitude/longitude from a verified map location. Assign enabled service PIN codes to the zone; service coverage still uses the existing Service Areas configuration. A PIN belongs to at most one logistics zone. Zones start empty; existing service PINs, users and vehicles are not automatically reassigned.
- Assign active workers and fleet vehicles to that zone. One home zone per worker/vehicle. Existing manual dispatch remains available and may override zone assignment. The automatic engine only uses resources assigned to the selected active zone.
- Open an individual booking's **Pickup tracking & ETA** link as Owner/Operations. Verify the actual pickup address against a map/customer before entering coordinates and checking the confirmation checkbox. Address edits invalidate the saved pin automatically. No geocoder guesses a household coordinate from the PIN code. Links to Google Maps open externally; opening one shares the relevant coordinate with Google. No background map requests or embedded third-party tracking.
- Select date and zone. The planning screen orders pinned, confirmed/assigned/in-progress jobs from the depot using nearest-neighbour distance inside each booked slot, with earlier slots first. The coordinate overview is a schematic (not a street map), and each stop has an external map pin and road-directions link. Missing pins appear separately. It is a zone-level planning suggestion, not a global optimum, actual road-distance calculation, multi-vehicle schedule, or automatic change to customer time windows.
- Click **Auto-dispatch confirmed jobs** and confirm. The engine checks active zone, serviceable PIN, a still-upcoming slot, worker active/availability, vehicle available/capacity and same-date/slot conflicts (including completed pickups). It chooses the least-loaded eligible worker and smallest sufficient vehicle with stable tie-breakers. In v1.0, multiple bookings may share a worker and its assigned vehicle within a slot. The default limit is five jobs per worker/slot (configurable via WORKER_MAX_PICKUPS_PER_SLOT, 1–20); aggregate vehicle estimated weight is checked. The heuristic does not guarantee route feasibility, travel time or actual loaded weight. Confirmed jobs without eligible resources remain unassigned for manual review. Requested/special/bulk jobs still require existing admin review before confirmation. No unattended dispatch runs unless the administrator starts the batch. The operation uses the existing global transactional advisory lock, audit log, timeline and notifications.

## Consent-based GPS and ETA (L03/L04)

1. Worker signs in, accepts the assigned pickup, checks in, starts the collection on the scheduled date, and opens **Pickup tracking & optional GPS**.
2. Read and check the consent statement, then Start sharing. Allow the browser's location permission. Device readings are submitted approximately every 25 seconds while the page is visible. Location is not requested automatically or in the background. The server verifies the active assignment, active shift, role, CSRF token, consent token, sample timestamp and coordinate bounds; accuracy over 1 km is rejected. Browser coordinates are device-reported and are not independently tamper-proof.
3. The admin sees fresh reported position links; the customer sees only an estimated travel-time range and capture timestamp, not the worker's exact position. The tracking page checks for fresh data about every 20 seconds when visible. Missing pins, unshared/stale samples or errors show unavailable rather than fabricated location/ETA. The admin list is a snapshot with a refresh link. The ETA uses haversine straight-line distance × 1.4 and assumed 15–30 km/h with accuracy allowance; it is approximate, not traffic-aware, not a road-routing calculation or guaranteed arrival. The scheduled window is unchanged.
4. Stop sharing, switch away from the page, or finish the collection. Only one current sample per worker is stored, not a movement history. Stop/page-hide attempts immediate removal; network failures may delay it. Sharing expires at most two hours after start, and samples older than two minutes are not served as live. The trigger clears data on closure/reassignment or address/time changes. Expired or ten-minute-idle rows are pruned when new location updates or the alert scan runs. For reliable retention even on quiet days, schedule the CLI scan below. Existing database backups may retain data under your backup policy. Document worker consent and retention obligations before live use.

## Fleet and analytics (L07/L08)

The logistics console shows seven pickup dates ending on the selected date. Fleet utilization uses distinct booked slots in assigned/in-progress/completed records divided by a nominal 35 slots per vehicle; the displayed vehicle status is current, not historical. This is booked-slot utilization, not actual driving hours or fuel use. Collection statistics separate booking estimates from measured completed weights in worker attempts. No historic values or weights are invented.

## Operational alerts (L09)

Click **Scan now** to detect overdue pickups, near-term confirmed unassigned pickups, missing active zones, missing pickup pins, and active bookings without an available vehicle. Newly detected issues create one active record per booking/type and notify Owner/Operations through the existing notification system; resolved issues are closed when scanned. Repeated scans do not duplicate an unresolved alert. External notification delivery remains subject to v0.6 configuration. This is on-demand without a scheduler. For unattended checks and GPS retention cleanup, configure a separate authenticated server-side scheduled job (for example, every 5 minutes) with the same app code and database environment:

```sh
flask --app app scan-logistics
```

If using an external scheduler, it needs a trusted runtime with the database and environment variables, not a public unauthenticated HTTP endpoint. For external messages, also run the existing communication queue commands documented in COMMUNICATION_SETUP.md. Render plan/scheduler costs may apply.

## Acceptance checklist (staging before live use)

- Verify migration marker `007_logistics` exists and historical bookings/payments/notifications still work. No data deletion except intentional ephemeral GPS cleanup.
- Create two zones with real depot pins, configure active PINs, workers, available and maintenance vehicles, and confirmed jobs (including an oversized job, a busy slot and an unavailable worker). Verify the engine assigns only eligible jobs, avoids duplicates when rerun/concurrently submitted, and leaves exceptions for manual review. Check worker and customer notifications and audit records. Verify requested bookings are not auto-confirmed.
- Set a confirmed coordinate, check map and road links, route ordering by slot and distance, then modify the booking address to ensure the old pin is cleared. Check missing-coordinate jobs are not shown as mapped.
- Use a real mobile device on HTTPS: deny permission (no location); consent and allow (fresh reading), compare actual map pin/accuracy; customer sees only ETA range. Stop, hide page, lose connectivity, wait for stale expiry, complete/reassign and verify that location is unavailable. A second customer/other worker must be denied access to the tracking and location endpoints; Finance, Support, Viewer must be denied dispatch and exact worker position access. Test CSRF, session expiration and malformed coordinates.
- Confirm no stale positions are shown on refresh, no simulated data, and no ETA for missing pins. Run `scan-logistics` twice and verify no duplicate active alerts; resolve an issue and scan again. Check fleet and measured-weight counts against known staging data.
- Regression: customer registration, address, booking, edit/cancel, admin and worker flows, test-mode online and cash verification, communications and mobile PWA. Validate on actual mobile browsers.

Rollback: pause dispatch and GPS use, expire/remove worker live-location rows with authorized database administration, revert source if necessary and keep additive schema/migration markers. Preserve new operational/financial data. Old source does not enforce zone or location privacy controls. Never drop the database or restore over newer data without explicit review.
