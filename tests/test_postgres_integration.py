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
        with self.connect() as db: self.assertEqual(db.execute('SELECT count(*) AS n FROM schema_migrations').fetchone()['n'],9)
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
    def setup_actor(self,role,level='owner'):
        with self.connect() as db:
            return db.execute('INSERT INTO users(name,email,password_hash,role,admin_role) VALUES(%s,%s,%s,%s,%s) RETURNING id',(role,secrets.token_hex(8)+'@example.test',self.hash,role,level)).fetchone()['id']
    def create_pickup(self,days=5,materials=None):
        u,a,_=self.setup_customer(); day=self.core.today()+timedelta(days=days); key=secrets.token_urlsafe(24);c=self.client(u)
        response=c.post('/book',data=dict(csrf_token='test-csrf',idempotency_key=key,address_id=str(a),pickup_date=day.isoformat(),slot=self.core.SLOTS[0],waste_types=materials or ['dry_mixed'],service_type='standard',quantity_unit='kg',quantity_value='10',recurrence_pattern='once'))
        self.assertEqual(response.status_code,302)
        with self.connect() as db:b=db.execute('SELECT * FROM bookings WHERE idempotency_key=%s',(key,)).fetchone()
        self.assertIsNotNone(b);return u,a,b
    def test_final_department_route_isolation(self):
        owner=self.setup_actor('admin','owner'); finance=self.setup_actor('admin','finance');ops=self.setup_actor('admin','operations');support=self.setup_actor('admin','support');viewer=self.setup_actor('admin','viewer');_,_,b=self.create_pickup(5)
        f=self.client(finance);self.assertTrue(f.get('/admin').location.endswith('/admin/finance'));self.assertEqual(f.get('/admin/finance').status_code,200)
        for path in ['/admin/operations?tab=bookings','/admin/operations?tab=customers','/admin/reports/bookings.csv','/admin/logistics','/admin/sustainability','/admin/worker-reports','/admin/reliability','/admin/support','/admin/communications',f'/bookings/{b["id"]}']:
            self.assertEqual(f.get(path).status_code,403,path)
        self.assertEqual(self.client(ops).get('/admin/finance').status_code,403)
        self.assertEqual(self.client(support).get('/admin/support').status_code,200)
        self.assertEqual(self.client(viewer).get('/admin/operations').status_code,403)
        self.assertEqual(self.client(owner).get('/admin/operations?tab=roles').status_code,200)
    def test_final_multi_category_price_and_overlap(self):
        u,a,b=self.create_pickup(6,['dry_mixed','organic']);self.assertEqual(b['price_inr'],225);self.assertEqual(len(b['material_lines']),2)
        self.post_booking(u,a,b['pickup_date'],b['slot'],secrets.token_urlsafe(24))
        with self.connect() as db:
            self.assertEqual(db.execute('SELECT count(*) AS n FROM bookings WHERE customer_id=%s',(u,)).fetchone()['n'],1)
            self.assertEqual(db.execute('SELECT count(*) AS n FROM notifications WHERE user_id=%s AND milestone',(u,)).fetchone()['n'],1)
    def test_final_multiple_assignments_and_capacity(self):
        admin=self.setup_actor('admin');worker=self.setup_actor('worker'); other=self.setup_actor('worker');_,_,b1=self.create_pickup(7);_,_,b2=self.create_pickup(7);_,_,b3=self.create_pickup(7)
        with self.connect() as db:
            v=db.execute("INSERT INTO fleet_vehicles(registration,label,capacity_kg,status) VALUES(%s,'Test van',25,'available') RETURNING id",(secrets.token_hex(8),)).fetchone()['id'];db.execute("UPDATE bookings SET status='confirmed' WHERE id=ANY(%s)",([b1['id'],b2['id'],b3['id']],))
        c=self.client(admin)
        for b in (b1,b2,b3):self.assertEqual(c.post('/admin/booking/'+str(b['id']),data=dict(csrf_token='test-csrf',action='assign',worker_id=worker,vehicle_id=v)).status_code,302)
        with self.connect() as db:
            self.assertEqual(db.execute("SELECT count(*) AS n FROM bookings WHERE worker_id=%s AND vehicle_id=%s AND status='assigned'",(worker,v)).fetchone()['n'],2)
        c.post('/admin/booking/'+str(b3['id']),data=dict(csrf_token='test-csrf',action='assign',worker_id=other,vehicle_id=v))
        with self.connect() as db:self.assertEqual(db.execute('SELECT status FROM bookings WHERE id=%s',(b3['id'],)).fetchone()['status'],'confirmed')
    def test_final_cash_handover_otp_flow(self):
        import re
        worker=self.setup_actor('worker');finance=self.setup_actor('admin','finance');_,_,b=self.create_pickup(8);bid=b['id'];url='/payments/'+str(bid)
        with self.connect() as db:db.execute("UPDATE bookings SET worker_id=%s,status='completed' WHERE id=%s",(worker,bid))
        w=self.client(worker);f=self.client(finance);self.assertEqual(w.post(url+'/cash',data=dict(csrf_token='test-csrf',amount=str(b['price_inr']),confirmed='on')).status_code,302)
        codepage=w.post(url+'/handover-code',data={'csrf_token':'test-csrf'});self.assertEqual(codepage.status_code,200);code=re.search(r'otp-digits">(\d{6})',codepage.get_data(as_text=True)).group(1)
        verify='/admin/finance/'+str(bid)+'/cash';payload=dict(csrf_token='test-csrf',amount=str(b['price_inr']),confirmed='on',otp='000000' if code!='000000' else '111111');f.post(verify,data=payload)
        with self.connect() as db:
            self.assertEqual(db.execute('SELECT state FROM booking_payments WHERE booking_id=%s',(bid,)).fetchone()['state'],'cash_reported');self.assertEqual(db.execute('SELECT attempts FROM cash_handover_challenges WHERE booking_id=%s',(bid,)).fetchone()['attempts'],1)
        payload['otp']=code;f.post(verify,data=payload);f.post(verify,data=payload)
        with self.connect() as db:
            p=db.execute('SELECT * FROM booking_payments WHERE booking_id=%s',(bid,)).fetchone();self.assertEqual(p['state'],'paid');self.assertIsNotNone(p['cash_remitted_at']);self.assertEqual(p['cash_remitted_by'],finance)
            self.assertEqual(db.execute("SELECT count(*) AS n FROM payment_events WHERE booking_id=%s AND action='cash.handover_verified'",(bid,)).fetchone()['n'],1)
