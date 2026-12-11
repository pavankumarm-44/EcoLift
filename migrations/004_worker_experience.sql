-- Additive worker experience. Existing booking states, prices and history remain intact.
ALTER TABLE bookings ADD COLUMN IF NOT EXISTS worker_accepted_at TIMESTAMPTZ;
ALTER TABLE bookings ADD COLUMN IF NOT EXISTS collection_started_at TIMESTAMPTZ;
CREATE TABLE IF NOT EXISTS worker_profiles (
 worker_id BIGINT PRIMARY KEY REFERENCES users(id), emergency_contact VARCHAR(100), notes VARCHAR(500), updated_at TIMESTAMPTZ NOT NULL DEFAULT now());
CREATE TABLE IF NOT EXISTS worker_attendance (
 worker_id BIGINT NOT NULL REFERENCES users(id), work_date DATE NOT NULL,
 checked_in_at TIMESTAMPTZ NOT NULL DEFAULT now(), checked_out_at TIMESTAMPTZ,
 PRIMARY KEY(worker_id,work_date), CHECK(checked_out_at IS NULL OR checked_out_at>=checked_in_at));
CREATE TABLE IF NOT EXISTS worker_availability (
 worker_id BIGINT NOT NULL REFERENCES users(id), work_date DATE NOT NULL, is_available BOOLEAN NOT NULL,
 PRIMARY KEY(worker_id,work_date));
CREATE TABLE IF NOT EXISTS worker_attempts (
 id BIGSERIAL PRIMARY KEY, booking_id BIGINT NOT NULL REFERENCES bookings(id), worker_id BIGINT NOT NULL REFERENCES users(id),
 pickup_date DATE NOT NULL, slot VARCHAR(30) NOT NULL, outcome VARCHAR(20) NOT NULL CHECK(outcome IN ('completed','failed','declined')),
 actual_weight NUMERIC(9,2) CHECK(actual_weight>0 AND actual_weight<=1000), reason VARCHAR(500),
 recipient VARCHAR(100), proof BYTEA, created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
 CHECK(outcome<>'completed' OR (actual_weight IS NOT NULL AND proof IS NOT NULL AND recipient IS NOT NULL)));
CREATE INDEX IF NOT EXISTS worker_attempts_history_idx ON worker_attempts(worker_id,created_at DESC);
CREATE UNIQUE INDEX IF NOT EXISTS worker_attempts_one_completion_idx ON worker_attempts(booking_id) WHERE outcome='completed';
-- Reset acceptance whenever a pickup is re-dispatched or modified. A completed booking retains its acceptance history.
CREATE OR REPLACE FUNCTION reset_worker_acceptance() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
 IF NEW.worker_id IS DISTINCT FROM OLD.worker_id OR NEW.vehicle_id IS DISTINCT FROM OLD.vehicle_id OR NEW.pickup_date IS DISTINCT FROM OLD.pickup_date OR NEW.slot IS DISTINCT FROM OLD.slot OR (NEW.status='assigned' AND OLD.status<>'assigned') THEN
  NEW.worker_accepted_at := NULL; NEW.collection_started_at := NULL;
 END IF;
 RETURN NEW;
END;
$$;
DROP TRIGGER IF EXISTS worker_assignment_reset ON bookings;
CREATE TRIGGER worker_assignment_reset BEFORE UPDATE ON bookings FOR EACH ROW EXECUTE FUNCTION reset_worker_acceptance();
