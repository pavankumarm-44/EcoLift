"""Optional HTTPS/SMTP providers. Acceptance is not delivery confirmation."""
import os, json, base64, ssl, smtplib
from email.message import EmailMessage
from urllib.request import Request, urlopen
from urllib.parse import urlencode
from communication_rules import public_origin

def origin(): return public_origin(os.getenv('PUBLIC_BASE_URL') or ('https://'+os.environ['RENDER_EXTERNAL_HOSTNAME'] if os.getenv('RENDER_EXTERNAL_HOSTNAME') else ''))
def email_ready(): return bool((os.getenv('RESEND_API_KEY') and os.getenv('EMAIL_FROM')) or (os.getenv('SMTP_HOST') and os.getenv('SMTP_FROM')))
def message_ready(channel):
    return bool(os.getenv('TWILIO_ACCOUNT_SID') and os.getenv('TWILIO_AUTH_TOKEN') and os.getenv('TWILIO_'+channel.upper()+'_FROM') and os.getenv('TWILIO_'+channel.upper()+'_CONTENT_SID'))
def request_json(url,data,headers):
    with urlopen(Request(url,data=data,headers=headers),timeout=8) as response: return json.loads(response.read(65536))
def send_email(row):
    if os.getenv('RESEND_API_KEY') and os.getenv('EMAIL_FROM'):
        result=request_json('https://api.resend.com/emails',json.dumps({'from':os.environ['EMAIL_FROM'],'to':[row['recipient']],'subject':row['subject'],'text':row['body']}).encode(),{'Authorization':'Bearer '+os.environ['RESEND_API_KEY'],'Content-Type':'application/json','Idempotency-Key':f'ecolift-email-{row["id"]}'})
        if not result.get('id'): raise RuntimeError('Missing provider ID')
        return result['id']
    sender=os.environ['SMTP_FROM']; port=int(os.getenv('SMTP_PORT','587')); host=os.environ['SMTP_HOST']
    msg=EmailMessage(); msg['From']=sender; msg['To']=row['recipient']; msg['Subject']=row['subject']; msg['Message-ID']=f'<ecolift-{row["id"]}@{sender.split("@")[-1]}>'; msg.set_content(row['body'])
    client=smtplib.SMTP_SSL(host,port,timeout=8,context=ssl.create_default_context()) if port==465 else smtplib.SMTP(host,port,timeout=8)
    with client as smtp:
        if port!=465: smtp.starttls(context=ssl.create_default_context())
        if os.getenv('SMTP_USER'): smtp.login(os.environ['SMTP_USER'],os.environ['SMTP_PASSWORD'])
        refused=smtp.send_message(msg)
        if refused: raise RuntimeError('Recipient refused')
    return msg['Message-ID']
def send_message(row):
    channel=row['channel']; sid=os.environ['TWILIO_ACCOUNT_SID']; auth=base64.b64encode((sid+':'+os.environ['TWILIO_AUTH_TOKEN']).encode()).decode()
    prefix='whatsapp:' if channel=='whatsapp' else ''; sender=os.environ['TWILIO_'+channel.upper()+'_FROM'].removeprefix('whatsapp:')
    data={'From':prefix+sender,'To':prefix+row['recipient'],'ContentSid':os.environ['TWILIO_'+channel.upper()+'_CONTENT_SID']}
    # Configure a fixed approved template with no variables; no free-form messages.
    result=request_json(f'https://api.twilio.com/2010-04-01/Accounts/{sid}/Messages.json',urlencode(data).encode(),{'Authorization':'Basic '+auth,'Content-Type':'application/x-www-form-urlencoded'})
    if not result.get('sid'): raise RuntimeError('Missing provider ID')
    return result['sid'],result.get('status','accepted')
