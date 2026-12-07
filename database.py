import os
from contextlib import contextmanager
import psycopg
from psycopg.rows import dict_row

def database_url():
    value = os.environ.get("DATABASE_URL")
    if not value:
        raise RuntimeError("DATABASE_URL is not configured.")
    # Neon expects TLS. Add sslmode=require if not already specified.
    if "sslmode=" not in value:
        value += ("&" if "?" in value else "?") + "sslmode=require"
    return value

@contextmanager
def get_db():
    conn = psycopg.connect(database_url(), row_factory=dict_row)
    try:
        with conn:
            yield conn
    finally:
        conn.close()

def init_db():
    schema = """
    CREATE TABLE IF NOT EXISTS users (
      id BIGSERIAL PRIMARY KEY,
      name VARCHAR(100) NOT NULL,
      email VARCHAR(254) NOT NULL UNIQUE,
      password_hash TEXT NOT NULL,
      role VARCHAR(20) NOT NULL CHECK(role IN ('customer','worker','admin')),
      is_active BOOLEAN NOT NULL DEFAULT TRUE,
      created_at TIMESTAMPTZ NOT NULL DEFAULT now()
    );
    CREATE TABLE IF NOT EXISTS bookings (
      id BIGSERIAL PRIMARY KEY,
      customer_id BIGINT NOT NULL REFERENCES users(id),
      worker_id BIGINT REFERENCES users(id),
      pincode VARCHAR(6) NOT NULL,
      address VARCHAR(500) NOT NULL,
      waste_type VARCHAR(30) NOT NULL,
      waste_label VARCHAR(100) NOT NULL,
      weight_kg NUMERIC(7,2) NOT NULL CHECK(weight_kg > 0),
      pickup_date DATE NOT NULL,
      slot VARCHAR(30) NOT NULL,
      price_inr NUMERIC(10,2) NOT NULL CHECK(price_inr >= 0),
      status VARCHAR(20) NOT NULL CHECK(status IN ('requested','confirmed','assigned','in_progress','completed','rejected','cancelled')),
      idempotency_key VARCHAR(100) NOT NULL UNIQUE,
      created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
      updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
    );
    CREATE INDEX IF NOT EXISTS bookings_date_slot_idx ON bookings(pickup_date,slot,status);
    CREATE INDEX IF NOT EXISTS bookings_customer_idx ON bookings(customer_id,created_at DESC);
    CREATE INDEX IF NOT EXISTS bookings_worker_idx ON bookings(worker_id,pickup_date,slot);
    CREATE TABLE IF NOT EXISTS booking_events (
      id BIGSERIAL PRIMARY KEY,
      booking_id BIGINT NOT NULL REFERENCES bookings(id),
      actor_id BIGINT REFERENCES users(id),
      old_status VARCHAR(20),
      new_status VARCHAR(20) NOT NULL,
      note VARCHAR(250),
      created_at TIMESTAMPTZ NOT NULL DEFAULT now()
    );
    """
    with get_db() as conn:
        conn.execute(schema)

def bootstrap_admin():
    email=os.environ.get("BOOTSTRAP_ADMIN_EMAIL","").strip().lower()
    password=os.environ.get("BOOTSTRAP_ADMIN_PASSWORD","")
    if not email or not password:
        return
    from werkzeug.security import generate_password_hash
    with get_db() as conn:
        conn.execute("""
            INSERT INTO users(name,email,password_hash,role)
            VALUES('EcoLift Admin',%s,%s,'admin')
            ON CONFLICT(email) DO NOTHING
        """,(email,generate_password_hash(password)))
