"""Render representative pages without a Flask server or a database."""
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path
import unittest
from jinja2 import Environment, FileSystemLoader, StrictUndefined, select_autoescape
from booking_rules import SLOTS, SERVICES, UNITS, MINIMUM
ROOT=Path(__file__).resolve().parents[1]

def fixture_env():
    e=Environment(loader=FileSystemLoader(ROOT/'templates'),undefined=StrictUndefined,autoescape=select_autoescape())
    e.filters['inr']=lambda value:f'₹{Decimal(value):,.2f}'
    e.globals.update(url_for=lambda name,**kw: '/static/'+kw['filename'] if name=='static' else '/'+name, get_flashed_messages=lambda **kw:[])
    return e

def fixtures():
    user=dict(id=1,name='Test Customer',email='test@example.com',phone='9999999999',role='customer')
    addr=dict(id=1,label='Home',recipient_name='Test Customer',phone='9999999999',pincode='560001',address_line1='12 Example Street',address_line2='Central',landmark='Park',city='Bengaluru',state='Karnataka',is_default=True)
    cat=dict(code='dry_mixed',name='Dry Waste',description='Paper, plastic and cardboard',handling_note='Clean and dry only',rate_per_kg=Decimal('30'))
    b=dict(id=1,address_id=1,status='requested',waste_label='Dry Waste',waste_type='dry_mixed',pickup_date=date(2027,1,20),slot=SLOTS[0],address='12 Example Street, Bengaluru',pincode='560001',price_inr=Decimal('150'),weight_kg=Decimal('5'),quantity_unit='kg',quantity_value=5,service_type='standard',review_required=False,gate_access='',floor_number='',special_instructions='',cancel_reason=None,rate_snapshot=Decimal('30'),fee_snapshot=Decimal('0'),minimum_snapshot=MINIMUM,customer_name='Test Customer',worker_name=None)
    common=dict(q='',selected_status='',bid=1,amount=Decimal('150'),title='Viewer workspace',description='No assigned department',rights={'workers','support','dispatch'},current_user=user,csrf_token='test-token',version='0.2.0',addresses=[addr],address=addr,waste_types=[cat],slots=SLOTS,min_date='2027-01-01',max_date='2027-01-31',idem='test-key',old=None,units=UNITS,services=SERVICES,minimum=MINIMUM,bookings=[b],address_count=1,unread=0,b=b,events=[dict(new_status='requested',note='Booking created',created_at=datetime(2027,1,1))],photos=[],feedback=None,siblings=[],editable=True,tickets=[],notifications=[],workers=[],stats=dict(total=1,requested=1,assigned=0,completed=0),pending=0,failed=0,mode='register',code=404,message='Page not found')
    return common

class TemplatesTests(unittest.TestCase):
    def test_pages(self):
        e=fixture_env(); f=fixtures()
        for p in ROOT.joinpath('templates').glob('*.html'):
            if p.name in ('base.html','macros.html','admin_operations.html','worker.html','worker_profile.html','worker_availability.html','worker_history.html','worker_reports.html','finance.html','payment.html','worker_cash.html','account_link.html','communication_settings.html','communications_admin.html','logistics.html','tracking.html','impact_summary.html','impact.html','sustainability.html','privacy_requests.html','reliability.html','legal.html'): continue
            with self.subTest(template=p.name): self.assertIn('<html',e.get_template(p.name).render(**f))
    def test_edit_page(self):
        f=fixtures();f['old']=f['b'];self.assertIn('Modify / reschedule pickup',fixture_env().get_template('book.html').render(**f))
    def test_public_pages(self):
        f=fixtures();f['current_user']=None; e=fixture_env()
        for p in ['index.html','auth.html','error.html']: self.assertIn('EcoLift',e.get_template(p).render(**f))
