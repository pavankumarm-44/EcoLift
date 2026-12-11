-- No legacy booking is presumed paid. Existing manual refund records are preserved.
CREATE TABLE IF NOT EXISTS booking_payments (
 booking_id BIGINT PRIMARY KEY REFERENCES bookings(id), amount_paise BIGINT NOT NULL CHECK(amount_paise>0),
 channel VARCHAR(12) NOT NULL CHECK(channel IN ('online','cash')), mode VARCHAR(12) NOT NULL CHECK(mode IN ('test','live','cash')),
 state VARCHAR(20) NOT NULL CHECK(state IN ('creating','pending','cash_reported','paid')),
 reference VARCHAR(40) UNIQUE NOT NULL, gateway_link_id VARCHAR(80) UNIQUE, gateway_url TEXT, gateway_payment_id VARCHAR(80) UNIQUE,
 method VARCHAR(30), collector_id BIGINT REFERENCES users(id), reported_at TIMESTAMPTZ, paid_at TIMESTAMPTZ,
 verified_by BIGINT REFERENCES users(id), cash_remitted_at TIMESTAMPTZ, cash_remitted_by BIGINT REFERENCES users(id),
 cash_remittance_ref VARCHAR(150), created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
 CHECK((channel='cash' AND mode='cash') OR (channel='online' AND mode IN ('test','live'))));
CREATE INDEX IF NOT EXISTS booking_payments_paid_idx ON booking_payments(paid_at);
CREATE TABLE IF NOT EXISTS payment_events (
 id BIGSERIAL PRIMARY KEY, booking_id BIGINT NOT NULL REFERENCES bookings(id), action VARCHAR(80) NOT NULL,
 actor_id BIGINT REFERENCES users(id), detail VARCHAR(200), created_at TIMESTAMPTZ NOT NULL DEFAULT now());
CREATE INDEX IF NOT EXISTS payment_events_booking_idx ON payment_events(booking_id,id);
ALTER TABLE refund_requests ADD COLUMN IF NOT EXISTS gateway_refund_id VARCHAR(80) UNIQUE;
ALTER TABLE refund_requests ADD COLUMN IF NOT EXISTS gateway_state VARCHAR(20);
ALTER TABLE refund_requests ADD COLUMN IF NOT EXISTS payment_verified BOOLEAN NOT NULL DEFAULT false;
