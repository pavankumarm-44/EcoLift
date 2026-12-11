from datetime import date,datetime,timedelta
from decimal import Decimal
from urllib.parse import urlsplit,parse_qs
import unittest
from worker_rules import actual_weight,transition,navigation_url
from test_templates import fixture_env,fixtures

class WorkerRulesTests(unittest.TestCase):
    def test_weight(self):
        self.assertEqual(actual_weight('12.345'),Decimal('12.35'))
        for val in ['NaN','Infinity','-1','0','0.009','1000.01','bad']:
            with self.subTest(value=val),self.assertRaises(ValueError):actual_weight(val)
    def test_lifecycle(self):
        for state,accepted,action,result in [('assigned',False,'accept','assigned'),('assigned',False,'decline','confirmed'),('assigned',True,'in_progress','in_progress'),('in_progress',True,'completed','completed'),('in_progress',True,'failed','confirmed'),('assigned',True,'failed','confirmed'),('in_progress',False,'completed','completed')]:
            with self.subTest(action=action):self.assertEqual(transition(state,accepted,action),result)
    def test_invalid_transitions(self):
        for state,accepted,action in [('requested',False,'accept'),('assigned',False,'in_progress'),('assigned',False,'completed'),('assigned',False,'failed'),('assigned',True,'decline'),('assigned',True,'accept'),('completed',True,'completed'),('cancelled',True,'failed'),('in_progress',True,'accept')]:
            with self.subTest(action=action,state=state),self.assertRaises(ValueError):transition(state,accepted,action)
    def test_navigation_encoding(self):
        url=urlsplit(navigation_url('Road & Lane #5','560001')); self.assertEqual(url.scheme,'https');self.assertEqual(url.netloc,'www.google.com');self.assertEqual(parse_qs(url.query)['destination'],['Road & Lane #5, 560001, India'])
    def test_worker_job_render_states(self):
        e=fixture_env();f=fixtures();day=date(2027,1,20);f.update(current_user={**f['current_user'],'role':'worker'},today=day,unread=2,history=[],attendance_days=1,metrics=dict(completed=0,failed=0,weight=0,declined=0))
        for state,accepted,checked,expected in [('assigned',False,False,'Accept job'),('assigned',True,True,'Start collection'),('in_progress',True,True,'Complete collection'),('in_progress',False,False,'Complete collection')]:
            b={**f['b'],'status':state,'worker_accepted_at':datetime(2027,1,20) if accepted else None,'vehicle_registration':'KA01','navigation_url':navigation_url('Test','560001')};shift=dict(checked_in_at=datetime(2027,1,20),checked_out_at=None) if checked else None
            with self.subTest(state=state,accepted=accepted):
                page=e.get_template('worker.html').render(**{**f,'bookings':[b],'shift':shift});self.assertIn(expected,page);self.assertIn('csrf_token',page)
                if state=='in_progress':self.assertIn('multipart/form-data',page);self.assertIn('actual_weight',page)
        self.assertIn('No assigned pickups',e.get_template('worker.html').render(**{**f,'bookings':[],'shift':None}))
    def test_worker_profile_and_availability(self):
        e=fixture_env();f=fixtures();day=date(2027,1,20);f.update(current_user={**f['current_user'],'role':'worker'},today=day,end=day+timedelta(days=30),profile={})
        self.assertIn('Worker profile',e.get_template('worker_profile.html').render(**f));self.assertIn('Unavailable',e.get_template('worker_availability.html').render(**{**f,'rows':[dict(work_date=day,is_available=False)]}))
    def test_worker_history_and_reports(self):
        e=fixture_env();f=fixtures();day=date(2027,1,20);attempt=dict(id=1,booking_id=4,slot='10:00–12:00',outcome='completed',actual_weight=Decimal('12.5'),reason=None,recipient='Test',name='Worker',created_at=datetime(2027,1,20)); failed={**attempt,'id':2,'outcome':'failed','actual_weight':None,'reason':'No access'}
        self.assertIn('View evidence',e.get_template('worker_history.html').render(**{**f,'day':day,'rows':[attempt,failed],'legacy':[]}))
        self.assertIn('No access',e.get_template('worker_reports.html').render(**{**f,'day':day,'attempts':[attempt,failed],'shifts':[dict(name='Worker',email='worker@example.com',available=True,checked_in_at=None,checked_out_at=None,emergency_contact=None,notes=None)]}))
