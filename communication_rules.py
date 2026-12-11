"""Pure validation helpers for account links and delivery."""
import hashlib, re, secrets
from urllib.parse import urlsplit

TOKEN_TTL={'verify': 1440,'reset':30}

def digest(value): return hashlib.sha256(value.encode('utf-8')).hexdigest()

def new_token():
    token=secrets.token_urlsafe(32)
    return token,digest(token)

def valid_token(token): return bool(re.fullmatch(r'[A-Za-z0-9_-]{43}',token or ''))

def phone_e164(value):
    value=re.sub(r'[ ()-]','',value or '')
    if re.fullmatch(r'[6-9][0-9]{9}',value): value='+91'+value
    return value if re.fullmatch(r'\+[1-9][0-9]{7,14}',value) else None

def public_origin(value):
    try:
        p=urlsplit(value or '')
        if p.scheme!='https' or not p.hostname or p.username or p.password or p.path not in ('','/') or p.query or p.fragment: return None
        return 'https://'+p.netloc
    except ValueError: return None

def phone_alert(message):
    # No addresses, names, payment amounts or account secrets leave the in-app centre.
    return 'EcoLift: You have a new service update. Sign in to your EcoLift account to view it.'
