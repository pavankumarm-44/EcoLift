-- Additive operational geography; no fake coordinates and no change to historic booking prices.
CREATE TABLE IF NOT EXISTS logistics_zones (
 id BIGSERIAL PRIMARY KEY, name VARCHAR(100) NOT NULL UNIQUE,
 depot_lat DOUBLE PRECISION NOT NULL CHECK(depot_lat BETWEEN -90 AND 90),
 depot_lon DOUBLE PRECISION NOT NULL CHECK(depot_lon BETWEEN -180 AND 180),
 is_active BOOLEAN NOT NULL DEFAULT true, created_at TIMESTAMPTZ NOT NULL DEFAULT now());
CREATE TABLE IF NOT EXISTS logistics_zone_pins (
 pincode VARCHAR(6) PRIMARY KEY CHECK(pincode ~ '^[0-9]{6}$'), zone_id BIGINT NOT NULL REFERENCES logistics_zones(id));
ALTER TABLE users ADD COLUMN IF NOT EXISTS logistics_zone_id BIGINT REFERENCES logistics_zones(id);
ALTER TABLE fleet_vehicles ADD COLUMN IF NOT EXISTS logistics_zone_id BIGINT REFERENCES logistics_zones(id);
CREATE TABLE IF NOT EXISTS booking_locations (
 booking_id BIGINT PRIMARY KEY REFERENCES bookings(id) ON DELETE CASCADE,
 lat DOUBLE PRECISION NOT NULL CHECK(lat BETWEEN -90 AND 90), lon DOUBLE PRECISION NOT NULL CHECK(lon BETWEEN -180 AND 180),
 confirmed_by BIGINT NOT NULL REFERENCES users(id), confirmed_at TIMESTAMPTZ NOT NULL DEFAULT now());
-- Latest consenting worker sample only, never a location history.
CREATE TABLE IF NOT EXISTS worker_live_locations (
 booking_id BIGINT PRIMARY KEY REFERENCES bookings(id) ON DELETE CASCADE,
 worker_id BIGINT NOT NULL UNIQUE REFERENCES users(id), share_token_hash VARCHAR(64) NOT NULL,
 lat DOUBLE PRECISION NOT NULL CHECK(lat BETWEEN -90 AND 90), lon DOUBLE PRECISION NOT NULL CHECK(lon BETWEEN -180 AND 180),
 accuracy_m DOUBLE PRECISION NOT NULL CHECK(accuracy_m > 0 AND accuracy_m <= 1000),
 captured_at TIMESTAMPTZ NOT NULL, received_at TIMESTAMPTZ NOT NULL DEFAULT now(),
 consent_at TIMESTAMPTZ NOT NULL DEFAULT now(), expires_at TIMESTAMPTZ NOT NULL);
CREATE TABLE IF NOT EXISTS logistics_alerts (
 id BIGSERIAL PRIMARY KEY, booking_id BIGINT NOT NULL REFERENCES bookings(id), kind VARCHAR(40) NOT NULL,
 message VARCHAR(500) NOT NULL, created_at TIMESTAMPTZ NOT NULL DEFAULT now(), resolved_at TIMESTAMPTZ);
CREATE UNIQUE INDEX IF NOT EXISTS logistics_alert_active_idx ON logistics_alerts(booking_id,kind) WHERE resolved_at IS NULL;
CREATE INDEX IF NOT EXISTS logistics_alert_date_idx ON logistics_alerts(created_at DESC);
CREATE OR REPLACE FUNCTION clear_logistics_location() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
 IF NEW.address IS DISTINCT FROM OLD.address OR NEW.pincode IS DISTINCT FROM OLD.pincode OR NEW.address_id IS DISTINCT FROM OLD.address_id THEN
   DELETE FROM booking_locations WHERE booking_id=NEW.id;
 END IF;
 IF NEW.worker_id IS DISTINCT FROM OLD.worker_id OR NEW.vehicle_id IS DISTINCT FROM OLD.vehicle_id OR NEW.pickup_date IS DISTINCT FROM OLD.pickup_date OR NEW.slot IS DISTINCT FROM OLD.slot OR NEW.status <> 'in_progress' OR NEW.address IS DISTINCT FROM OLD.address OR NEW.pincode IS DISTINCT FROM OLD.pincode OR NEW.address_id IS DISTINCT FROM OLD.address_id THEN
   DELETE FROM worker_live_locations WHERE booking_id=NEW.id;
 END IF;
 RETURN NEW;
END;
$$;
DROP TRIGGER IF EXISTS booking_logistics_reset ON bookings;
CREATE TRIGGER booking_logistics_reset AFTER UPDATE ON bookings FOR EACH ROW EXECUTE FUNCTION clear_logistics_location();
