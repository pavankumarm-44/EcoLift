import os, unittest, json
from unittest.mock import patch
from urllib.parse import parse_qs
from communication_rules import digest,new_token,valid_token,phone_e164,public_origin,phone_alert,TOKEN_TTL
import communication_gateway as gateway
from test_templates import fixture_env,fixtures

class CommunicationTests(unittest.TestCase):
    def test_tokens(self):
        a,h=new_token(); b,j=new_token(); self.assertTrue(valid_token(a)); self.assertEqual(h,digest(a)); self.assertNotEqual(h,j); self.assertFalse(valid_token('x'*42)); self.assertFalse(valid_token('a/'*22)); self.assertNotEqual(a,h)
        self.assertEqual(TOKEN_TTL,{'verify':1440,'reset':30})
    def test_phone(self):
        self.assertEqual(phone_e164('98765 43210'),'+919876543210'); self.assertEqual(phone_e164('+91 (98765) 43210'),'+919876543210')
        for n in ('','1234','abc','+01234567890','9999999999999999'): self.assertIsNone(phone_e164(n))
    def test_origin(self):
        self.assertEqual(public_origin('https://example.com/'),'https://example.com')
        for u in ('http://example.com','https://example.com/path','https://evil@example.com','https://example.com?a=1','//example.com'): self.assertIsNone(public_origin(u))
    def test_no_sensitive_phone_data(self):
        self.assertNotIn('secret address',phone_alert('secret address'))
    def test_optional_configuration(self):
        with patch.dict(os.environ,{},clear=True):
            self.assertFalse(gateway.email_ready()); self.assertFalse(gateway.message_ready('sms')); self.assertIsNone(gateway.origin())
        with patch.dict(os.environ,{'RENDER_EXTERNAL_HOSTNAME':'example.onrender.com'},clear=True): self.assertEqual(gateway.origin(),'https://example.onrender.com')
    def test_resend_payload(self):
        with patch.dict(os.environ,{'RESEND_API_KEY':'test','EMAIL_FROM':'test@example.com'},clear=True),patch.object(gateway,'request_json',return_value={'id':'test-id'}) as send:
            self.assertEqual(gateway.send_email(dict(id=1,recipient='dest@example.com',subject='Verify',body='example')),'test-id'); url,data,headers=send.call_args.args
            self.assertEqual(url,'https://api.resend.com/emails'); self.assertEqual(json.loads(data)['to'],['dest@example.com']); self.assertEqual(headers['Idempotency-Key'],'ecolift-email-1')
    def test_twilio_uses_approved_template(self):
        with patch.dict(os.environ,{'TWILIO_ACCOUNT_SID':'ACtest','TWILIO_AUTH_TOKEN':'test','TWILIO_WHATSAPP_FROM':'+919876543210','TWILIO_WHATSAPP_CONTENT_SID':'HXtest'},clear=True),patch.object(gateway,'request_json',return_value={'sid':'SMtest','status':'queued'}) as send:
            self.assertTrue(gateway.message_ready('whatsapp')); self.assertEqual(gateway.send_message(dict(channel='whatsapp',recipient='+919999999999')),('SMtest','queued')); fields=parse_qs(send.call_args.args[1].decode()); self.assertEqual(fields['To'],['whatsapp:+919999999999']); self.assertEqual(fields['ContentSid'],['HXtest']); self.assertNotIn('Body',fields)
    def test_account_templates(self):
        e=fixture_env(); f=fixtures()
        for mode,valid,expected in [('forgot',True,'Request reset link'),('verify',True,'Verify email'),('reset',True,'Confirm password'),('reset',False,'Link unavailable')]:
            self.assertIn(expected,e.get_template('account_link.html').render(**dict(f,mode=mode,valid=valid)))
    def test_preferences_and_queue(self):
        e=fixture_env(); f=fixtures(); f['current_user']['email_verified_at']=None
        f.update(prefs=dict(email_enabled=True,sms_enabled=False,whatsapp_enabled=False),phone=None,email_available=False,sms_available=False,whatsapp_available=False,emails=[],messages=[],recent=[])
        self.assertIn('Not yet verified',e.get_template('communication_settings.html').render(**f)); self.assertIn('provider acceptance',e.get_template('communications_admin.html').render(**f))
