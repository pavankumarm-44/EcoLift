"""Pure logistics and strict Jinja regression checks (no DB or provider calls)."""
import unittest
from datetime import datetime,timezone,timedelta,date
from decimal import Decimal
from urllib.parse import urlparse,parse_qs
from booking_rules import SLOTS
from logistics_rules import coordinate,gps_sample,fresh,eta_range,distance_km,ordered_route,map_overview,dispatch_choice,map_url,directions_url
from test_templates import fixtures,fixture_env

class LogisticsTests(unittest.TestCase):
    def setUp(self):
        self.now=datetime(2026,12,11,12,0,tzinfo=timezone.utc)
        self.sample=dict(lat=12.97,lon=77.59,accuracy_m=25,captured_at=self.now-timedelta(seconds=20),received_at=self.now-timedelta(seconds=15),expires_at=self.now+timedelta(minutes=30))
        self.stops=[dict(id=1,slot=SLOTS[1],lat=12.9701,lon=77.5901),dict(id=2,slot=SLOTS[0],lat=12.99,lon=77.62),dict(id=3,slot=SLOTS[0],lat=12.98,lon=77.60)]
    def test_coordinate_validation(self):
        self.assertEqual(coordinate('12.9716123','77.5946'),(12.971612,77.5946))
        for lat,lon in [('nan',0),(0,'inf'),(91,0),(0,-181),('',0),(None,5)]:
            with self.subTest(lat=lat,lon=lon),self.assertRaises(ValueError): coordinate(lat,lon)
    def test_gps_valid_reading(self):
        self.assertEqual(gps_sample(12.97,77.59,25,self.now.timestamp()*1000,self.now),(12.97,77.59,25,self.now))
        self.assertEqual(gps_sample(0,0,.001,self.now.timestamp()*1000,self.now)[2],.1)
    def test_gps_rejects_old_future_and_inaccurate_samples(self):
        for accuracy,when in [(0,self.now),(1001,self.now),('nan',self.now),(10,self.now-timedelta(seconds=121)),(10,self.now+timedelta(seconds=16))]:
            with self.subTest(accuracy=accuracy,when=when),self.assertRaises(ValueError): gps_sample(12,77,accuracy,when.timestamp()*1000,self.now)
    def test_gps_freshness(self):
        self.assertTrue(fresh(self.sample,self.now)); self.assertFalse(fresh(None,self.now))
        for k,val in [('captured_at',self.now-timedelta(seconds=121)),('received_at',self.now-timedelta(seconds=121)),('expires_at',self.now),('captured_at',None)]:
            self.assertFalse(fresh({**self.sample,k:val},self.now))
    def test_eta_requires_fresh_sample_and_pin(self):
        self.assertIsNone(eta_range(None,(12.98,77.6),self.now));self.assertIsNone(eta_range(self.sample,None,self.now))
        self.assertIsNone(eta_range(self.sample,(12.98,77.6),self.now+timedelta(minutes=5)))
        result=eta_range(self.sample,(12.98,77.6),self.now);self.assertGreater(result['km'],0);self.assertGreater(result['high'],result['low'])
    def test_haversine_known_distance(self):
        self.assertAlmostEqual(distance_km((0,0),(0,1)),111.195,places=2);self.assertEqual(distance_km((12.97,77.59),(12.97,77.59)),0)
    def test_route_respects_windows(self):
        route,total=ordered_route(self.stops,(12.97,77.59));self.assertEqual([x['id'] for x in route],[3,2,1]);self.assertEqual([x['sequence'] for x in route],[1,2,3]);self.assertGreater(total,0)
        self.assertEqual(ordered_route([], (0,0)),([],0));self.assertNotIn('sequence',self.stops[0])
        with self.assertRaises(ValueError): ordered_route([dict(id=1,slot='bad',lat=0,lon=0)],(0,0))
    def test_coordinate_schematic_bounds(self):
        route,_=ordered_route(self.stops,(12.97,77.59));points=map_overview((12.97,77.59),route)
        self.assertEqual([p['label'] for p in points],['D','1','2','3']);self.assertTrue(all(20<=p['x']<=320 and 20<=p['y']<=200 for p in points));self.assertEqual(map_overview((0,0),[]),[dict(x=170,y=110,label='D')])
    def test_map_link_coordinates(self):
        self.assertEqual(parse_qs(urlparse(map_url(12.97,77.59)).query)['query'],['12.97,77.59'])
        fields=parse_qs(urlparse(directions_url((0,0),(1,2))).query);self.assertEqual(fields['destination'],['1.0,2.0']);self.assertEqual(fields['travelmode'],['driving'])
    def test_dispatch_capacity_and_load(self):
        b=dict(status='confirmed',slot=SLOTS[0],weight_kg=Decimal('25'));workers=[dict(id=1),dict(id=2)];vehicles=[dict(id=10,capacity_kg=Decimal('15')),dict(id=11,capacity_kg=Decimal('40')),dict(id=12,capacity_kg=Decimal('30'))]
        self.assertEqual(dispatch_choice(b,workers,vehicles,{(1,SLOTS[1])},set()),(2,12))
        self.assertEqual(dispatch_choice(b,workers,vehicles,{(2,SLOTS[0])},{(12,SLOTS[0])}),(1,11))
        self.assertIsNone(dispatch_choice(b,workers,vehicles,{(1,SLOTS[0]),(2,SLOTS[0])},set()))
        self.assertIsNone(dispatch_choice({**b,'weight_kg':100},workers,vehicles,set(),set()))
        self.assertIsNone(dispatch_choice({**b,'status':'requested'},workers,vehicles,set(),set()))
    def test_tracking_role_rendering(self):
        env=fixture_env();base=fixtures();b={**base['b'],'status':'in_progress'}
        for role in ['customer','worker','admin']:
            ctx=dict(base,b=b,role=role,pin=dict(lat=12.97,lon=77.59),pin_link=map_url(12.97,77.59),live=True,fresh_for_seconds=80,eta=dict(low=4,high=12,km=1.5),sample_time='2026-12-11 12:00:00',location_link=map_url(12.98,77.60) if role=='admin' else None,can_share=role=='worker')
            html=env.get_template('tracking.html').render(**ctx);self.assertIn('4–12 min',html)
            self.assertEqual('data-gps-consent' in html,role=='worker');self.assertEqual('Verify pickup coordinate' in html,role=='admin');self.assertEqual('data-tracking-map' in html,role=='admin')
    def test_tracking_unavailable(self):
        ctx=dict(fixtures(),role='customer',pin=None,pin_link=None,live=False,fresh_for_seconds=0,eta=None,sample_time=None,location_link=None,can_share=False)
        html=fixture_env().get_template('tracking.html').render(**ctx);self.assertIn('No fresh shared worker position',html);self.assertNotIn('data-tracking-map',html)
    def test_logistics_empty_and_populated_templates(self):
        env=fixture_env();f=fixtures();day=date(2026,12,11)
        ctx=dict(f,zones=[],zone=None,pins=[],workers=[],vehicles=[],day=day,start=day-timedelta(days=6),jobs=[],route=[],total=0,unpinned=[],tracking=[],daily=[],measured=[],usage=[],alerts=[],available_pins=[],now=self.now,map_points=[])
        self.assertIn('No zones configured',env.get_template('logistics.html').render(**ctx))
        zone=dict(id=1,name='Central',depot_lat=12.97,depot_lon=77.59,is_active=True)
        row=dict(f['b'],slot=SLOTS[0],lat=12.98,lon=77.6,worker_name='Worker',registration='KA-01-TEST',map_url=map_url(12.98,77.6),directions=directions_url((12.97,77.59),(12.98,77.6)),leg_km=1.5,sequence=1)
        ctx.update(zones=[zone],zone=zone,pins=[dict(pincode='560001',name='Central')],workers=[dict(id=2,name='Worker',logistics_zone_id=1)],vehicles=[dict(id=1,registration='KA-01-TEST',capacity_kg=50,status='available',logistics_zone_id=1)],route=[row],total=1.5,unpinned=[f['b']],tracking=[dict(self.sample,booking_id=1,worker_name='Worker',map_url=map_url(12.97,77.59),eta=dict(low=1,high=8))],daily=[dict(pickup_date=day,total=2,completed=1,cancelled=0,estimated_kg=5)],measured=[dict(pickup_date=day,measured_jobs=1,failed=0,declined=0,actual_kg=6)],usage=[dict(registration='KA-01-TEST',status='available',used_slots=1,jobs=1,planned_kg=5,utilization=2.9)],alerts=[dict(booking_id=1,message='Test alert',created_at=self.now)],available_pins=['560001'],map_points=map_overview((12.97,77.59),[row]))
        html=env.get_template('logistics.html').render(**ctx);self.assertIn('Central · suggested pickup order',html);self.assertIn('2.9%',html);self.assertIn('Test alert',html)

if __name__=='__main__':unittest.main()
