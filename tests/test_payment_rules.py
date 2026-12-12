import unittest, os, hmac, hashlib
from unittest.mock import patch
from decimal import Decimal
from datetime import datetime,date
from payment_rules import paise,rupees,signature_ok,provider_id,hosted_url,validate_link,captured_payment,validate_refund
import payment_gateway
from test_templates import fixtures,fixture_env

class PaymentRulesTests(unittest.TestCase):
    def setUp(self):
        self.p=dict(reference='EL-1-x',amount_paise=15000,gateway_link_id='plink_abc')
        self.link=dict(id='plink_abc',reference_id='EL-1-x',amount=15000,amount_paid=15000,currency='INR',accept_partial=False,status='paid',payments=[{'payment_id':'pay_abc'}])
        self.entity=dict(id='pay_abc',status='captured',amount=15000,currency='INR')
    def test_money(self):
        self.assertEqual(paise('150.01'),15001); self.assertEqual(rupees(15001),Decimal('150.01'))
        for n in ('0','-1','1.001','NaN','Infinity','bad','100000000'):
            with self.subTest(n=n),self.assertRaises(ValueError): paise(n)
    def test_signature(self):
        raw=b'{"event":"payment_link.paid"}'; secret='test-secret'; sig=hmac.new(secret.encode(),raw,hashlib.sha256).hexdigest()
        self.assertTrue(signature_ok(raw,sig,secret)); self.assertFalse(signature_ok(raw+b' ',sig,secret)); self.assertFalse(signature_ok(raw,sig,'')); self.assertFalse(signature_ok(raw,'bad',secret))
    def test_checkout_url(self):
        self.assertEqual(hosted_url('https://rzp.io/rzp/abc'),'https://rzp.io/rzp/abc')
        for url in ('http://rzp.io/a','https://rzp.io.bad.example/a','https://attacker@rzp.io/a','https://rzp.io:1234/a'):
            with self.assertRaises(ValueError):hosted_url(url)
    def test_valid_payment(self): self.assertEqual(captured_payment(self.link,self.entity,self.p),'pay_abc')
    def test_reject_link_mismatch(self):
        for changes in (dict(reference_id='other'),dict(amount=15001),dict(currency='USD'),dict(accept_partial=True),dict(id='plink_other'),dict(status='created'),dict(amount_paid=14999),dict(payments=[])):
            with self.subTest(changes=changes),self.assertRaises(ValueError):captured_payment({**self.link,**changes},self.entity,self.p)
    def test_reject_payment_mismatch(self):
        for changes in (dict(id='pay_other'),dict(status='authorized'),dict(amount=15001),dict(currency='USD')):
            with self.subTest(changes=changes),self.assertRaises(ValueError):captured_payment(self.link,{**self.entity,**changes},self.p)
    def test_refund(self):
        r=dict(id='rfnd_abc',payment_id='pay_abc',amount=500,currency='INR',receipt='EL-refund-1',status='processed')
        self.assertEqual(validate_refund(r,'pay_abc',500,'EL-refund-1'),('rfnd_abc','processed'))
        for changes in (dict(amount=501),dict(payment_id='pay_wrong'),dict(receipt='wrong'),dict(status='unknown')):
            with self.assertRaises(ValueError): validate_refund({**r,**changes},'pay_abc',500,'EL-refund-1')
    def test_gateway_modes(self):
        with patch.dict(os.environ,{'RAZORPAY_KEY_ID':'rzp_live_x','RAZORPAY_KEY_SECRET':'x','RAZORPAY_ENABLE_LIVE':'false'},clear=True): self.assertIsNone(payment_gateway.mode())
        with patch.dict(os.environ,{'RAZORPAY_KEY_ID':'rzp_live_x','RAZORPAY_KEY_SECRET':'x','RAZORPAY_ENABLE_LIVE':'true'},clear=True): self.assertEqual(payment_gateway.mode(),'live')
        with patch.dict(os.environ,{'RAZORPAY_KEY_ID':'rzp_test_x','RAZORPAY_KEY_SECRET':'x'},clear=True): self.assertEqual(payment_gateway.mode(),'test')
    def test_payment_templates(self):
        e=fixture_env(); f=fixtures(); f['b']['status']='completed'; f.update(events=[],r=None,p=None,mode='test')
        self.assertIn('Open secure payment page',e.get_template('payment.html').render(**f))
        p=dict(state='paid',channel='online',mode='test',paid_at=datetime(2027,1,1),gateway_payment_id='pay_abc',collector_id=None,cash_remitted_at=None)
        f['p']=p; page=e.get_template('payment.html').render(**f); self.assertIn('TEST MODE',page);self.assertIn('Download payment receipt',page);self.assertNotIn('Open secure payment page',page)
        f['current_user']['role']='admin';f['current_user']['admin_role']='owner';f['r']=dict(id=2,amount=Decimal('20'),status='approved',reason='test',gateway_state=None,payment_verified=False,gateway_refund_id=None)
        self.assertIn('Process refund',e.get_template('payment.html').render(**f))
        f['p']=dict(state='cash_reported',channel='cash',mode='cash',paid_at=None,gateway_payment_id=None,collector_id=5,cash_remitted_at=None,amount_paise=15000);self.assertIn('Verify cash handover',e.get_template('payment.html').render(**f))
    def test_reports_render(self):
        e=fixture_env(); f=fixtures(); f.update(start=date(2027,1,1),end=date(2027,1,31),mode=None,totals={k:0 for k in ('online','cash','test','refund','test_refund','unremitted','due')},rows=[])
        self.assertIn('Total verified collections',e.get_template('finance.html').render(**f)); self.assertIn('No completed pickups',e.get_template('worker_cash.html').render(**f))
