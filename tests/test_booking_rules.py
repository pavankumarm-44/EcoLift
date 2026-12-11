import unittest
from datetime import date, datetime, timedelta
from decimal import Decimal
from unittest.mock import patch
from zoneinfo import ZoneInfo
import booking_rules as r

class BookingRulesTests(unittest.TestCase):
    def test_minimum(self): self.assertEqual(r.quote(1,'kg','standard',30)['total'],max(r.MINIMUM,Decimal('30.00')))
    def test_bag_conversion(self): self.assertEqual(r.quote(2,'bags','standard',30)['kg'],2*r.UNITS['bags'])
    def test_service_fee(self): self.assertEqual(r.quote(20,'kg','special',30)['total'],max(r.MINIMUM,Decimal('600')+r.SERVICES['special']))
    def test_bulk_limit(self):
        with self.assertRaises(ValueError): r.quote(101,'kg','standard',30)
        self.assertEqual(r.quote(101,'kg','bulk',30)['kg'],Decimal('101'))
    def test_invalid_quantities(self):
        for val in ['NaN','Infinity','-1','0','garbage','0.000001']:
            with self.subTest(value=val),self.assertRaises(ValueError): r.quote(val,'kg','standard',30)
    def test_invalid_unit_and_service(self):
        for unit,service in [('bad','standard'),('kg','bad')]:
            with self.assertRaises(ValueError): r.quote(5,unit,service,30)
    def test_monthly_clamp(self):
        with patch.object(r,'today',return_value=date(2027,1,20)):
            self.assertEqual(r.schedule(date(2027,1,31),'monthly',3),[date(2027,1,31),date(2027,2,28),date(2027,3,31)])
    def test_recurring_days(self):
        d=date(2027,1,20)
        with patch.object(r,'today',return_value=d):
            self.assertEqual(r.schedule(d,'daily',3),[d,d+timedelta(days=1),d+timedelta(days=2)])
            self.assertEqual(r.schedule(d,'weekly',3),[d,d+timedelta(days=7),d+timedelta(days=14)])
    def test_recurring_bounds(self):
        d=date(2027,1,20)
        with patch.object(r,'today',return_value=d):
            for day,pattern,count in [(d-timedelta(days=1),'once',1),(d+timedelta(days=31),'once',1),(d,'weekly',13),(d,'bad',2)]:
                with self.assertRaises(ValueError):r.schedule(day,pattern,count)
    def test_slot_cutoff(self):
        now=datetime(2027,1,20,10,0,tzinfo=ZoneInfo('Asia/Kolkata'))
        self.assertFalse(r.slot_open(now.date(),r.SLOTS[1],now));self.assertTrue(r.slot_open(now.date(),r.SLOTS[2],now))
        self.assertFalse(r.slot_open(now.date()-timedelta(days=1),r.SLOTS[2],now))
if __name__=='__main__':unittest.main()
