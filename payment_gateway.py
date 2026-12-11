"""Hosted Razorpay checkout, no card/UPI credentials handled by EcoLift."""
import os, json, base64
from urllib.request import Request, urlopen
from urllib.error import URLError, HTTPError
from urllib.parse import urlencode

class GatewayError(ValueError): pass

def mode():
    key=os.getenv('RAZORPAY_KEY_ID',''); secret=os.getenv('RAZORPAY_KEY_SECRET','')
    if not secret: return None
    if key.startswith('rzp_test_'): return 'test'
    if key.startswith('rzp_live_'): return 'live' if os.getenv('RAZORPAY_ENABLE_LIVE','false').lower()=='true' else None
    return None

def api(path, data=None, headers=None):
    if not mode(): raise GatewayError('Online payments are not configured.')
    token=base64.b64encode((os.environ['RAZORPAY_KEY_ID']+':'+os.environ['RAZORPAY_KEY_SECRET']).encode()).decode()
    req=Request('https://api.razorpay.com/v1/'+path,data=None if data is None else json.dumps(data).encode(),headers={'Authorization':'Basic '+token,'Content-Type':'application/json',**(headers or {})})
    try:
        with urlopen(req,timeout=10) as response: return json.load(response)
    except (URLError,TimeoutError,ValueError,OSError): raise GatewayError('Gateway request did not complete. Check payment status before retrying; do not pay twice.') from None
