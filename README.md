# EcoLift

**You book. We collect.** A responsive Flask web application for scheduled doorstep waste collection.

## What's included in this first working release

- Public marketing landing page and responsive UI.
- Customer registration/sign-in and customer booking dashboard.
- Booking requests with category-based server-side INR pricing, pincode allowlist, date window and time slots.
- PostgreSQL persistence, slot-capacity serialization and idempotency protection.
- Admin operations dashboard: review, confirm, assign or reject requests; create worker accounts.
- Worker portal: view assigned jobs, start and complete collections.
- Password hashing, signed sessions, CSRF protection, role checks and parameterized SQL.
- `/health` and `/health/db` endpoints.

## Stack

Flask + Jinja2 + vanilla JavaScript/CSS, Psycopg 3, Neon PostgreSQL, Gunicorn, Render.

## Browser-only setup

1. Unzip this folder.
2. Upload the `EcoLift` folder contents to your GitHub repository. The repository root must contain `app.py`, `database.py`, `requirements.txt`, `render.yaml` and the `templates/` and `static/` folders.
3. Commit to the `main` branch.
4. Create a Neon PostgreSQL project and copy its pooled or direct connection string. Use the connection string supplied by Neon; ensure SSL is enabled (`sslmode=require`).
5. In Render, create **New → Web Service**, connect `pavankumarm-44/EcoLift`, choose branch `main`, runtime **Python 3**, and add the environment variables below.
6. Render build command: `pip install -r requirements.txt`
7. Render start command: `gunicorn --bind 0.0.0.0:$PORT app:app`
8. Deploy. Visit `/health` and `/health/db`.

## Render environment variables

| Key | Required | Value |
|---|---|---|
| `DATABASE_URL` | Yes | Neon connection string, with `sslmode=require` |
| `SECRET_KEY` | Yes | Long random secret; do not commit or share it |
| `SESSION_COOKIE_SECURE` | Yes | `true` for HTTPS production |
| `BOOTSTRAP_ADMIN_EMAIL` | First setup | Admin email you control |
| `BOOTSTRAP_ADMIN_PASSWORD` | First setup | Temporary strong password, at least 10 characters |
| `BOOKING_CAPACITY_PER_SLOT` | No | `12` by default |
| `SERVICE_PINCODES` | No | Comma-separated serviceable PIN codes; default is a starter Bengaluru list |
| `SERVICE_NAME` | No | `EcoLift` |

**Admin bootstrap:** Set both bootstrap variables for the first deployment. The app creates the admin account if that email does not exist. Sign in, then remove `BOOTSTRAP_ADMIN_PASSWORD` from Render and redeploy. Changing the bootstrap password variable later does not reset an existing account.

## Neon database

The app creates its initial tables on startup using `CREATE TABLE IF NOT EXISTS`. You can also inspect the database in Neon SQL Editor:

```sql
SELECT id, name, email, role, created_at FROM users ORDER BY id;
SELECT id, customer_id, pickup_date, slot, status, price_inr FROM bookings ORDER BY id DESC;
SELECT * FROM booking_events ORDER BY created_at DESC;
```

Never place `DATABASE_URL` in frontend code, GitHub, screenshots or chat.

## Demo / prototype limitations to be explicit about

- The default PIN-code allowlist and per-category prices are starter configuration, not a verified live service-area or commercial tariff. Update `SERVICE_PINCODES` and the rates in `app.py` before accepting real customers.
- No real payments, SMS/WhatsApp notifications, maps, live GPS, ETA, route optimization, customer cancellation workflow or external waste-vendor integrations.
- Booking amount is an estimate. No payment is collected.
- Capacity is a simple per-slot count; operational serviceability, fleet/vehicle capacity, holidays and weight/category-specific capacity need the next iteration.
- The admin bootstrap and initial schema setup are suitable for this starter release; production hardening, migrations, monitoring, rate limiting, backup policy and formal privacy/legal content remain future work.
- Render free services may sleep and have cold starts. Do not treat this as a guaranteed always-on production service.

## Daily development approach

Keep `main` deployable. For each daily increment: define acceptance criteria, implement one feature, test customer/admin/worker flows, commit, allow Render auto-deploy, then verify the live app and database. Add automated tests and schema migrations before expanding into higher-risk operational features.

## Current release

Version: `0.1.0` — functional starter MVP. This is a working foundation, not a claim that every advanced feature in the full EcoLift roadmap is complete.
