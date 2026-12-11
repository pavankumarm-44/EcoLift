"""Logistics routes. GPS sharing is explicit, limited to active work and short lived."""
from datetime import date,datetime,timedelta,timezone
from zoneinfo import ZoneInfo
from hashlib import sha256
from secrets import token_urlsafe,compare_digest
from flask import abort,flash,g,jsonify,redirect,render_template,request,url_for
from booking_rules import SLOTS,slot_open
from logistics_rules import coordinate,gps_sample,fresh,eta_range,ordered_route,map_url,directions_url,dispatch_choice,GPS_SHARE_MINUTES,map_overview,GPS_FRESH_SECONDS


def register_logistics(app,core):
    connect=core['get_db']; admin=core['roles_required']('admin'); worker=core['roles_required']('worker'); login=core['login_required']; lock=core['lock_operations']; permission=core['admin_permission']; audit=core['audit']; notify=core['notify']; event=core['event']; booking_for=core['booking_for']; serviceable=core['serviceable']; today=core['today']; text=core['text']; fail=core['fail']

    def prune(db):
        db.execute("DELETE FROM worker_live_locations WHERE expires_at<=now() OR received_at<=now()-interval '10 minutes'")

    def selected_day(value):
        day=date.fromisoformat(value) if value else today()
        if not today()-timedelta(days=366)<=day<=today()+timedelta(days=366): raise ValueError('Select a date within one year.')
        return day

    def selected_zone(db,zid,active=True):
        row=db.execute('SELECT * FROM logistics_zones WHERE id=%s',(zid,)).fetchone()
        if not row or (active and not row['is_active']): raise ValueError('Choose an active zone.')
        return row

    def jobs_for_zone(db,day,zid):
        return db.execute("""SELECT b.*,p.lat,p.lon,u.name AS worker_name,v.registration,z.zone_id
        FROM bookings b JOIN logistics_zone_pins z ON z.pincode=b.pincode
        LEFT JOIN booking_locations p ON p.booking_id=b.id LEFT JOIN users u ON u.id=b.worker_id
        LEFT JOIN fleet_vehicles v ON v.id=b.vehicle_id WHERE b.pickup_date=%s AND z.zone_id=%s
        AND b.status IN ('confirmed','assigned','in_progress') ORDER BY b.slot,b.id""",(day,zid)).fetchall()

    @app.get('/admin/logistics')
    @admin
    def logistics_dashboard():
        permission('dispatch')
        try: day=selected_day(request.args.get('day')); zid=int(request.args.get('zone') or 0)
        except ValueError: return fail('Invalid date or zone.','admin_dashboard')
        with connect() as db:
            zones=db.execute('SELECT * FROM logistics_zones ORDER BY name').fetchall()
            zone=next((z for z in zones if z['id']==zid),None)
            if not zone and zones: zone=next((z for z in zones if z['is_active']),zones[0])
            pins=db.execute('SELECT p.*,z.name FROM logistics_zone_pins p JOIN logistics_zones z ON z.id=p.zone_id ORDER BY p.pincode').fetchall()
            workers=db.execute("SELECT id,name,logistics_zone_id FROM users WHERE role='worker' AND is_active ORDER BY name").fetchall()
            vehicles=db.execute('SELECT id,registration,capacity_kg,status,logistics_zone_id FROM fleet_vehicles ORDER BY registration').fetchall()
            jobs=jobs_for_zone(db,day,zone['id']) if zone else []
            unpinned=[j for j in jobs if j['lat'] is None or j['slot'] not in SLOTS]
            route,total=ordered_route([j for j in jobs if j['lat'] is not None and j['slot'] in SLOTS],(zone['depot_lat'],zone['depot_lon'])) if zone else ([],0)
            origin=(zone['depot_lat'],zone['depot_lon']) if zone else None
            for stop in route:
                dest=(stop['lat'],stop['lon']);stop['map_url']=map_url(*dest);stop['directions']=directions_url(origin,dest);origin=dest
            map_points=map_overview((zone['depot_lat'],zone['depot_lon']),route) if zone and route else []
            # A map plan is a zone-level suggestion, not a multi-vehicle schedule.
            tracking=db.execute("""SELECT l.*,b.pickup_date,b.slot,p.lat AS dest_lat,p.lon AS dest_lon,u.name AS worker_name
              FROM worker_live_locations l JOIN bookings b ON b.id=l.booking_id AND b.worker_id=l.worker_id
              JOIN users u ON u.id=l.worker_id LEFT JOIN booking_locations p ON p.booking_id=b.id
              WHERE b.status='in_progress' AND b.pickup_date=%s AND l.expires_at>now() AND u.is_active ORDER BY l.received_at DESC""",(today(),)).fetchall()
            now=datetime.now(timezone.utc)
            tracking=[r for r in tracking if fresh(r,now)]
            for r in tracking:
                r['map_url']=map_url(r['lat'],r['lon']);r['eta']=eta_range(r,(r['dest_lat'],r['dest_lon']) if r['dest_lat'] is not None else None,now)
            # Analytics use the selected date and six preceding pickup dates; historic slots are booking records, not telematics.
            start=day-timedelta(days=6)
            daily=db.execute("""SELECT pickup_date,count(*) AS total,count(*) FILTER(WHERE status='completed') AS completed,count(*) FILTER(WHERE status='cancelled') AS cancelled,coalesce(sum(weight_kg) FILTER(WHERE status='completed'),0) AS estimated_kg FROM bookings WHERE pickup_date BETWEEN %s AND %s GROUP BY pickup_date ORDER BY pickup_date""",(start,day)).fetchall()
            measured=db.execute("""SELECT pickup_date,count(*) FILTER(WHERE outcome='completed') AS measured_jobs,count(*) FILTER(WHERE outcome='failed') AS failed,count(*) FILTER(WHERE outcome='declined') AS declined,coalesce(sum(actual_weight) FILTER(WHERE outcome='completed'),0) AS actual_kg FROM worker_attempts WHERE pickup_date BETWEEN %s AND %s GROUP BY pickup_date ORDER BY pickup_date""",(start,day)).fetchall()
            usage=db.execute("""SELECT v.registration,v.status,count(DISTINCT (b.pickup_date,b.slot)) FILTER(WHERE b.id IS NOT NULL) AS used_slots, count(b.id) AS jobs,coalesce(sum(b.weight_kg),0) AS planned_kg FROM fleet_vehicles v LEFT JOIN bookings b ON b.vehicle_id=v.id AND b.pickup_date BETWEEN %s AND %s AND b.status IN ('assigned','in_progress','completed') GROUP BY v.id ORDER BY v.registration""",(start,day)).fetchall()
            for r in usage: r['utilization']=round(100*r['used_slots']/(7*len(SLOTS)),1)
            alerts=db.execute('SELECT * FROM logistics_alerts WHERE resolved_at IS NULL ORDER BY created_at DESC LIMIT 200').fetchall()
            available_pins=sorted(set(core['PINS'])|{r['pincode'] for r in db.execute('SELECT pincode FROM service_areas').fetchall()})
            available_pins=[p for p in available_pins if serviceable(db,p)]
        return render_template('logistics.html',zones=zones,zone=zone,pins=pins,workers=workers,vehicles=vehicles,day=day,start=start,jobs=jobs,route=route,total=total,unpinned=unpinned,tracking=tracking,daily=daily,measured=measured,usage=usage,alerts=alerts,available_pins=available_pins,now=now,map_points=map_points)

    @app.post('/admin/logistics/settings')
    @admin
    def logistics_settings():
        permission('dispatch'); action=request.form.get('action'); zid=0
        try:
            with connect() as db:
                lock(db)
                if action in ('zone_create','zone_edit'):
                    name=text('name',100)
                    if len(name)<2: raise ValueError('Enter a zone name.')
                    lat,lon=coordinate(request.form.get('lat'),request.form.get('lon'))
                    if action=='zone_create':
                        row=db.execute('INSERT INTO logistics_zones(name,depot_lat,depot_lon) VALUES(%s,%s,%s) ON CONFLICT(name) DO NOTHING RETURNING id',(name,lat,lon)).fetchone()
                        if not row: raise ValueError('Zone name already exists.')
                        zid=row['id']
                    else:
                        zid=int(request.form.get('zone_id') or 0); selected_zone(db,zid,False)
                        if db.execute('SELECT 1 FROM logistics_zones WHERE name=%s AND id<>%s',(name,zid)).fetchone(): raise ValueError('Zone name already exists.')
                        db.execute('UPDATE logistics_zones SET name=%s,depot_lat=%s,depot_lon=%s,is_active=%s WHERE id=%s',(name,lat,lon,request.form.get('active')=='on',zid))
                    audit(db,'logistics.'+action,zid)
                elif action=='pin':
                    pin=text('pincode',6); zid=int(request.form.get('zone_id') or 0)
                    if len(pin)!=6 or not pin.isascii() or not pin.isdigit(): raise ValueError('Enter a six-digit PIN code.')
                    if zid:
                        selected_zone(db,zid)
                        if not serviceable(db,pin): raise ValueError('Enable this PIN in Service Areas first.')
                        db.execute('INSERT INTO logistics_zone_pins(pincode,zone_id) VALUES(%s,%s) ON CONFLICT(pincode) DO UPDATE SET zone_id=EXCLUDED.zone_id',(pin,zid))
                    else: db.execute('DELETE FROM logistics_zone_pins WHERE pincode=%s',(pin,))
                    audit(db,'logistics.pin',f'{pin}:{zid}')
                elif action in ('worker_zone','vehicle_zone'):
                    target=int(request.form.get('resource_id') or 0); zid=int(request.form.get('zone_id') or 0)
                    if zid: selected_zone(db,zid)
                    if action=='worker_zone': row=db.execute("UPDATE users SET logistics_zone_id=%s WHERE id=%s AND role='worker' AND is_active RETURNING id",(zid or None,target)).fetchone()
                    else: row=db.execute('UPDATE fleet_vehicles SET logistics_zone_id=%s WHERE id=%s RETURNING id',(zid or None,target)).fetchone()
                    if not row: raise ValueError('Resource not found.')
                    audit(db,'logistics.'+action,f'{target}:{zid}')
                else: abort(400)
            flash('Logistics settings saved.','success')
        except (ValueError,OverflowError) as e: return fail(e,'logistics_dashboard')
        return redirect(url_for('logistics_dashboard',zone=zid))

    @app.post('/admin/logistics/dispatch')
    @admin
    def logistics_dispatch():
        permission('dispatch'); assigned=0; skipped=0
        try:
            day=selected_day(request.form.get('day')); zid=int(request.form.get('zone_id') or 0)
            if day<today(): raise ValueError('Cannot automatically dispatch past pickups.')
            with connect() as db:
                lock(db); selected_zone(db,zid)
                jobs=jobs_for_zone(db,day,zid)
                workers=db.execute("""SELECT u.id FROM users u WHERE u.role='worker' AND u.is_active AND u.logistics_zone_id=%s AND NOT EXISTS (SELECT 1 FROM worker_availability a WHERE a.worker_id=u.id AND a.work_date=%s AND NOT a.is_available) ORDER BY u.id""",(zid,day)).fetchall()
                vehicles=db.execute("SELECT id,capacity_kg FROM fleet_vehicles WHERE status='available' AND logistics_zone_id=%s ORDER BY id",(zid,)).fetchall()
                occupied=db.execute("SELECT worker_id,vehicle_id,slot FROM bookings WHERE pickup_date=%s AND status IN ('assigned','in_progress','completed')",(day,)).fetchall()
                ow={(r['worker_id'],r['slot']) for r in occupied if r['worker_id']};ov={(r['vehicle_id'],r['slot']) for r in occupied if r['vehicle_id']}
                for b in jobs:
                    if b['status']!='confirmed': continue
                    if not slot_open(day,b['slot']) or not serviceable(db,b['pincode']): skipped+=1;continue
                    pair=dispatch_choice(b,workers,vehicles,ow,ov)
                    if not pair: skipped+=1;continue
                    wid,vid=pair
                    db.execute("UPDATE bookings SET worker_id=%s,vehicle_id=%s,status='assigned',updated_at=now() WHERE id=%s AND status='confirmed'",(wid,vid,b['id']))
                    event(db,b['id'],'confirmed','assigned','Zone automatic dispatch'); audit(db,'logistics.auto_dispatch',b['id'])
                    notify(db,b['customer_id'],b['id'],f'Pickup #{b["id"]} assigned to the collection team.')
                    notify(db,wid,b['id'],f'Pickup #{b["id"]} assigned for {day}, {b["slot"]}. Review your worker dashboard.')
                    ow.add((wid,b['slot']));ov.add((vid,b['slot']));assigned+=1
            flash(f'Automatic dispatch: {assigned} assigned, {skipped} left for manual review.','success')
        except (ValueError,OverflowError) as e: return fail(e,'logistics_dashboard')
        return redirect(url_for('logistics_dashboard',day=day,zone=zid))

    @app.post('/admin/logistics/alerts')
    @admin
    def logistics_alert_scan():
        permission('dispatch')
        with connect() as db:
            lock(db);prune(db)
            n=scan_alerts(db,notify,today())
            audit(db,'logistics.alert_scan',n)
        flash(f'Alert scan finished: {n} new operational alerts.','success')
        return redirect(url_for('logistics_dashboard'))

    @app.cli.command('scan-logistics')
    def scan_logistics_command():
        with connect() as db:
            lock(db);prune(db);n=scan_alerts(db,notify,today())
        print(f'{n} new alerts. Expired location records pruned.')

    @app.route('/bookings/<int:bid>/tracking',methods=['GET','POST'])
    @login
    def booking_tracking(bid):
        role=g.user['role']
        if role=='admin': permission('dispatch')
        elif role not in ('worker','customer'): abort(403)
        if request.method=='POST':
            permission('dispatch')
            try:
                with connect() as db:
                    lock(db);b=booking_for(db,bid,True)
                    if b['status'] not in ('requested','confirmed','assigned','in_progress'): raise ValueError('This booking is closed.')
                    if request.form.get('action')=='clear':
                        db.execute('DELETE FROM booking_locations WHERE booking_id=%s',(bid,));audit(db,'logistics.pin_clear',bid)
                    else:
                        lat,lon=coordinate(request.form.get('lat'),request.form.get('lon'))
                        if request.form.get('confirmed')!='on': raise ValueError('Verify the coordinates against the pickup address first.')
                        db.execute('INSERT INTO booking_locations(booking_id,lat,lon,confirmed_by) VALUES(%s,%s,%s,%s) ON CONFLICT(booking_id) DO UPDATE SET lat=EXCLUDED.lat,lon=EXCLUDED.lon,confirmed_by=EXCLUDED.confirmed_by,confirmed_at=now()',(bid,lat,lon,g.user['id']));audit(db,'logistics.pin_set',bid)
                flash('Pickup coordinate updated.','success')
            except ValueError as e: return fail(e,'booking_tracking',bid=bid)
            return redirect(url_for('booking_tracking',bid=bid))
        with connect() as db:
            b=booking_for(db,bid); pin=db.execute('SELECT * FROM booking_locations WHERE booking_id=%s',(bid,)).fetchone()
            view=tracking_snapshot(db,b,pin,role)
        return render_template('tracking.html',b=b,pin=pin,pin_link=map_url(pin['lat'],pin['lon']) if pin else None,can_share=role=='worker' and b['status']=='in_progress' and b['pickup_date']==today(),role=role,**view)

    def tracking_snapshot(db,b,pin,role):
        sample=None
        if b['status']=='in_progress' and b['pickup_date']==today() and b['worker_id']:
            sample=db.execute('SELECT l.* FROM worker_live_locations l JOIN users u ON u.id=l.worker_id AND u.is_active WHERE l.booking_id=%s AND l.worker_id=%s',(b['id'],b['worker_id'])).fetchone()
        now=datetime.now(timezone.utc);live=fresh(sample,now)
        eta=eta_range(sample,(pin['lat'],pin['lon']) if pin else None,now)
        if eta and role=='customer': eta={k:eta[k] for k in ('low','high')}
        ttl=0
        if live:
            expiry=min(sample['captured_at']+timedelta(seconds=GPS_FRESH_SECONDS),sample['received_at']+timedelta(seconds=GPS_FRESH_SECONDS),sample['expires_at'])
            ttl=max(0,int((expiry-now).total_seconds()))
        return dict(live=live,eta=eta,fresh_for_seconds=ttl,location_link=map_url(sample['lat'],sample['lon']) if live and role=='admin' else None,sample_time=sample['captured_at'].astimezone(timezone.utc).strftime('%Y-%m-%d %H:%M:%S') if live else None)

    @app.get('/bookings/<int:bid>/tracking/status')
    @login
    def tracking_status(bid):
        role=g.user['role']
        if role=='admin': permission('dispatch')
        elif role not in ('worker','customer'): abort(403)
        with connect() as db:
            b=booking_for(db,bid); pin=db.execute('SELECT * FROM booking_locations WHERE booking_id=%s',(bid,)).fetchone()
            view=tracking_snapshot(db,b,pin,role)
        # Customers never receive exact worker coordinates or an external position link.
        return jsonify(state=b['status'],**view)

    @app.post('/worker/logistics/<int:bid>/location')
    @worker
    def worker_location(bid):
        uid=g.user['id'];action=request.form.get('action'); token=request.form.get('token','')
        # Stop requests are authenticated and can revoke even if assignment has changed.
        try:
            with connect() as db:
                lock(db);prune(db)
                if action=='stop':
                    db.execute('DELETE FROM worker_live_locations WHERE booking_id=%s AND worker_id=%s AND share_token_hash=%s',(bid,uid,sha256(token.encode()).hexdigest()))
                    return jsonify(status='stopped')
                if action not in ('start','update'): abort(400)
                b=booking_for(db,bid,True)
                if b['status']!='in_progress' or b['pickup_date']!=today() or not db.execute('SELECT 1 FROM worker_attendance WHERE worker_id=%s AND work_date=%s AND checked_out_at IS NULL',(uid,today())).fetchone(): raise ValueError('Location sharing is limited to your active collection during an active shift.')
                now=datetime.now(timezone.utc)
                lat,lon,accuracy,captured=gps_sample(request.form.get('lat'),request.form.get('lon'),request.form.get('accuracy'),request.form.get('captured_ms'),now)
                if action=='start':
                    if request.form.get('consent')!='yes': raise ValueError('Explicit consent is required.')
                    token=token_urlsafe(32);digest=sha256(token.encode()).hexdigest()
                    db.execute('DELETE FROM worker_live_locations WHERE worker_id=%s',(uid,))
                    db.execute('INSERT INTO worker_live_locations(booking_id,worker_id,share_token_hash,lat,lon,accuracy_m,captured_at,expires_at) VALUES(%s,%s,%s,%s,%s,%s,%s,%s)',(bid,uid,digest,lat,lon,accuracy,captured,now+timedelta(minutes=GPS_SHARE_MINUTES)))
                    return jsonify(status='sharing',token=token)
                row=db.execute('SELECT * FROM worker_live_locations WHERE booking_id=%s AND worker_id=%s AND expires_at>now() FOR UPDATE',(bid,uid)).fetchone()
                if not row or not compare_digest(row['share_token_hash'],sha256(token.encode()).hexdigest()): raise ValueError('Sharing expired or stopped. Start again if you wish.')
                if (now-row['received_at']).total_seconds()<15 or captured<=row['captured_at']: return jsonify(status='sharing',skipped=True)
                db.execute('UPDATE worker_live_locations SET lat=%s,lon=%s,accuracy_m=%s,captured_at=%s,received_at=now() WHERE booking_id=%s',(lat,lon,accuracy,captured,bid))
                return jsonify(status='sharing')
        except ValueError as e: return jsonify(status='error',message=str(e)),400


