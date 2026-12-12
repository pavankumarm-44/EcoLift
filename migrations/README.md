# v1.0 migration note

Migration `009_final_refinement.sql` adds material price snapshots, cash handover challenges, scoped portal revisions and minimal customer notification controls. Existing records and migration files 001–008 are retained. Startup applies missing migrations automatically. Backup and staging-test before deployment; do not manually edit migration markers or restore over live data.

---

# Database migrations

The startup runner applies SQL files in order and records filename stems in `schema_migrations`. PostgreSQL transactional DDL and a transaction advisory lock serialize startup migrations. Existing `v0.1.0-customer-foundation` marker is preserved. `001_baseline.sql` creates missing baseline tables/columns/indexes and seeds only missing category codes. `002_customer_booking.sql` adds v0.2 columns and tables. No booking/user/address/event rows are deleted; historical category labels and pricing remain in bookings. Paper/plastic/cardboard catalogue entries become inactive and dry_mixed is renamed Dry Waste. Existing configured rates are preserved. Uploaded photos are normalized and stored as PostgreSQL BYTEA, so they survive ephemeral web server filesystems; monitor storage quotas and establish retention policy before production.

Before upgrade: back up Neon or create a staging branch. Never manually reset the database. If v0.2 deployment fails, inspect logs. The previous app can usually run with additive schema, but v0.1 seed logic may rename dry_mixed and the new data will not be visible through old pages. Reverting code alone is not a full data rollback. Restore a pre-release database snapshot/branch only after reviewing loss of post-release changes and obtaining explicit approval; otherwise prefer a forward fix. Do not drop new tables or erase user data. A destructive downgrade is intentionally not automated.

## v0.3.0 admin operations

`003_admin_operations.sql` adds `users.admin_role`, `bookings.vehicle_id`, and six new tables (`fleet_vehicles`, `service_areas`, `slot_overrides`, `operations_settings`, `admin_audit`, `refund_requests`). It is additive; no existing records or prices are deleted. Existing administrator accounts become owners. Existing bookings have no assigned vehicle until dispatch adds one. Environment configuration is the fallback when an override is absent. Back up Neon / test on a branch first. If v0.3 fails, revert the code to the verified v0.2 commit if required, leaving additive tables and columns in place; old code ignores new dispatch fields and settings, so pause booking activity during rollback to avoid conflicting operational rules. Do not drop data or remove migration markers without a reviewed recovery plan. Refund entries are records only, not payment transactions.

## v0.4.0 worker experience

`004_worker_experience.sql` adds nullable acceptance/start timestamps on bookings, four worker tables (`worker_profiles`, `worker_attendance`, `worker_availability`, `worker_attempts`), indexes and a trigger resetting acceptance when assignments/resources or pickup dates change. It preserves existing users, bookings, estimated weights, prices, and earlier migration markers; prior worker history is not fabricated or backfilled. All statements run in the existing transactional migration runner. Back up Neon / use a staging branch first. Existing in-progress jobs can complete through the new verification workflow. If a rollback is needed, pause dispatch/collection updates before reverting to v0.3; its routes do not enforce new attendance/evidence requirements and new attempts are not visible there. Leave the additive schema and migration markers intact; never reset the database. Restore from backup only after reviewing the consequences of losing later records.

## v0.5.0 finance
`005_payments_finance.sql` adds `booking_payments`, `payment_events`, and refund verification fields. Existing manual refund rows retain their original state and are not treated as verified financial transfers. No booking is backfilled as paid. Back up Neon and test the migration on a branch. See PAYMENT_SETUP.md for payment reconciliation and rollback precautions; do not revert during pending financial transactions.

## 006_communications
Adds verification/session fields, account token hashes, rate-limit buckets, communication preferences, email outbox metadata and phone message queue. Existing data retained. Back up and test migration on a Neon branch first. See COMMUNICATION_SETUP.md for rollback and session security.

## 007_logistics

`007_logistics.sql` adds five tables (`logistics_zones`, `logistics_zone_pins`, `booking_locations`, `worker_live_locations`, `logistics_alerts`), optional zone foreign keys on users and vehicles, and a booking trigger that clears pickup coordinates on address change and revokes location sharing on reassignment or job closure. No historic locations are backfilled. All existing booking, payment, notification, pricing and identity data remains unchanged. Back up Neon and test this transactional migration on a staging branch. If reverting to v0.6, pause dispatch and revoke/delete current live-location rows first; old code cannot enforce or display the new zone/GPS rules. Leave migration markers and other additive tables in place. See LOGISTICS_SETUP.md for the scope, retention and acceptance checklist.

## 008_sustainability_security

Adds recycling partners, emissions factors, material movements, persistent login throttling, sanitized operational errors and privacy requests; adds a non-unique index for active duplicate-booking lookup. No historic pickup is marked recycled, no emissions factors are seeded, no customer or finance data is deleted. Existing v0.7 tables are included; 007 applies first if coming from v0.6. Startup health now requires 008. See SECURITY_SETUP.md for backup, restore, retention and acceptance instructions.
