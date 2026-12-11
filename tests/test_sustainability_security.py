import unittest
from decimal import Decimal
from datetime import date,datetime
from sustainability_rules import quantity,validate_movement,impact_summary
from security_rules import bucket,valid_login_input,safe_label,review_transition
from test_templates import fixture_env,fixtures

class SustainabilityTests(unittest.TestCase):
    def test_quantities(self):
        for val in ('nan','infinity','-1','0','1001','0.00001','bad',None):
            with self.subTest(val=val),self.assertRaises(ValueError):quantity(val)
        self.assertEqual(quantity('12.349'),Decimal('12.34'))
        self.assertEqual(quantity('0',allow_zero=True),0)
    def test_measured_weight_bound(self):
        self.assertEqual(validate_movement(3,5,2,'recycled',1,'Receipt 1'),3)
        for measured,recorded in [(None,0),(5,3)]:
            with self.assertRaises(ValueError):validate_movement(3,measured,recorded,'recycled',1,'Receipt')
    def test_partner_reference_required(self):
        for dest,partner,ref in [('recycled',None,'receipt'),('composted',1,''),('unknown',1,'receipt')]:
            with self.assertRaises(ValueError):validate_movement(2,5,0,dest,partner,ref)
        self.assertEqual(validate_movement(2,5,0,'landfill',None,'receipt'),2)
    def test_impact_not_collection_estimate(self):
        s=impact_summary(10,[dict(weight_kg=3,destination='recycled',factor_snapshot=Decimal('1.5')),dict(weight_kg=2,destination='landfill',factor_snapshot=None),dict(weight_kg=2,destination='composted',factor_snapshot=None)])
        self.assertEqual(s['diverted'],5); self.assertEqual(s['rate'],50);self.assertEqual(s['untracked'],3);self.assertEqual(s['carbon'],Decimal('4.5')); self.assertEqual(s['covered'],3);self.assertEqual(s['points'],5)
    def test_no_carbon_factor(self):
        s=impact_summary(0,[]);self.assertIsNone(s['carbon']);self.assertIsNone(s['rate']);self.assertEqual(s['points'],0)
        s=impact_summary(10,[dict(weight_kg=10,destination='recycled',factor_snapshot=None)]);self.assertEqual(s['rate'],100);self.assertIsNone(s['carbon'])
    def test_rewards_tiers(self):
        for w,t in [(24.99,'Starter'),(25,'Advocate'),(100,'Champion')]:
            self.assertEqual(impact_summary(100,[dict(weight_kg=str(w),destination='reused',factor_snapshot=None)])['tier'],t)
    def test_customer_impact_render(self):
        e=fixture_env();f=fixtures();s=impact_summary(10,[])
        html=e.get_template('impact.html').render(**dict(f,summary=s,rows=[]));self.assertIn('No estimate available',html);self.assertIn('0 impact points',html)
    def test_admin_templates(self):
        e=fixture_env();f=fixtures();f['current_user'].update(role='admin',admin_role='owner');s=impact_summary(10,[dict(weight_kg=5,destination='recycled',factor_snapshot=1)])
        ctx=dict(f,summary=s,rows=[dict(id=1,booking_id=1,material_name='Dry Waste',weight_kg=5,destination='recycled',partner_name='Partner',reference='RECEIPT')],partners=[dict(id=1,name='Partner',facility='Example',reference=None,is_active=True)],materials=[dict(code='dry_mixed',name='Dry Waste')],factors=[],jobs=[dict(id=1,waste_label='Dry Waste',actual_weight=10,allocated=5)],start=date(2026,12,1),end=date(2026,12,12),destinations=['recycled','landfill'],diverted=['recycled'])
        html=e.get_template('sustainability.html').render(**ctx);self.assertIn('RECEIPT',html);self.assertIn('Void record',html);self.assertIn('5.00 kg CO₂e',html)
        f['current_user']['admin_role']='operations';self.assertNotIn('Void record',e.get_template('sustainability.html').render(**ctx))

class SecurityTests(unittest.TestCase):
    def test_bucket_is_keyed_and_scoped(self):
        x=bucket('secret','account','x@example.org');self.assertEqual(len(x),64);self.assertNotIn('example',x);self.assertNotEqual(x,bucket('secret','ip','x@example.org'));self.assertNotEqual(x,bucket('other','account','x@example.org'))
    def test_login_input(self):
        self.assertTrue(valid_login_input('a@b.com','password'));self.assertFalse(valid_login_input('bad','password'));self.assertFalse(valid_login_input('a@b.com','x'*129));self.assertFalse(valid_login_input('a@b.com',''))
    def test_safe_monitor_labels(self):
        self.assertEqual(safe_label('reset/\n?'), 'reset___');self.assertEqual(len(safe_label('x'*150)),100)
    def test_privacy_transitions(self):
        self.assertEqual(review_transition('requested','reviewing'),'reviewing');self.assertEqual(review_transition('reviewing','resolved'),'resolved')
        for old,new in [('resolved','reviewing'),('requested','deleted'),('rejected','resolved')]:
            with self.assertRaises(ValueError):review_transition(old,new)
    def test_legal_and_privacy_templates(self):
        e=fixture_env();f=fixtures();self.assertIn('Privacy notice',e.get_template('legal.html').render(**dict(f,page='privacy')));self.assertIn('Service terms',e.get_template('legal.html').render(**dict(f,page='terms')));self.assertIn('Confirm current password',e.get_template('privacy_requests.html').render(**dict(f,rows=[])))
    def test_monitor_template(self):
        e=fixture_env();f=fixtures();html=e.get_template('reliability.html').render(**dict(f,errors=[dict(created_at=datetime.now(),endpoint='login',error_type='RuntimeError',request_id='0'*32)],requests=[],migrations=[]));self.assertIn('RuntimeError',html);self.assertIn('Run retention cleanup',html)
