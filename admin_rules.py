"""Small, independently testable operations policies."""
from decimal import Decimal, InvalidOperation
import csv, io

PERMISSIONS={
 'owner':{'dispatch','fleet','workers','areas','slots','pricing','refunds','roles','support','customers'},
 'operations':{'dispatch','fleet','workers','areas','slots'},
 'finance':{'pricing','refunds'}, 'support':{'support','customers'}, 'viewer':set(),
}

def permits(role, permission):
    return permission in PERMISSIONS.get(role,set())

def amount(value, maximum=Decimal('1000000'), positive=False):
    try: n=Decimal(str(value))
    except (InvalidOperation, ValueError): raise ValueError('Enter a valid amount.') from None
    if not n.is_finite() or n<0 or n>maximum or (positive and n<=0): raise ValueError('Amount is outside the permitted range.')
    result=n.quantize(Decimal('0.01'))
    if positive and result<=0: raise ValueError('Amount must be positive.')
    return result

def refund_transition(current, action):
    allowed={('requested','approve'):'approved',('requested','reject'):'rejected',('approved','record'):'recorded',('approved','reject'):'rejected'}
    if (current,action) not in allowed: raise ValueError('Invalid refund transition.')
    return allowed[current,action]

def safe_csv(value):
    if value is None: return ''
    text=str(value)
    if text.lstrip().startswith(('=','+','-','@')) or text.startswith(('\t','\r','\n')): return "'"+text
    return text

def csv_bytes(headers, rows):
    stream=io.StringIO(newline=''); writer=csv.writer(stream); writer.writerow(headers)
    writer.writerows([safe_csv(v) for v in row] for row in rows)
    return stream.getvalue().encode('utf-8-sig')
