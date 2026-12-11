# EcoLift v0.3.0 — Phase 3 release candidate

Baseline: GitHub `main` commit `8de9b706f44d13c8864587382298f9055cc08439`. Core files and v0.2.0 UI hashes matched the local package. Full source replacement; no `.git` or secrets included. No commits pushed.

| Feature | Implementation |
|---|---|
| A01 | Operations dashboard with booking, worker, fleet and refund metrics |
| A02 | Date/status/customer/PIN filtered booking queue and existing detail links |
| A03 | Manual dispatch and reassignment of workers and optional vehicles; conflict checks |
| A04 | Vehicle registration, capacity, availability and maintenance states |
| A05 | Worker creation, profile editing and activation/deactivation |
| A06 | Persistent service PIN configuration enforced during booking and address changes |
| A07 | Date/time slot capacity overrides and closure; existing reservation protection |
| A08 | Category rates and minimum/special/bulk fee overrides; server-authoritative pricing |
| A09 | Cancel/reject actions with reasons and filtered cancellation history |
| A10 | Manual refund request, approval, rejection and external reference recording (no money moved) |
| A11 | Owner, operations, finance, support and read-only viewer roles; server-side write authorization |
| A12 | Persistent audit of administrative changes and email dispatch attempts |
| A13 | Date-filtered booking totals and CSV export (booking value, not realized revenue) |
| A14 | Customer account search, contact editing and controlled activation/deactivation |

## New files

- `admin_operations.py`, `admin_rules.py`
- `migrations/003_admin_operations.sql`
- `templates/admin_operations.html`
- `tests/test_admin_rules.py`

## Changed files

- `app.py`, `booking_rules.py`: version, operation settings, permission enforcement, dispatch, audit, migration readiness.
- `templates/admin.html`: operations entry point and permission-aware action controls.
- `static/sw.js`: cache version only.
- `tests/test_templates.py`: updated fixtures.
- `README.md`, `RELEASE_NOTES.md`, `migrations/README.md`: updated release guidance.

All existing customer/public/worker UI, CSS, logo and manifest unchanged. All v0.2 files retained. New admin pages reuse existing styles. No new dependencies or secret variables. 20 unit/template methods passed; no live Flask/PostgreSQL/browser deployment test. See README for manual acceptance checklist and limitations.
