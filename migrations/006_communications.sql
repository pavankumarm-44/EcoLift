-- Additive communications and account security changes.
ALTER TABLE users ADD COLUMN IF NOT EXISTS email_verified_at TIMESTAMPTZ;
ALTER TABLE users ADD COLUMN IF NOT EXISTS session_version INTEGER NOT NULL DEFAULT 0;
CREATE TABLE IF NOT EXISTS account_tokens (
 token_hash CHAR(64) PRIMARY KEY, user_id BIGINT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
 purpose VARCHAR(16) NOT NULL CHECK(purpose IN ('verify','reset')), email VARCHAR(254) NOT NULL,
 expires_at TIMESTAMPTZ NOT NULL, used_at TIMESTAMPTZ, created_at TIMESTAMPTZ NOT NULL DEFAULT now());
CREATE INDEX IF NOT EXISTS account_tokens_user_idx ON account_tokens(user_id,purpose,created_at DESC);
CREATE TABLE IF NOT EXISTS communication_limits (
 bucket CHAR(64) PRIMARY KEY, hits INTEGER NOT NULL, window_start TIMESTAMPTZ NOT NULL DEFAULT now());
CREATE TABLE IF NOT EXISTS notification_preferences (
 user_id BIGINT PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
 email_enabled BOOLEAN NOT NULL DEFAULT true, sms_enabled BOOLEAN NOT NULL DEFAULT false,
 whatsapp_enabled BOOLEAN NOT NULL DEFAULT false, consent_phone VARCHAR(25), updated_at TIMESTAMPTZ NOT NULL DEFAULT now());
ALTER TABLE email_outbox ADD COLUMN IF NOT EXISTS user_id BIGINT REFERENCES users(id);
ALTER TABLE email_outbox ADD COLUMN IF NOT EXISTS token_hash CHAR(64) REFERENCES account_tokens(token_hash);
ALTER TABLE email_outbox ADD COLUMN IF NOT EXISTS provider_id VARCHAR(160);
ALTER TABLE email_outbox ADD COLUMN IF NOT EXISTS next_attempt_at TIMESTAMPTZ NOT NULL DEFAULT now();
CREATE TABLE IF NOT EXISTS message_outbox (
 id BIGSERIAL PRIMARY KEY, user_id BIGINT NOT NULL REFERENCES users(id),
 channel VARCHAR(16) NOT NULL CHECK(channel IN ('sms','whatsapp')),
 recipient VARCHAR(25) NOT NULL, body VARCHAR(500) NOT NULL,
 status VARCHAR(20) NOT NULL DEFAULT 'pending', provider_id VARCHAR(160), provider_status VARCHAR(40),
 attempts INTEGER NOT NULL DEFAULT 0, next_attempt_at TIMESTAMPTZ NOT NULL DEFAULT now(),
 created_at TIMESTAMPTZ NOT NULL DEFAULT now(), sent_at TIMESTAMPTZ);
CREATE INDEX IF NOT EXISTS message_queue_idx ON message_outbox(status,next_attempt_at,id);
CREATE INDEX IF NOT EXISTS email_queue_idx ON email_outbox(status,next_attempt_at,id);
