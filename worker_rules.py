"""Pure rules used by worker routes and tests."""
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from urllib.parse import urlencode

def actual_weight(value):
    try: kg=Decimal(str(value))
    except (InvalidOperation, ValueError): raise ValueError('Enter a valid measured weight.') from None
    if not kg.is_finite() or not Decimal('0.01')<=kg<=1000:
        raise ValueError('Measured weight must be 0.01–1000 kg.')
    return kg.quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)

def transition(status,accepted,action):
    if action=='accept' and status=='assigned' and not accepted: return 'assigned'
    if action=='decline' and status=='assigned' and not accepted: return 'confirmed'
    if action=='in_progress' and status=='assigned' and accepted: return 'in_progress'
    if action=='completed' and status=='in_progress': return 'completed'
    if action=='failed' and (status=='in_progress' or (status=='assigned' and accepted)): return 'confirmed'
    raise ValueError('This action is not available for the current job state.')

def navigation_url(address,pincode):
    return 'https://www.google.com/maps/dir/?'+urlencode({'api':1,'destination':f'{address}, {pincode}, India','travelmode':'driving'})
