from datetime import datetime, timedelta, date
from zoneinfo import ZoneInfo
from decimal import Decimal, ROUND_HALF_UP, InvalidOperation
import calendar
import os
SLOTS=('08:00–10:00','10:00–12:00','12:00–14:00','14:00–16:00','16:00–18:00')
CAPACITY=max(1,int(os.getenv('BOOKING_CAPACITY_PER_SLOT','12')))
MONEY=Decimal('0.01')
UNITS={'kg':Decimal('1'),'bags':Decimal(os.getenv('ESTIMATED_KG_PER_BAG','5')),'litres':Decimal(os.getenv('ESTIMATED_KG_PER_LITRE','0.2'))}
SERVICES={'standard':Decimal('0'),'special':Decimal(os.getenv('SPECIAL_SERVICE_FEE','50')),'bulk':Decimal(os.getenv('BULK_SERVICE_FEE','100'))}
MINIMUM=Decimal(os.getenv('MINIMUM_BOOKING_VALUE','99'))
if not all(x.is_finite() and x>0 for x in UNITS.values()) or not all(x.is_finite() and x>=0 for x in [*SERVICES.values(),MINIMUM]):
    raise ValueError('Invalid pricing configuration')

def today(): return datetime.now(ZoneInfo('Asia/Kolkata')).date()
def slot_open(day,slot,now=None):
    now=now or datetime.now(ZoneInfo('Asia/Kolkata'))
    return slot in SLOTS and (day>now.date() or (day==now.date() and now.strftime('%H:%M')<slot[:5]))

def quote(value,unit,service,rate,services=None,minimum=None):
    services=SERVICES if services is None else services
    minimum=MINIMUM if minimum is None else minimum
    if unit not in UNITS or service not in services: raise ValueError('Choose a valid unit and service')
    try: quantity=Decimal(str(value)); rate=Decimal(str(rate))
    except InvalidOperation: raise ValueError('Enter a valid quantity') from None
    if not quantity.is_finite() or not rate.is_finite() or rate<0 or quantity<=0 or quantity>10000: raise ValueError('Enter a positive quantity within the supported range')
    quantity=quantity.quantize(MONEY,rounding=ROUND_HALF_UP)
    kg=(quantity*UNITS[unit]).quantize(MONEY,rounding=ROUND_HALF_UP)
    if kg<=0 or kg>(1000 if service=='bulk' else 100): raise ValueError('Choose up to 100 kg, or bulk service up to 1000 kg')
    fee=services[service]; subtotal=(kg*rate).quantize(MONEY,rounding=ROUND_HALF_UP)
    total=max(minimum,subtotal+fee).quantize(MONEY,rounding=ROUND_HALF_UP)
    if total>Decimal("99999999.99"): raise ValueError("Booking total exceeds the supported amount")
    return dict(quantity=quantity,kg=kg,rate=rate,fee=fee,minimum=minimum,subtotal=subtotal,total=total)

def schedule(first,pattern,count):
    if first<today() or first>today()+timedelta(days=30): raise ValueError('First pickup must be within 30 days')
    if pattern=='once': return [first]
    if pattern not in ('daily','weekly','monthly') or not 2<=count<=12: raise ValueError('Recurring pickups require 2–12 occurrences')
    result=[]
    for i in range(count):
        if pattern=='monthly':
            year,month=divmod(first.year*12+first.month-1+i,12); month+=1
            d=date(year,month,min(first.day,calendar.monthrange(year,month)[1]))
        else: d=first+timedelta(days=i*(1 if pattern=='daily' else 7))
        if d>today()+timedelta(days=366): raise ValueError('Recurring schedule exceeds one year')
        result.append(d)
    return result
