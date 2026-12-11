-- Additive final release. No legacy records are treated as recycled or paid.
CREATE TABLE IF NOT EXISTS recycling_partners (
 id BIGSERIAL PRIMARY KEY, name VARCHAR(120) UNIQUE NOT NULL, facility VARCHAR(200) NOT NULL,
 reference VARCHAR(150), is_active BOOLEAN NOT NULL DEFAULT true, created_at TIMESTAMPTZ NOT NULL DEFAULT now());
CREATE TABLE IF NOT EXISTS impact_factors (
 material VARCHAR(40) NOT NULL REFERENCES waste_categories(code), destination VARCHAR(20) NOT NULL CHECK(destination IN ('recycled','reused','composted')),
 kg_co2e_per_kg NUMERIC(12,5) NOT NULL CHECK(kg_co2e_per_kg>=0 AND kg_co2e_per_kg<=1000), source VARCHAR(500) NOT NULL,
 PRIMARY KEY(material,destination));
CREATE TABLE IF NOT EXISTS material_movements (
 id BIGSERIAL PRIMARY KEY, booking_id BIGINT NOT NULL REFERENCES bookings(id), material VARCHAR(40) NOT NULL REFERENCES waste_categories(code),
 weight_kg NUMERIC(9,2) NOT NULL CHECK(weight_kg>0 AND weight_kg<=1000), destination VARCHAR(20) NOT NULL CHECK(destination IN ('recycled','reused','composted','landfill','other')),
 partner_id BIGINT REFERENCES recycling_partners(id), reference VARCHAR(150) NOT NULL, recorded_by BIGINT NOT NULL REFERENCES users(id),
 factor_snapshot NUMERIC(12,5), factor_source VARCHAR(500), recorded_at TIMESTAMPTZ NOT NULL DEFAULT now(),
 voided_at TIMESTAMPTZ, voided_by BIGINT REFERENCES users(id), void_reason VARCHAR(500),
 CHECK(destination NOT IN ('recycled','reused','composted') OR partner_id IS NOT NULL),
 CHECK((factor_snapshot IS NULL AND factor_source IS NULL) OR (factor_snapshot>=0 AND factor_source IS NOT NULL)));
CREATE INDEX IF NOT EXISTS material_movements_booking_idx ON material_movements(booking_id) WHERE voided_at IS NULL;
CREATE TABLE IF NOT EXISTS login_limits (
 bucket CHAR(64) PRIMARY KEY, hits INTEGER NOT NULL CHECK(hits>=0), window_start TIMESTAMPTZ NOT NULL DEFAULT now());
CREATE TABLE IF NOT EXISTS operational_errors (
 id BIGSERIAL PRIMARY KEY, request_id CHAR(32) NOT NULL, endpoint VARCHAR(100) NOT NULL, error_type VARCHAR(100) NOT NULL, created_at TIMESTAMPTZ NOT NULL DEFAULT now());
CREATE INDEX IF NOT EXISTS operational_errors_date_idx ON operational_errors(created_at DESC);
CREATE TABLE IF NOT EXISTS privacy_requests (
 id BIGSERIAL PRIMARY KEY,user_id BIGINT NOT NULL REFERENCES users(id),kind VARCHAR(20) NOT NULL CHECK(kind IN ('access','correction','deletion')),
 status VARCHAR(20) NOT NULL DEFAULT 'requested' CHECK(status IN ('requested','reviewing','resolved','rejected')),
 note VARCHAR(500) NOT NULL DEFAULT '', resolution VARCHAR(1000), reviewed_by BIGINT REFERENCES users(id),
 created_at TIMESTAMPTZ NOT NULL DEFAULT now(), updated_at TIMESTAMPTZ NOT NULL DEFAULT now());
CREATE UNIQUE INDEX IF NOT EXISTS privacy_requests_one_open_idx ON privacy_requests(user_id,kind) WHERE status IN ('requested','reviewing');
CREATE INDEX IF NOT EXISTS bookings_active_duplicate_lookup ON bookings(customer_id,address_id,pickup_date,slot,waste_type) WHERE status IN ('requested','confirmed','assigned','in_progress');
