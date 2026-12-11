from decimal import Decimal
from datetime import date, datetime
import unittest
from admin_rules import permits, amount, refund_transition, safe_csv, csv_bytes, PERMISSIONS
from booking_rules import quote, SLOTS
from test_templates import fixture_env, fixtures

class AdminRulesTests(unittest.TestCase):
    def test_permissions(self):
        self.assertTrue(permits('owner','roles'));self.assertTrue(permits('operations','dispatch'));self.assertTrue(permits('finance','refunds'));self.assertTrue(permits('support','customers'))
        for role in ['operations','finance','support','viewer','unknown']:self.assertFalse(permits(role,'roles'))
        self.assertFalse(permits('finance','dispatch'));self.assertFalse(permits('viewer','pricing'))
    def test_amount(self):
        self.assertEqual(amount('12.345'),Decimal('12.34'))
        for value in ['NaN','Infinity','-1','oops','1000001']:
            with self.subTest(value=value),self.assertRaises(ValueError):amount(value)
        with self.assertRaises(ValueError):amount('0.001',positive=True)
    def test_refund_transitions(self):
        self.assertEqual(refund_transition('requested','approve'),'approved');self.assertEqual(refund_transition('approved','record'),'recorded')
        for state,action in [('requested','record'),('recorded','approve'),('rejected','record')]:
            with self.assertRaises(ValueError):refund_transition(state,action)
    def test_csv(self):
        self.assertEqual(safe_csv('=1+1'),"'=1+1");self.assertEqual(safe_csv('  @x'),"'  @x");self.assertIn(b'amount',csv_bytes(['amount'],[[Decimal('12.34')]]))
    def test_db_price_overrides(self):
        q=quote('1','kg','special','20',{'standard':Decimal('0'),'special':Decimal('30')},Decimal('100'))
        self.assertEqual(q['total'],Decimal('100'));self.assertEqual(q['fee'],Decimal('30'))
    def test_total_overflow(self):
        with self.assertRaises(ValueError): quote('1000','kg','bulk','100000')
    def test_admin_tabs(self):
        env=fixture_env(); f=fixtures(); user={**f['current_user'],'role':'admin','admin_role':'owner','is_active':True,'bookings':1}; day=date(2027,1,20)
        tabs={k:k for k in ['overview','bookings','fleet','workers','areas','slots','pricing','cancellations','refunds','roles','audit','reports','customers']}
        b={**f['b'],'registration':None,'worker_id':None,'vehicle_id':None}
        v=dict(id=1,registration='KA01AA0001',label='Van',capacity_kg=100,status='available')
        rows={'bookings':[b],'cancellations':[{**b,'status':'cancelled'}],'fleet':[v],'workers':[user],'customers':[user],'roles':[user],'areas':[dict(pincode='560001',label='Central',is_active=True)],'slots':[dict(slot=SLOTS[0],used=0,capacity=12)],'pricing':[{**f['waste_types'][0],'is_active':True}],'refunds':[dict(id=1,booking_id=1,amount=Decimal('10'),reason='Test',status='approved',external_reference=None)],'audit':[dict(action='fleet.create',target='1',name='Owner',created_at=datetime(2027,1,1))],'reports':[dict(status='completed',n=1,weight=2,value=100)]}
        for role in ['owner','viewer']:
            for tab in tabs:
                with self.subTest(role=role,tab=tab):
                    ctx={**f,'current_user':{**user,'admin_role':role},'tab':tab,'tabs':tabs,'rights':PERMISSIONS[role],'admin_roles':PERMISSIONS.keys(),'today':day,'day':day,'start':day,'end':day,'selected_status':'','q':'','statuses':['requested','completed'],'metrics':dict(today_pickups=1,pending=1,underway=0,completed=0,completed_value=0),'fleet_counts':[],'worker_count':1,'refund_count':0,'rows':rows.get(tab,[]),'workers':[user],'vehicles':[v],'fees':f['services']}
                    rendered=env.get_template('admin_operations.html').render(**ctx);self.assertIn('<html',rendered)
                    if role=='viewer': self.assertNotIn('operations_save',rendered)
