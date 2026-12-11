-- Additive upgrade. Keep historical category codes, prices and booking rows.
UPDATE waste_categories SET is_active=false WHERE code IN ('paper','plastic','cardboard');
UPDATE waste_categories SET name='Dry Waste',description='Paper, plastic, cardboard and mixed dry recyclables',handling_note='Clean, dry, non-hazardous materials only',sort_order=10 WHERE code='dry_mixed';
ALTER TABLE bookings ADD COLUMN IF NOT EXISTS service_type VARCHAR(20) NOT NULL DEFAULT 'standard';
ALTER TABLE bookings ADD COLUMN IF NOT EXISTS quantity_unit VARCHAR(20) NOT NULL DEFAULT 'kg';
ALTER TABLE bookings ADD COLUMN IF NOT EXISTS quantity_value NUMERIC(9,2);
ALTER TABLE bookings ADD COLUMN IF NOT EXISTS rate_snapshot NUMERIC(10,2);
ALTER TABLE bookings ADD COLUMN IF NOT EXISTS fee_snapshot NUMERIC(10,2);
ALTER TABLE bookings ADD COLUMN IF NOT EXISTS minimum_snapshot NUMERIC(10,2);
ALTER TABLE bookings ADD COLUMN IF NOT EXISTS recurrence_group VARCHAR(64);
ALTER TABLE bookings ADD COLUMN IF NOT EXISTS recurrence_pattern VARCHAR(20) NOT NULL DEFAULT 'once';
ALTER TABLE bookings ADD COLUMN IF NOT EXISTS review_required BOOLEAN NOT NULL DEFAULT false;
ALTER TABLE bookings ADD COLUMN IF NOT EXISTS cancel_reason VARCHAR(500);
CREATE TABLE IF NOT EXISTS booking_photos (id BIGSERIAL PRIMARY KEY,booking_id BIGINT NOT NULL REFERENCES bookings(id) ON DELETE CASCADE,content BYTEA NOT NULL,created_at TIMESTAMPTZ NOT NULL DEFAULT now());
CREATE TABLE IF NOT EXISTS feedback (booking_id BIGINT PRIMARY KEY REFERENCES bookings(id),rating SMALLINT NOT NULL CHECK(rating BETWEEN 1 AND 5),comment VARCHAR(1000),created_at TIMESTAMPTZ NOT NULL DEFAULT now());
CREATE TABLE IF NOT EXISTS support_tickets (id BIGSERIAL PRIMARY KEY,customer_id BIGINT NOT NULL REFERENCES users(id),booking_id BIGINT REFERENCES bookings(id),subject VARCHAR(120) NOT NULL,message VARCHAR(2000) NOT NULL,status VARCHAR(20) NOT NULL DEFAULT 'open',reply VARCHAR(2000),created_at TIMESTAMPTZ NOT NULL DEFAULT now(),updated_at TIMESTAMPTZ NOT NULL DEFAULT now());
CREATE TABLE IF NOT EXISTS notifications (id BIGSERIAL PRIMARY KEY,user_id BIGINT NOT NULL REFERENCES users(id),booking_id BIGINT REFERENCES bookings(id),message VARCHAR(500) NOT NULL,is_read BOOLEAN NOT NULL DEFAULT false,created_at TIMESTAMPTZ NOT NULL DEFAULT now());
CREATE INDEX IF NOT EXISTS notifications_user_idx ON notifications(user_id,is_read,created_at DESC);
CREATE TABLE IF NOT EXISTS email_outbox (id BIGSERIAL PRIMARY KEY,recipient VARCHAR(254) NOT NULL,subject VARCHAR(160) NOT NULL,body TEXT NOT NULL,status VARCHAR(20) NOT NULL DEFAULT 'pending',attempts INTEGER NOT NULL DEFAULT 0,created_at TIMESTAMPTZ NOT NULL DEFAULT now(),sent_at TIMESTAMPTZ);