def scan_alerts(db,notify,day):
    """Deduplicate active issues; resolved issues may recur and create a new alert."""
    now=datetime.now(ZoneInfo('Asia/Kolkata')); issues={}
    rows=db.execute("""SELECT b.id,b.status,b.pickup_date,b.slot,b.vehicle_id,b.pincode,z.id AS zone_id,z.is_active AS zone_active,v.status AS vehicle_status,p.booking_id AS pinned
      FROM bookings b LEFT JOIN logistics_zone_pins zp ON zp.pincode=b.pincode LEFT JOIN logistics_zones z ON z.id=zp.zone_id
      LEFT JOIN fleet_vehicles v ON v.id=b.vehicle_id LEFT JOIN booking_locations p ON p.booking_id=b.id
      WHERE b.status IN ('requested','confirmed','assigned','in_progress')""").fetchall()
    for r in rows:
        bid=r['id'];d=r['pickup_date'];slot=r['slot'];state=r['status']
        if d<day or (d==day and slot in SLOTS and now.strftime('%H:%M')>=slot[-5:]): issues[(bid,'overdue')]=f'Pickup #{bid} is past its scheduled collection window.'
        if state=='confirmed' and d<=day+timedelta(days=1): issues[(bid,'unassigned')]=f'Pickup #{bid} is confirmed but unassigned.'
        if state=='confirmed' and not r['zone_active'] and d<=day+timedelta(days=1): issues[(bid,'zone_missing')]=f'Pickup #{bid} has no active dispatch zone.'
        if state in ('assigned','in_progress') and r['vehicle_status']!='available': issues[(bid,'vehicle')]=f'Pickup #{bid} has no available assigned vehicle.'
        if state in ('confirmed','assigned','in_progress') and not r['pinned'] and d<=day+timedelta(days=1): issues[(bid,'pin_missing')]=f'Pickup #{bid} has no confirmed map coordinate.'
    existing={(r['booking_id'],r['kind']):r['id'] for r in db.execute('SELECT id,booking_id,kind FROM logistics_alerts WHERE resolved_at IS NULL').fetchall()}
    for key,aid in existing.items():
        if key not in issues: db.execute('UPDATE logistics_alerts SET resolved_at=now() WHERE id=%s',(aid,))
    admins=db.execute("SELECT id FROM users WHERE role='admin' AND is_active AND admin_role IN ('owner','operations')").fetchall()
    count=0
    for (bid,kind),message in issues.items():
        if (bid,kind) in existing: continue
        row=db.execute('INSERT INTO logistics_alerts(booking_id,kind,message) VALUES(%s,%s,%s) ON CONFLICT (booking_id,kind) WHERE resolved_at IS NULL DO NOTHING RETURNING id',(bid,kind,message)).fetchone()
        if row:
            count+=1
            for admin in admins: notify(db,admin['id'],bid,message)
    return count
