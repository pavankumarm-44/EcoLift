"""v1.0 booking, department, dispatch and handover policies."""
from decimal import Decimal, ROUND_HALF_UP
import hashlib,hmac,secrets,os
from booking_rules import quote,MONEY

DEPARTMENT_TABS={
 'owner':('overview','bookings','fleet','workers','areas','slots','pricing','cancellations','refunds','roles','audit','reports','customers'),
 'operations':('overview','bookings','fleet','workers','areas','slots','cancellations','reports'),
 'finance':('pricing','refunds'), 'support':('customers',), 'viewer':(),
}
MAX_SLOT_JOBS=max(1,min(20,int(os.getenv('WORKER_MAX_PICKUPS_PER_SLOT','5'))))

def department_tabs(role): return DEPARTMENT_TABS.get(role,())

def split_quote(value,unit,service,categories,fees,minimum):
    if not 1<=len(categories)<=4: raise ValueError('Choose 1–4 waste categories.')
    if len({c['code'] for c in categories})!=len(categories): raise ValueError('Choose distinct waste categories.')
    q=quote(value,unit,service,0,fees,minimum)
    cents=int(q['kg']*100); n=len(categories)
    if cents<n: raise ValueError('Enter more weight for the selected categories.')
    base,extra=divmod(cents,n); lines=[]; subtotal=Decimal(0)
    for i,c in enumerate(categories):
        kg=Decimal(base+(i<extra))/100; rate=Decimal(c['rate_per_kg']); charge=(kg*rate).quantize(MONEY,rounding=ROUND_HALF_UP); subtotal+=charge
        lines.append(dict(code=c['code'],name=c['name'],kg=str(kg),rate=str(rate),charge=str(charge)))
    total=max(minimum,subtotal+q['fee']).quantize(MONEY,rounding=ROUND_HALF_UP)
    if total>Decimal('99999999.99'): raise ValueError('Booking total exceeds the supported amount.')
    q.update(subtotal=subtotal,total=total,rate=(subtotal/q['kg']).quantize(MONEY,rounding=ROUND_HALF_UP),lines=lines)
    return q

def dispatch_eligible(b,wid,vehicle,occupied,limit=MAX_SLOT_JOBS):
    same=[r for r in occupied if r['slot']==b['slot'] and r.get('id')!=b.get('id')]
    jobs=[r for r in same if r['worker_id']==wid]
    if len(jobs)>=limit: return False
    vid=vehicle['id'] if vehicle else None
    if any(r['vehicle_id'] is not None and r['vehicle_id']!=vid for r in jobs): return False
    if not vehicle: return True
    used=[r for r in same if r['vehicle_id']==vid]
    if any(r['worker_id']!=wid for r in used): return False
    return sum((Decimal(r['weight_kg']) for r in used),Decimal(0))+Decimal(b['weight_kg'])<=Decimal(vehicle['capacity_kg'])

def multi_dispatch_choice(b,workers,vehicles,occupied):
    if b['status']!='confirmed': return None
    pairs=[(w['id'],v['id'],v['capacity_kg']) for w in workers for v in vehicles if dispatch_eligible(b,w['id'],v,occupied)]
    if not pairs: return None
    wid,vid,_=min(pairs,key=lambda p:(sum(r['worker_id']==p[0] for r in occupied),p[2],p[0],p[1]))
    return wid,vid

def handover_code(): return f'{secrets.randbelow(1000000):06d}'
def handover_digest(secret,bid,worker,amount,nonce,code):
    return hmac.new(str(secret).encode(),f'cash:{bid}:{worker}:{amount}:{nonce}:{code}'.encode(),hashlib.sha256).hexdigest()
def handover_matches(secret,bid,worker,amount,nonce,code,expected):
    return isinstance(code,str) and len(code)==6 and code.isascii() and code.isdigit() and hmac.compare_digest(handover_digest(secret,bid,worker,amount,nonce,code),expected)

def customer_event_message(bid,stage):
    return {'requested':f'Pickup #{bid} created.', 'in_progress':f'Pickup #{bid} is in transit.', 'completed':f'Pickup #{bid} completed.'}.get(stage)
