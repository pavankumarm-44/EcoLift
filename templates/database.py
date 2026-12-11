import os
from contextlib import contextmanager
from pathlib import Path
import psycopg
from psycopg.rows import dict_row

@contextmanager
def get_db():
    url = os.environ['DATABASE_URL']
    if 'sslmode=' not in url:
        url += ('&' if '?' in url else '?') + 'sslmode=require'
    with psycopg.connect(url, row_factory=dict_row, connect_timeout=10) as conn:
        yield conn


def init_db():
    with get_db() as conn:
        conn.execute('SELECT pg_advisory_xact_lock(72940001)')
        for file in sorted((Path(__file__).parent / 'migrations').glob('*.sql')):
            conn.execute('CREATE TABLE IF NOT EXISTS schema_migrations (version VARCHAR(40) PRIMARY KEY, applied_at TIMESTAMPTZ NOT NULL DEFAULT now())')
            if not conn.execute('SELECT 1 FROM schema_migrations WHERE version=%s',(file.stem,)).fetchone():
                conn.execute(file.read_text(), prepare=False)
                conn.execute('INSERT INTO schema_migrations(version) VALUES(%s)',(file.stem,))


def bootstrap_admin():
    email=os.getenv('BOOTSTRAP_ADMIN_EMAIL','').strip().lower()
    password=os.getenv('BOOTSTRAP_ADMIN_PASSWORD','')
    if email and len(password)>=10:
        from werkzeug.security import generate_password_hash
        with get_db() as conn:
            conn.execute("INSERT INTO users(name,email,password_hash,role) VALUES('EcoLift Admin',%s,%s,'admin') ON CONFLICT(email) DO NOTHING",(email,generate_password_hash(password)))
