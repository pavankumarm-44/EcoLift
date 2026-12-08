# EcoLift v0.1.0 — Customer foundation and waste catalogue

## Four feature sets delivered in this package

1. FS1 — C01 Customer profile management: edit customer name, email and phone.
2. FS2 — C02/C03 Multiple addresses and address management: add, edit, soft-delete, set default, save label/recipient/phone/address lines/landmark/city/state/PIN and validate serviceability.
3. FS3 — B01 Detailed waste categories: plastic, paper, cardboard, metal, glass, e-waste, organic, dry mixed, wet mixed and bulky categories with descriptions and handling notes.
4. FS4 — B04 Collection instructions: gate/access, floor/apartment and special instructions saved on bookings and visible to admin and assigned worker.

## Files to replace

- `.env.example`
- `.gitignore`
- `README.md`
- `app.py`
- `database.py`
- `render.yaml`
- `requirements.txt`
- `templates/admin.html`
- `templates/auth.html`
- `templates/base.html`
- `templates/book.html`
- `templates/customer_dashboard.html`
- `templates/error.html`
- `templates/index.html`
- `templates/worker.html`
- `static/css/main.css`
- `static/js/main.js`

## New files

- `.python-version`
- `RELEASE_NOTES.md`
- `migrations/README.md`
- `templates/profile.html`
- `templates/addresses.html`
- `templates/address_edit.html`

## Preserved files/folders

- `instance/.gitkeep`

## Database impact

Additive schema only. Existing users and booking data are retained. The app adds customer phone, saved addresses, a waste catalogue, and nullable booking address/instruction fields. Review the Neon database after deployment; do not delete or recreate it.

## Validation performed for this package

- Python source files parsed successfully with Python AST.
- Full runtime, database integration, and browser tests were not run in this environment because Flask/Psycopg runtime packages and a connected Neon test database are not available here. The release must be validated on Render/Neon using the acceptance checklist before being marked complete.
