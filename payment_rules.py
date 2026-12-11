"""Money and provider validation, independent from Flask and database."""
from decimal import Decimal, InvalidOperation
import hashlib, hmac, re
from urllib.parse import urlparse

def paise(value):
    try: x=Decimal(str(value))
    except (InvalidOperation, ValueError): raise ValueError('Invalid amount.') from None
    if not x.is_finite() or x<=0 or x>Decimal('99999999.99') or x!=x.quantize(Decimal('.01')): raise ValueError('Invalid amount.')
    return int(x*100)

def rupees(value): return Decimal(value)/100

def signature_ok(raw, signature, secret):
    return bool(secret and isinstance(signature,str) and re.fullmatch(r'[0-9a-fA-F]{64}',signature) and hmac.compare_digest(hmac.new(secret.encode(),raw,hashlib.sha256).hexdigest(),signature.lower()))

def provider_id(value,prefix):
    if not isinstance(value,str) or not re.fullmatch(re.escape(prefix)+r'[A-Za-z0-9]{1,65}',value): raise ValueError('Invalid gateway identifier.')
    return value

def hosted_url(value):
    u=urlparse(value or '')
    if u.scheme!='https' or u.hostname not in {'rzp.io','razorpay.com','pay.razorpay.com'} or u.username or u.password or u.port not in (None,443): raise ValueError('Unexpected payment link address.')
    return value

def validate_link(link, row):
    if link.get('reference_id')!=row['reference'] or link.get('currency')!='INR' or link.get('amount')!=row['amount_paise'] or link.get('accept_partial') is not False: raise ValueError('Payment link amount or reference mismatch.')
    lid=provider_id(link.get('id'),'plink_')
    if row.get('gateway_link_id') and row['gateway_link_id']!=lid: raise ValueError('Payment link ID mismatch.')
    return lid

def captured_payment(link,payment,row):
    validate_link(link,row)
    pid=provider_id(payment.get('id'),'pay_')
    ids={p.get('payment_id') for p in (link.get('payments') or []) if isinstance(p,dict)}
    if link.get('status')!='paid' or link.get('amount_paid')!=row['amount_paise'] or pid not in ids or payment.get('status')!='captured' or payment.get('currency')!='INR' or payment.get('amount')!=row['amount_paise']: raise ValueError('Payment not verified as fully captured.')
    return pid

def validate_refund(entity, payment_id, amount, receipt):
    rid=provider_id(entity.get('id'),'rfnd_')
    if entity.get('payment_id')!=payment_id or entity.get('amount')!=amount or entity.get('currency')!='INR' or entity.get('receipt')!=receipt or entity.get('status') not in {'pending','processed','failed'}: raise ValueError('Refund details do not match the approved request.')
    return rid,entity['status']
