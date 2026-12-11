"""Conservative sustainability accounting; no unverified diversion or default emissions claims."""
from decimal import Decimal, InvalidOperation, ROUND_DOWN
DIVERTED={'recycled','reused','composted'}
DESTINATIONS=tuple(sorted(DIVERTED|{'landfill','other'}))
def quantity(value, maximum=1000, precision='0.01', allow_zero=False):
    try: n=Decimal(str(value))
    except (InvalidOperation, ValueError): raise ValueError('Enter a valid number.') from None
    if not n.is_finite() or n<0 or n>maximum or (not allow_zero and n==0): raise ValueError('Quantity is outside the allowed range.')
    result=n.quantize(Decimal(precision),rounding=ROUND_DOWN)
    if not allow_zero and result==0: raise ValueError('Quantity is too small.')
    return result

def validate_movement(weight, measured, recorded, destination, partner, reference):
    n=quantity(weight)
    if measured is None: raise ValueError('A verified worker weight is required.')
    if n+Decimal(recorded)>Decimal(measured): raise ValueError('Material weight exceeds unallocated measured collection weight.')
    if destination not in DESTINATIONS: raise ValueError('Select a valid destination.')
    if destination in DIVERTED and not partner: raise ValueError('Choose a recycling partner for a diverted material.')
    if not reference or len(reference.strip())<3: raise ValueError('Enter a facility receipt or handover reference.')
    return n

def impact_summary(measured, movements):
    measured=Decimal(measured or 0); tracked=diverted=covered=carbon=Decimal(0)
    for m in movements:
        w=Decimal(m['weight_kg']); tracked+=w
        if m['destination'] in DIVERTED:
            diverted+=w
            if m['factor_snapshot'] is not None:
                covered+=w; carbon+=w*Decimal(m['factor_snapshot'])
    points=int(diverted) # informational, non-monetary, one point per whole verified kg
    return dict(measured=measured,tracked=tracked,diverted=diverted,untracked=max(Decimal(0),measured-tracked),rate=(diverted*100/measured if measured else None),covered=covered,carbon=carbon if covered else None,points=points,tier='Champion' if points>=100 else 'Advocate' if points>=25 else 'Starter')
