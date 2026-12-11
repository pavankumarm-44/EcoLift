-- Additive only; existing bookings, users, prices and migrations remain intact.
ALTER TABLE users ADD COLUMN IF NOT EXISTS admin_role VARCHAR(20) NOT NULL DEFAULT 'owner' CHECK(admin_role IN ('owner','operations','finance','support','viewer'));
CREATE TABLE IF NOT EXISTS fleet_vehicles (
 id BIGSERIAL PRIMARY KEY, registration VARCHAR(30) UNIQUE NOT NULL, label VARCHAR(100) NOT NULL,
 capacity_kg NUMERIC(9,2) NOT NULL CHECK(capacity_kg>0), status VARCHAR(20) NOT NULL DEFAULT 'available' CHECK(status IN ('available','maintenance','inactive')),
 created_at TIMESTAMPTZ NOT NULL DEFAULT now());
ALTER TABLE bookings ADD COLUMN IF NOT EXISTS vehicle_id BIGINT REFERENCES fleet_vehicles(id);
CREATE INDEX IF NOT EXISTS bookings_vehicle_idx ON bookings(vehicle_id,pickup_date,slot);
CREATE TABLE IF NOT EXISTS service_areas (pincode VARCHAR(6) PRIMARY KEY, label VARCHAR(100) NOT NULL, is_active BOOLEAN NOT NULL DEFAULT true);
CREATE TABLE IF NOT EXISTS slot_overrides (pickup_date DATE NOT NULL, slot VARCHAR(30) NOT NULL, capacity INTEGER NOT NULL CHECK(capacity BETWEEN 0 AND 500), PRIMARY KEY(pickup_date,slot));
CREATE TABLE IF NOT EXISTS operations_settings (key VARCHAR(40) PRIMARY KEY, value NUMERIC(10,2) NOT NULL CHECK(value>=0));
CREATE TABLE IF NOT EXISTS admin_audit (id BIGSERIAL PRIMARY KEY, actor_id BIGINT REFERENCES users(id), action VARCHAR(80) NOT NULL, target VARCHAR(100) NOT NULL, created_at TIMESTAMPTZ NOT NULL DEFAULT now());
CREATE INDEX IF NOT EXISTS admin_audit_date_idx ON admin_audit(created_at DESC);
CREATE TABLE IF NOT EXISTS refund_requests (id BIGSERIAL PRIMARY KEY, booking_id BIGINT NOT NULL UNIQUE REFERENCES bookings(id), amount NUMERIC(10,2) NOT NULL CHECK(amount>0), reason VARCHAR(500) NOT NULL, status VARCHAR(20) NOT NULL DEFAULT 'requested' CHECK(status IN ('requested','approved','rejected','recorded')), external_reference VARCHAR(150), created_by BIGINT REFERENCES users(id), updated_by BIGINT REFERENCES users(id), created_at TIMESTAMPTZ NOT NULL DEFAULT now(), updated_at TIMESTAMPTZ NOT NULL DEFAULT now());
