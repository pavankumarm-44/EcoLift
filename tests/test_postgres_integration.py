"""Opt-in actual Flask/PostgreSQL integration tests in a disposable schema.
Use ECOLIFT_TEST_DATABASE_URL for a dedicated test database, never production.
"""
import os, secrets, unittest, threading
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from unittest.mock import patch

TEST_URL=os.getenv('ECOLIFT_TEST_DATABASE_URL')
@unittest.skipUnless(TEST_URL,'Dedicated PostgreSQL test database not configured')
class PostgresIntegration(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import psycopg
        from psycopg import sql
        from psycopg.conninfo import make_conninfo,conninfo_to_dict
        from werkzeug.security import generate_password_hash
        cls.schema='ecolift_test_'+secrets.token_hex(8);cls.root=TEST_URL;cls.hash=generate_password_hash('testing-password-123')
        if os.getenv('DATABASE_URL')==TEST_URL: raise RuntimeError('Refusing to use configured application database for integration tests.')
        with psycopg.connect(cls.root,autocommit=True) as db: db.execute(sql.SQL('CREATE SCHEMA {}').format(sql.Identifier(cls.schema)))
        cls.addClassCleanup(cls.drop_schema)
        sslmode=conninfo_to_dict(TEST_URL).get('sslmode','require')
        settings={'DATABASE_URL':make_conninfo(TEST_URL,options='-c search_path='+cls.schema,sslmode=sslmode),'SECRET_KEY':'test-'+secrets.token_hex(32),'SESSION_COOKIE_SECURE':'false','BOOTSTRAP_ADMIN_EMAIL':'','BOOTSTRAP_ADMIN_PASSWORD':'','PUBLIC_BASE_URL':'','RESEND_API_KEY':'','SMTP_HOST':'','COMMUNICATION_AUTO_SEND':'false','SMTP_AUTO_SEND':'false','RAZORPAY_KEY_ID':'','RAZORPAY_KEY_SECRET':'','TWILIO_ACCOUNT_SID':''}
        cls.patcher=patch.dict(os.environ,settings);cls.patcher.start();cls.addClassCleanup(cls.patcher.stop)
        import app
        cls.app=app.app;cls.app.config.update(TESTING=True);cls.core=app
        from database import get_db
        cls.connect=staticmethod(get_db)
    @classmethod
    def drop_schema(cls):
        import psycopg
        from psycopg import sql
        with psycopg.connect(cls.root,autocommit=True) as db: db.execute(sql.SQL('DROP SCHEMA {} CASCADE').format(sql.Identifier(cls.schema)))
    def setup_customer(self):
        email=secrets.token_hex(8)+'@example.test'
        with self.connect() as db:
            u=db.execute("INSERT INTO users(name,email,password_hash,role) VALUES('Test Customer',%s,%s,'customer') RETURNING id",(email,self.hash)).fetchone()['id']
            a=db.execute("INSERT INTO customer_addresses(customer_id,address_line1,city,pincode,is_default) VALUES(%s,'Test address','Bengaluru','560001',true) RETURNING id",(u,)).fetchone()['id']
        return u,a,email
    def client(self,uid):
        c=self.app.test_client()
        with c.session_transaction() as session:session.update(user_id=uid,session_version=0,csrf_token='test-csrf')
        return c
    def post_booking(self,uid,addr,day,slot,key,barrier=None):
        c=self.client(uid)
        if barrier: barrier.wait(timeout=15)
        return c.post('/book',data=dict(csrf_token='test-csrf',idempotency_key=key,address_id=str(addr),pickup_date=day.isoformat(),slot=slot,waste_type='dry_mixed',service_type='standard',quantity_unit='kg',quantity_value='5',recurrence_pattern='once',occurrences='1')).status_code
    def test_migrations_idempotent(self):
        from database import init_db
        init_db();init_db()
        with self.connect() as db: self.assertEqual(db.execute('SELECT count(*) AS n FROM schema_migrations').fetchone()['n'],8)
        self.assertEqual(self.app.test_client().get('/health/db').status_code,200)
    def test_concurrent_capacity(self):
        day=self.core.today()+timedelta(days=2);slot=self.core.SLOTS[0];barrier=threading.Barrier(2)
        u1,a1,_=self.setup_customer();u2,a2,_=self.setup_customer()
        with self.connect() as db:db.execute('INSERT INTO slot_overrides(pickup_date,slot,capacity) VALUES(%s,%s,1)',(day,slot))
        with ThreadPoolExecutor(max_workers=2) as pool:
            f=[pool.submit(self.post_booking,u,a,day,slot,secrets.token_urlsafe(24),barrier) for u,a in [(u1,a1),(u2,a2)]]
            self.assertTrue(all(x.result(timeout=45)==302 for x in f))
        with self.connect() as db: self.assertEqual(self.core.count_slot(db,day,slot),1)
    def test_concurrent_replay_and_semantic_duplicate(self):
        day=self.core.today()+timedelta(days=3);slot=self.core.SLOTS[0];u,a,_=self.setup_customer();key=secrets.token_urlsafe(24);barrier=threading.Barrier(2)
        with ThreadPoolExecutor(max_workers=2) as pool:
            f=[pool.submit(self.post_booking,u,a,day,slot,key,barrier) for _ in range(2)];self.assertTrue(all(x.result(timeout=45)==302 for x in f))
        self.post_booking(u,a,day,slot,secrets.token_urlsafe(24))
        with self.connect() as db:self.assertEqual(db.execute('SELECT count(*) AS n FROM bookings WHERE customer_id=%s',(u,)).fetchone()['n'],1)
    def test_login_lockout_and_owner_permissions(self):
        u,_,email=self.setup_customer();c=self.app.test_client()
        with c.session_transaction() as sess:sess['csrf_token']='test-csrf'
        for _ in range(10):self.assertEqual(c.post('/login',data=dict(csrf_token='test-csrf',email=email,password='wrong')).status_code,200)
        self.assertEqual(c.post('/login',data=dict(csrf_token='test-csrf',email=email,password='testing-password-123')).status_code,200)
        self.assertEqual(self.client(u).get('/admin/reliability').status_code,403)
        self.assertEqual(self.client(u).get('/admin/sustainability').status_code,403)
