# EcoLift v0.1.0 — Customer foundation and waste catalogue

**You book. We collect.** Responsive Flask application for scheduled doorstep waste collection.

## v0.1 scope — all four feature sets

- **FS1 / C01:** Customer profile editing (name, email, phone).
- **FS2 / C02–C03:** Multiple saved addresses with label, recipient, phone, street, locality, landmark, city, state, PIN code, default selection, and soft deletion.
- **FS3 / B01:** Detailed configurable waste catalogue seeded with plastic, paper, cardboard, metal, glass, e-waste, organic, dry mixed, wet mixed and bulky categories.
- **FS4 / B04:** Gate/access, floor/apartment and special collection instructions saved with the booking and displayed to admin/assigned worker.

## Stack

Flask + Jinja2 + vanilla JavaScript/CSS, Psycopg 3, Neon PostgreSQL, Gunicorn, Render.

## Browser-only deployment

1. Extract the ZIP. Its root contains `app.py`, `database.py`, `requirements.txt`, `render.yaml`, `.python-version`, `templates/` and `static/`.
2. Upload the complete extracted folder contents to the root of `pavankumarm-44/EcoLift` on GitHub and commit to `main`.
3. Keep the existing Render service connected to `main`; automatic deployment is enabled.
4. Render build command: `pip install -r requirements.txt`.
5. Render start command: `gunicorn --bind 0.0.0.0:$PORT app:app`.
6. Keep your existing `DATABASE_URL`, `SECRET_KEY`, `SESSION_COOKIE_SECURE`, `BOOTSTRAP_ADMIN_EMAIL`, `BOOTSTRAP_ADMIN_PASSWORD`, `SERVICE_NAME` and `BOOKING_CAPACITY_PER_SLOT` environment variables. Do not expose their values.
7. Optional `SERVICE_PINCODES` is a comma-separated allowlist. The starter defaults are Bengaluru PIN codes; confirm and configure actual service coverage before real bookings.

## Database upgrade and preservation

On startup, `database.py` runs additive, idempotent schema statements. It adds `users.phone`, creates `customer_addresses` and `waste_categories`, and adds nullable address/instruction columns to existing bookings. It does not drop existing tables or delete existing customers/bookings. Existing waste category rows and bookings remain intact. Seeded waste catalogue descriptions/handling notes are refreshed on startup, while configured rate values are preserved on conflict.

The `schema_migrations` table records this release marker. This starter migration runner is intentionally additive; later releases should move to explicit reviewed SQL migration files before destructive/complex schema changes.

## Tests after deployment

- `/health` should return `status: ok` and version `0.1.0`.
- `/health/db` should return `status: ok` and `database: connected`.
- Register/login as a test customer.
- Open Profile, update name/email/phone, sign out/in and verify persistence.
- Add Home and Office addresses using configured service PIN codes; set a default; remove a non-default address.
- Create a booking using a saved address, choose a waste category, enter access/floor/special instructions, and submit.
- Verify admin booking queue and assigned worker view show the collection instructions.
- Verify existing admin and worker login/booking workflows still work.

## Limitations

- Address deletion is a soft delete; historical bookings retain their address snapshot.
- The category rates are prototype configuration and not approved commercial tariffs. Admin pricing management is a later phase.
- E-waste and other restricted/special materials require human eligibility review. No hazardous waste is accepted through this standard booking form.
- No payments, image upload, notifications, maps, GPS or ETA are included in v0.1; they belong to later releases.
- Render free services may sleep and have cold starts. This is not a guaranteed always-on production service.

## Version

`0.1.0` — Customer foundation and waste catalogue. This release does not claim completion of Phases 1 or 2; v0.2–v0.4 complete the remaining planned feature IDs.
