"""Security primitives kept independent for tests."""
import hashlib,hmac,re

def bucket(secret, scope, value):
    return hmac.new(secret.encode(),(scope+'\0'+value).encode(),hashlib.sha256).hexdigest()

def valid_login_input(email,password):
    return bool(len(email)<=254 and re.fullmatch(r'[^@\s]+@[^@\s]+\.[^@\s]+',email) and 0<len(password)<=128)

def safe_label(value):
    return re.sub(r'[^A-Za-z0-9_.-]','_',str(value or 'unknown'))[:100]

def review_transition(current, new):
    if new not in {'reviewing','resolved','rejected'} or current not in {'requested','reviewing'}: raise ValueError('This privacy request is already closed or action is invalid.')
    return new
