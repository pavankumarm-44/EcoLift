-- Preserve all existing bookings, payments and historical snapshots.
ALTER TABLE bookings ADD COLUMN IF NOT EXISTS material_lines JSONB NOT NULL DEFAULT '[]'::jsonb;
CREATE TABLE IF NOT EXISTS cash_handover_challenges (
 booking_id BIGINT PRIMARY KEY REFERENCES booking_payments(booking_id),
 worker_id BIGINT NOT NULL REFERENCES users(id), amount_paise BIGINT NOT NULL CHECK(amount_paise>0),
 nonce VARCHAR(64) NOT NULL, code_hash CHAR(64) NOT NULL,
 issued_at TIMESTAMPTZ NOT NULL DEFAULT now(), expires_at TIMESTAMPTZ NOT NULL,
 attempts INTEGER NOT NULL DEFAULT 0 CHECK(attempts>=0), used_at TIMESTAMPTZ);
CREATE TABLE IF NOT EXISTS customer_milestone_notices (
 booking_id BIGINT NOT NULL REFERENCES bookings(id), stage VARCHAR(20) NOT NULL,
 PRIMARY KEY(booking_id,stage));
-- Existing historical events must not create a burst of duplicate milestone notifications.
INSERT INTO customer_milestone_notices(booking_id,stage)
SELECT DISTINCT booking_id,new_status FROM booking_events WHERE new_status IN ('requested','in_progress','completed') ON CONFLICT DO NOTHING;
CREATE TABLE IF NOT EXISTS portal_revisions (scope VARCHAR(80) PRIMARY KEY, revision BIGINT NOT NULL DEFAULT 0);
CREATE OR REPLACE FUNCTION bump_portal_revision(s VARCHAR) RETURNS void LANGUAGE sql AS $$
 INSERT INTO portal_revisions(scope,revision) VALUES(s,1) ON CONFLICT(scope) DO UPDATE SET revision=portal_revisions.revision+1;
$$;
CREATE OR REPLACE FUNCTION portal_booking_change() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
 PERFORM bump_portal_revision('user:'||NEW.customer_id);
 IF NEW.worker_id IS NOT NULL THEN PERFORM bump_portal_revision('user:'||NEW.worker_id); END IF;
 IF TG_OP='UPDATE' AND OLD.worker_id IS NOT NULL AND OLD.worker_id IS DISTINCT FROM NEW.worker_id THEN PERFORM bump_portal_revision('user:'||OLD.worker_id); END IF;
 PERFORM bump_portal_revision('role:owner'); PERFORM bump_portal_revision('role:operations');
 IF NEW.status='completed' THEN PERFORM bump_portal_revision('role:finance'); END IF;
 RETURN NEW;
END; $$;
DROP TRIGGER IF EXISTS portal_booking_change_trigger ON bookings;
CREATE TRIGGER portal_booking_change_trigger AFTER INSERT OR UPDATE ON bookings FOR EACH ROW EXECUTE FUNCTION portal_booking_change();
CREATE OR REPLACE FUNCTION portal_payment_change() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE customer BIGINT; worker BIGINT;
BEGIN
 SELECT customer_id,worker_id INTO customer,worker FROM bookings WHERE id=NEW.booking_id;
 IF customer IS NOT NULL THEN PERFORM bump_portal_revision('user:'||customer); END IF;
 IF worker IS NOT NULL THEN PERFORM bump_portal_revision('user:'||worker); END IF;
 PERFORM bump_portal_revision('role:owner'); PERFORM bump_portal_revision('role:finance'); RETURN NEW;
END; $$;
DROP TRIGGER IF EXISTS portal_payment_change_trigger ON booking_payments;
CREATE TRIGGER portal_payment_change_trigger AFTER INSERT OR UPDATE ON booking_payments FOR EACH ROW EXECUTE FUNCTION portal_payment_change();
DROP TRIGGER IF EXISTS portal_refund_change_trigger ON refund_requests;
CREATE TRIGGER portal_refund_change_trigger AFTER INSERT OR UPDATE ON refund_requests FOR EACH ROW EXECUTE FUNCTION portal_payment_change();
CREATE OR REPLACE FUNCTION portal_notice_change() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN PERFORM bump_portal_revision('user:'||NEW.user_id); RETURN NEW; END; $$;
DROP TRIGGER IF EXISTS portal_notice_change_trigger ON notifications;
CREATE TRIGGER portal_notice_change_trigger AFTER INSERT OR UPDATE ON notifications FOR EACH ROW EXECUTE FUNCTION portal_notice_change();
-- Keep old notices as historical records, but restrict the visible feed to relevant department / milestones.
ALTER TABLE notifications ADD COLUMN IF NOT EXISTS admin_scope VARCHAR(20);
ALTER TABLE notifications ADD COLUMN IF NOT EXISTS milestone BOOLEAN NOT NULL DEFAULT false;
UPDATE notifications n SET milestone=true FROM users u WHERE n.user_id=u.id AND u.role='customer' AND (
 n.message ~ '^Booking #[0-9]+ requested for ' OR n.message ~ '^Pickup #[0-9]+ is in progress\.$' OR n.message ~ '^Pickup #[0-9]+ completed\. Measured weight:' );
-- Do not deliver a backlog of old non-account service updates after switching notification policy.
UPDATE email_outbox e SET status='cancelled' WHERE e.status='pending' AND e.token_hash IS NULL AND EXISTS(SELECT 1 FROM users u WHERE u.role='customer' AND (e.user_id=u.id OR (e.user_id IS NULL AND e.recipient=u.email)));
UPDATE message_outbox m SET status='cancelled' WHERE m.status='pending' AND EXISTS(SELECT 1 FROM users u WHERE u.role='customer' AND u.id=m.user_id);
CREATE OR REPLACE FUNCTION portal_support_change() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
 PERFORM bump_portal_revision('user:'||NEW.customer_id); PERFORM bump_portal_revision('role:owner'); PERFORM bump_portal_revision('role:support'); RETURN NEW;
END; $$;
DROP TRIGGER IF EXISTS portal_support_change_trigger ON support_tickets;
CREATE TRIGGER portal_support_change_trigger AFTER INSERT OR UPDATE ON support_tickets FOR EACH ROW EXECUTE FUNCTION portal_support_change();
CREATE OR REPLACE FUNCTION portal_material_change() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE customer BIGINT;
BEGIN
 SELECT customer_id INTO customer FROM bookings WHERE id=NEW.booking_id;
 IF customer IS NOT NULL THEN PERFORM bump_portal_revision('user:'||customer); END IF;
 PERFORM bump_portal_revision('role:owner'); PERFORM bump_portal_revision('role:operations'); RETURN NEW;
END; $$;
DROP TRIGGER IF EXISTS portal_material_change_trigger ON material_movements;
CREATE TRIGGER portal_material_change_trigger AFTER INSERT OR UPDATE ON material_movements FOR EACH ROW EXECUTE FUNCTION portal_material_change();
INSERT INTO customer_milestone_notices(booking_id,stage) SELECT id,'requested' FROM bookings ON CONFLICT DO NOTHING;
INSERT INTO customer_milestone_notices(booking_id,stage) SELECT id,'in_progress' FROM bookings WHERE status IN ('in_progress','completed') ON CONFLICT DO NOTHING;
INSERT INTO customer_milestone_notices(booking_id,stage) SELECT id,'completed' FROM bookings WHERE status='completed' ON CONFLICT DO NOTHING;
