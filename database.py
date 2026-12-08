import os
from contextlib import contextmanager
import psycopg
from psycopg.rows import dict_row


def database_url():
    value = os.environ.get("DATABASE_URL")
    if not value:
        raise RuntimeError("DATABASE_URL is not configured.")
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
    """Idempotent, additive schema setup. Existing customer and booking data is preserved."""
    statements = [
        """CREATE TABLE IF NOT EXISTS users (
            id BIGSERIAL PRIMARY KEY, name VARCHAR(100) NOT NULL,
            email VARCHAR(254) NOT NULL UNIQUE, password_hash TEXT NOT NULL,
            role VARCHAR(20) NOT NULL CHECK(role IN ('customer','worker','admin')),
            is_active BOOLEAN NOT NULL DEFAULT TRUE, created_at TIMESTAMPTZ NOT NULL DEFAULT now())""",
        "ALTER TABLE users ADD COLUMN IF NOT EXISTS phone VARCHAR(25)",
        """CREATE TABLE IF NOT EXISTS customer_addresses (
            id BIGSERIAL PRIMARY KEY, customer_id BIGINT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            label VARCHAR(40) NOT NULL DEFAULT 'Home', recipient_name VARCHAR(100), phone VARCHAR(25),
            address_line1 VARCHAR(180) NOT NULL, address_line2 VARCHAR(180), landmark VARCHAR(180),
            city VARCHAR(100) NOT NULL, state VARCHAR(100) NOT NULL DEFAULT 'Karnataka',
            pincode VARCHAR(6) NOT NULL, is_default BOOLEAN NOT NULL DEFAULT FALSE,
            is_active BOOLEAN NOT NULL DEFAULT TRUE, created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            updated_at TIMESTAMPTZ NOT NULL DEFAULT now())""",
        "CREATE INDEX IF NOT EXISTS customer_addresses_owner_idx ON customer_addresses(customer_id, is_active, is_default DESC)",
        "CREATE UNIQUE INDEX IF NOT EXISTS customer_addresses_one_default_idx ON customer_addresses(customer_id) WHERE is_default = TRUE AND is_active = TRUE",
        """CREATE TABLE IF NOT EXISTS waste_categories (
            code VARCHAR(40) PRIMARY KEY, name VARCHAR(100) NOT NULL, description VARCHAR(300) NOT NULL,
            rate_per_kg NUMERIC(10,2) NOT NULL DEFAULT 0 CHECK(rate_per_kg >= 0),
            is_active BOOLEAN NOT NULL DEFAULT TRUE, handling_note VARCHAR(300), sort_order INTEGER NOT NULL DEFAULT 0)""",
        """CREATE TABLE IF NOT EXISTS bookings (
            id BIGSERIAL PRIMARY KEY, customer_id BIGINT NOT NULL REFERENCES users(id), worker_id BIGINT REFERENCES users(id),
            pincode VARCHAR(6) NOT NULL, address VARCHAR(500) NOT NULL, waste_type VARCHAR(40) NOT NULL,
            waste_label VARCHAR(100) NOT NULL, weight_kg NUMERIC(7,2) NOT NULL CHECK(weight_kg > 0),
            pickup_date DATE NOT NULL, slot VARCHAR(30) NOT NULL, price_inr NUMERIC(10,2) NOT NULL CHECK(price_inr >= 0),
            status VARCHAR(20) NOT NULL CHECK(status IN ('requested','confirmed','assigned','in_progress','completed','rejected','cancelled')),
            idempotency_key VARCHAR(100) NOT NULL UNIQUE, created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            updated_at TIMESTAMPTZ NOT NULL DEFAULT now())""",
        "ALTER TABLE bookings ADD COLUMN IF NOT EXISTS address_id BIGINT REFERENCES customer_addresses(id) ON DELETE SET NULL",
        "ALTER TABLE bookings ADD COLUMN IF NOT EXISTS gate_access VARCHAR(180)",
        "ALTER TABLE bookings ADD COLUMN IF NOT EXISTS floor_number VARCHAR(40)",
        "ALTER TABLE bookings ADD COLUMN IF NOT EXISTS special_instructions VARCHAR(500)",
        "CREATE INDEX IF NOT EXISTS bookings_date_slot_idx ON bookings(pickup_date,slot,status)",
        "CREATE INDEX IF NOT EXISTS bookings_customer_idx ON bookings(customer_id,created_at DESC)",
        "CREATE INDEX IF NOT EXISTS bookings_worker_idx ON bookings(worker_id,pickup_date,slot)",
        """CREATE TABLE IF NOT EXISTS booking_events (
            id BIGSERIAL PRIMARY KEY, booking_id BIGINT NOT NULL REFERENCES bookings(id), actor_id BIGINT REFERENCES users(id),
            old_status VARCHAR(20), new_status VARCHAR(20) NOT NULL, note VARCHAR(250), created_at TIMESTAMPTZ NOT NULL DEFAULT now())""",
        """CREATE TABLE IF NOT EXISTS schema_migrations (
            version VARCHAR(40) PRIMARY KEY, applied_at TIMESTAMPTZ NOT NULL DEFAULT now())""",
    ]
    seeds = [
        ("plastic", "Plastic", "Clean plastic bottles, containers and packaging", "35.00", "Keep sharp or chemical-contaminated items separate.", 10),
        ("paper", "Paper", "Newspapers, office paper and magazines", "25.00", "Keep dry and free from food contamination.", 20),
        ("cardboard", "Cardboard", "Flattened cartons and corrugated cardboard", "22.00", "Flatten boxes where possible.", 30),
        ("metal", "Metal", "Household metal cans and small scrap metal", "45.00", "No pressurized cylinders or sharp industrial scrap.", 40),
        ("glass", "Glass", "Bottles and jars", "18.00", "Wrap broken glass securely and declare it in instructions.", 50),
        ("ewaste", "E-waste", "Small household electronic items and accessories", "90.00", "Batteries, bulbs and large appliances require separate approval.", 60),
        ("organic", "Organic waste", "Food scraps and garden waste", "15.00", "Use a leak-proof container.", 70),
        ("dry_mixed", "Dry mixed recyclables", "Sorted dry recyclable household materials", "30.00", "Do not include hazardous or wet waste.", 80),
        ("wet_mixed", "Wet / organic mixed waste", "Non-hazardous wet household waste", "30.00", "Seal securely before collection.", 90),
        ("bulky", "Bulky household items", "Large non-hazardous household items", "150.00", "Final acceptance depends on size and vehicle capacity.", 100),
    ]
    with get_db() as conn:
        for statement in statements:
            conn.execute(statement)
        for row in seeds:
            conn.execute("""INSERT INTO waste_categories(code,name,description,rate_per_kg,handling_note,sort_order)
                VALUES(%s,%s,%s,%s,%s,%s) ON CONFLICT(code) DO UPDATE SET
                name=EXCLUDED.name, description=EXCLUDED.description, handling_note=EXCLUDED.handling_note,
                sort_order=EXCLUDED.sort_order""", row)
        conn.execute("INSERT INTO schema_migrations(version) VALUES('v0.1.0-customer-foundation') ON CONFLICT DO NOTHING")


def bootstrap_admin():
    email = os.environ.get("BOOTSTRAP_ADMIN_EMAIL", "").strip().lower()
    password = os.environ.get("BOOTSTRAP_ADMIN_PASSWORD", "")
    if not email or not password:
        return
    from werkzeug.security import generate_password_hash
    with get_db() as conn:
        conn.execute("""INSERT INTO users(name,email,password_hash,role)
            VALUES('EcoLift Admin',%s,%s,'admin') ON CONFLICT(email) DO NOTHING""",
            (email, generate_password_hash(password)))
