"""Pure route, GPS and dispatch policies. Coordinates are never synthesized."""
from datetime import datetime, timedelta, timezone
from math import asin, cos, radians, sin, sqrt, isfinite, ceil
from urllib.parse import urlencode
from booking_rules import SLOTS

GPS_FRESH_SECONDS = 120
GPS_MAX_ACCURACY = 1000
GPS_SHARE_MINUTES = 120


def coordinate(lat, lon):
    try: lat, lon = float(lat), float(lon)
    except (ValueError, TypeError, OverflowError): raise ValueError('Enter valid latitude and longitude.') from None
    if not isfinite(lat) or not isfinite(lon) or not -90 <= lat <= 90 or not -180 <= lon <= 180:
        raise ValueError('Coordinates are outside valid ranges.')
    return round(lat, 6), round(lon, 6)


def gps_sample(lat, lon, accuracy, captured_ms, now):
    lat, lon = coordinate(lat, lon)
    try:
        accuracy = float(accuracy)
        captured = datetime.fromtimestamp(float(captured_ms)/1000, timezone.utc)
    except (TypeError, ValueError, OverflowError, OSError): raise ValueError('Invalid device location sample.') from None
    if not isfinite(accuracy) or not 0 < accuracy <= GPS_MAX_ACCURACY:
        raise ValueError('Location accuracy is too low. Try again outdoors.')
    age = (now - captured).total_seconds()
    if not -15 <= age <= GPS_FRESH_SECONDS: raise ValueError('Location is stale. Request a fresh device reading.')
    return lat, lon, max(0.1,round(accuracy, 1)), captured


def distance_km(a, b):
    lat1, lon1 = map(radians, coordinate(*a)); lat2, lon2 = map(radians, coordinate(*b))
    h = sin((lat2-lat1)/2)**2 + cos(lat1)*cos(lat2)*sin((lon2-lon1)/2)**2
    return 6371.0088 * 2 * asin(sqrt(min(1, max(0, h))))


def fresh(sample, now):
    if not sample or not sample.get('captured_at') or not sample.get('received_at') or not sample.get('expires_at'): return False
    return (now < sample['expires_at'] and -15 <= (now-sample['captured_at']).total_seconds() <= GPS_FRESH_SECONDS
            and 0 <= (now-sample['received_at']).total_seconds() <= GPS_FRESH_SECONDS)


def eta_range(sample, destination, now):
    """Planning estimate only: not a road route, traffic forecast or promise."""
    if not destination or not fresh(sample, now): return None
    km = distance_km((sample['lat'],sample['lon']), destination)
    # Conservative planning assumptions: 1.4x straight-line distance, 15–30 km/h.
    road = 1.4 * km
    uncertainty = float(sample['accuracy_m'])/1000
    low = max(1, ceil(max(0,road-uncertainty)/30*60))
    high = max(low+4, ceil((road+uncertainty)/15*60)+5)
    return dict(km=round(km,2), low=low, high=high)


def ordered_route(stops, origin):
    """Nearest-neighbour within each time window; never move a stop ahead of its slot."""
    if any(s['slot'] not in SLOTS for s in stops): raise ValueError('Unknown collection time window.')
    pending = list(stops); result=[]; point = coordinate(*origin); total=0.0
    for slot in SLOTS:
        bucket=[s for s in pending if s['slot']==slot]
        while bucket:
            stop=min(bucket,key=lambda s:(distance_km(point,(s['lat'],s['lon'])),s['id']))
            km=distance_km(point,(stop['lat'],stop['lon'])); total+=km
            result.append({**stop,'leg_km':round(km,2),'sequence':len(result)+1})
            point=(stop['lat'],stop['lon']); bucket.remove(stop)
    return result,round(total,2)


def map_url(lat,lon):
    lat,lon=coordinate(lat,lon)
    return 'https://www.google.com/maps/search/?'+urlencode({'api':1,'query':f'{lat},{lon}'})


def directions_url(origin,destination):
    a=coordinate(*origin);b=coordinate(*destination)
    return 'https://www.google.com/maps/dir/?'+urlencode({'api':1,'origin':f'{a[0]},{a[1]}','destination':f'{b[0]},{b[1]}','travelmode':'driving'})


def dispatch_choice(booking,workers,vehicles,occupied_workers,occupied_vehicles):
    """Choose least-loaded worker and smallest sufficient vehicle, with stable ties.
    Inputs are prefiltered for active/zone/date availability by the database query.
    Occupied sets hold (resource_id, slot) including all zones on that date.
    """
    if booking['status']!='confirmed': return None
    w=[x for x in workers if (x['id'],booking['slot']) not in occupied_workers]
    v=[x for x in vehicles if x['capacity_kg']>=booking['weight_kg'] and (x['id'],booking['slot']) not in occupied_vehicles]
    if not w or not v: return None
    counts={x['id']:sum(1 for uid,_ in occupied_workers if uid==x['id']) for x in w}
    return min(w,key=lambda x:(counts[x['id']],x['id']))['id'],min(v,key=lambda x:(x['capacity_kg'],x['id']))['id']


def map_overview(origin, route):
    """Project actual coordinates to a bounded schematic, preserving local aspect ratio."""
    coords=[coordinate(*origin)]+[coordinate(s['lat'],s['lon']) for s in route]
    scale_lon=max(0.01,cos(radians(coords[0][0])))
    xs=[(lon-coords[0][1])*scale_lon for lat,lon in coords];ys=[lat-coords[0][0] for lat,lon in coords]
    span=max((max(xs)-min(xs))/290,(max(ys)-min(ys))/170,0.000001)
    mx=(max(xs)+min(xs))/2;my=(max(ys)+min(ys))/2
    return [dict(x=round(170+(x-mx)/span,1),y=round(110-(y-my)/span,1),label='D' if i==0 else str(i)) for i,(x,y) in enumerate(zip(xs,ys))]
