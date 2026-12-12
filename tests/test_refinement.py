import unittest
from decimal import Decimal
from datetime import datetime
from booking_rules import SERVICES,MINIMUM,SLOTS
from release_rules import split_quote,department_tabs,dispatch_eligible,multi_dispatch_choice,handover_code,handover_digest,handover_matches,customer_event_message
from test_templates import fixtures,fixture_env

class RefinementRulesTests(unittest.TestCase):
    def setUp(self):
        self.cats=[dict(code='dry_mixed',name='Dry Waste',rate_per_kg=Decimal('30')),dict(code='organic',name='Organic',rate_per_kg=Decimal('15'))]
        self.booking=dict(id=2,status='confirmed',slot=SLOTS[0],weight_kg=Decimal('5'))
        self.vehicle=dict(id=10,capacity_kg=Decimal('20'))
        self.occupied=[dict(id=1,worker_id=1,vehicle_id=10,slot=SLOTS[0],weight_kg=Decimal('10'))]
    def test_multi_category_price_preserves_rates(self):
        q=split_quote(10,'kg','standard',self.cats,SERVICES,MINIMUM)
        self.assertEqual(q['total'],Decimal('225'));self.assertEqual(q['kg'],10)
        self.assertEqual([Decimal(i['kg']) for i in q['lines']],[5,5]);self.assertEqual([Decimal(i['charge']) for i in q['lines']],[150,75])
    def test_split_rounding_conserves_weight_and_minimum(self):
        q=split_quote('1.01','kg','standard',self.cats,SERVICES,MINIMUM)
        self.assertEqual(sum(Decimal(i['kg']) for i in q['lines']),Decimal('1.01'));self.assertEqual(q['total'],MINIMUM)
        self.assertEqual([i['kg'] for i in q['lines']],['0.51','0.5'])
    def test_bad_categories(self):
        for cats in [[],[self.cats[0]]*2,self.cats*3]:
            with self.assertRaises(ValueError):split_quote(5,'kg','standard',cats,SERVICES,MINIMUM)
        with self.assertRaises(ValueError):split_quote('0.01','kg','standard',self.cats,SERVICES,MINIMUM)
    def test_department_scope(self):
        self.assertEqual(set(department_tabs('finance')),{'pricing','refunds'});self.assertEqual(department_tabs('support'),('customers',));self.assertEqual(department_tabs('viewer'),())
        self.assertNotIn('refunds',department_tabs('operations'));self.assertEqual(len(department_tabs('owner')),13)
    def test_same_worker_and_vehicle_multiple_jobs(self):
        self.assertTrue(dispatch_eligible(self.booking,1,self.vehicle,self.occupied));self.assertEqual(multi_dispatch_choice(self.booking,[dict(id=1)],[self.vehicle],self.occupied),(1,10))
    def test_dispatch_rejects_overload_and_vehicle_conflicts(self):
        self.assertFalse(dispatch_eligible({**self.booking,'weight_kg':11},1,self.vehicle,self.occupied))
        self.assertFalse(dispatch_eligible(self.booking,2,self.vehicle,self.occupied))
        self.assertFalse(dispatch_eligible(self.booking,1,dict(id=11,capacity_kg=20),self.occupied))
        self.assertFalse(dispatch_eligible(self.booking,1,self.vehicle,self.occupied,limit=1))
    def test_reassignment_excludes_current_booking(self):
        self.assertTrue(dispatch_eligible({**self.booking,'id':1,'weight_kg':20},1,self.vehicle,self.occupied,limit=1))
    def test_otp_binding_and_wrong_code(self):
        code=handover_code();self.assertRegex(code,r'^\d{6}$');h=handover_digest('secret',1,2,5000,'nonce',code)
        self.assertTrue(handover_matches('secret',1,2,5000,'nonce',code,h))
        for args in [('other',1,2,5000,'nonce',code),('secret',2,2,5000,'nonce',code),('secret',1,3,5000,'nonce',code),('secret',1,2,6000,'nonce',code),('secret',1,2,5000,'another',code),('secret',1,2,5000,'nonce','x')]:self.assertFalse(handover_matches(*args,h))
        self.assertNotEqual(code,h)
    def test_only_three_customer_milestones(self):
        for stage in ['requested','in_progress','completed']:self.assertIsNotNone(customer_event_message(1,stage))
        for stage in ['assigned','confirmed','cancelled','rejected','payment','support']:self.assertIsNone(customer_event_message(1,stage))
    def test_order_history_and_home(self):
        env=fixture_env();f=fixtures();home=env.get_template('customer_dashboard.html').render(**f);orders=env.get_template('customer_orders.html').render(**f)
        self.assertIn('Order history',home);self.assertIn('Filter orders',orders);self.assertIn('href="/dashboard">Home</a>',home);self.assertNotIn('>Dashboard</a>',home)
    def test_admin_tiles_respect_department(self):
        from admin_rules import PERMISSIONS
        env=fixture_env();f=fixtures();f['current_user'].update(role='admin',admin_role='operations');f['rights']=PERMISSIONS['operations'];html=env.get_template('admin.html').render(**f)
        self.assertIn('Worker reports',html);self.assertNotIn('Finance &amp; payments',html);self.assertNotIn('Customer support',html);self.assertNotIn('Security &amp; reliability',html)
        f['rights']=PERMISSIONS['owner'];self.assertIn('Finance &amp; payments',env.get_template('admin.html').render(**f))
    def test_evidence_card(self):
        env=fixture_env();f=fixtures();f['current_user'].update(role='admin',admin_role='operations');f['attempts']=[dict(id=7,worker_name='Worker A',outcome='completed',actual_weight=12,recipient='Test',reason=None,created_at=datetime.now(),has_proof=True)]
        html=env.get_template('booking_detail.html').render(**f);self.assertIn('Collection evidence',html);self.assertIn('Measured weight: 12 kg',html);self.assertIn('/worker_evidence',html)
    def test_worker_handover_code_and_admin_entry(self):
        env=fixture_env();f=fixtures();f['current_user'].update(role='worker');f['b']['status']='completed';f.update(events=[],r=None,mode=None,p=dict(channel='cash',mode='cash',state='cash_reported',collector_id=1,amount_paise=15000,cash_remitted_at=None,paid_at=None,gateway_payment_id=None))
        self.assertIn('Generate handover OTP',env.get_template('payment.html').render(**f));self.assertIn('123456',env.get_template('handover_code.html').render(**dict(f,code='123456')))
        f['current_user'].update(role='admin',admin_role='finance');html=env.get_template('payment.html').render(**f);self.assertIn('Verify cash handover',html);self.assertIn('name="otp"',html);self.assertNotIn('Generate handover OTP',html);self.assertIn('← Finance',html)
