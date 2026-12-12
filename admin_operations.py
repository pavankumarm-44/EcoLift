"""Admin operations routes; reuse application authentication and transaction helpers."""
from datetime import date,timedelta
from decimal import Decimal
import io,re
from flask import request, g, abort, flash, redirect, url_for, render_template, send_file
from werkzeug.security import generate_password_hash
import psycopg
from admin_rules import PERMISSIONS, permits, amount, refund_transition, csv_bytes
from release_rules import department_tabs

def register_operations(app, core):
    dbconn=core['get_db']; admin=core['roles_required']('admin'); check=core['admin_permission']; audit=core['audit']; lock=core['lock_operations']; text=core['text']; today=core['today']; slots=core['SLOTS']; pins=core['PINS']; capacity=core['CAPACITY']; pricing=core['pricing_config']
    tabs={'overview':'Overview','bookings':'Bookings & dispatch','fleet':'Fleet','workers':'Workers','areas':'Service areas','slots':'Slot capacity','pricing':'Pricing','cancellations':'Cancellations','refunds':'Refunds','roles':'Admin roles','audit':'Audit log','reports':'Reports','customers':'Customers'}
    statuses=['requested','confirmed','assigned','in_progress','completed','cancelled','rejected']
    def checked_id(name='id'):
        n=int(request.form.get(name,'0'))
        if n<=0: raise ValueError('Select a valid record.')
        return n
    def required(name,size):
        v=text(name,size)
        if not v: raise ValueError(f'{name.replace("_"," ").capitalize()} is required.')
        return v
    def filters():
        start=date.fromisoformat(request.args.get('start') or (today()-timedelta(days=30)).isoformat())
        end=date.fromisoformat(request.args.get('end') or (today()+timedelta(days=30)).isoformat())
        if end<start or (end-start).days>366: raise ValueError('Choose a date range of up to 366 days.')
        status=request.args.get('status','')
        if status and status not in statuses: raise ValueError('Invalid status.')
        query=request.args.get('q','').strip()[:100]
        return start,end,status,query
    def booking_rows(db,filters,limit=200):
        start,end,status,q=filters
        return db.execute("""SELECT b.*,u.name AS customer_name,w.name AS worker_name,v.registration FROM bookings b JOIN users u ON u.id=b.customer_id LEFT JOIN users w ON w.id=b.worker_id LEFT JOIN fleet_vehicles v ON v.id=b.vehicle_id WHERE b.pickup_date BETWEEN %s AND %s AND (%s='' OR b.status=%s) AND (%s='' OR CAST(b.id AS text)=%s OR u.name ILIKE %s OR b.pincode=%s) ORDER BY b.pickup_date DESC,b.id DESC LIMIT %s""",(start,end,status,status,q,q,'%'+q+'%',q,limit)).fetchall()
    @app.get('/admin/operations')
    @admin
    def operations():
        allowed=department_tabs(g.user['admin_role'])
        if not allowed: abort(403)
        tab=request.args.get('tab',allowed[0])
        if tab not in tabs: abort(404)
        if tab not in allowed: abort(403)
        context=dict(tab=tab,tabs={k:tabs[k] for k in allowed},rights=PERMISSIONS.get(g.user['admin_role'],set()),admin_roles=PERMISSIONS.keys(),slots=slots,today=today(),statuses=statuses)
        try:
            with dbconn() as db:
                if tab=='overview':
                    context['metrics']=db.execute("""SELECT count(*) FILTER(WHERE pickup_date=%s) AS today_pickups,count(*) FILTER(WHERE status='requested') AS pending,count(*) FILTER(WHERE status='in_progress') AS underway,count(*) FILTER(WHERE status='completed') AS completed,coalesce(sum(price_inr) FILTER(WHERE status='completed'),0) AS completed_value FROM bookings""",(today(),)).fetchone()
                    context['fleet_counts']=db.execute('SELECT status,count(*) AS n FROM fleet_vehicles GROUP BY status ORDER BY status').fetchall()
                    context['worker_count']=db.execute("SELECT count(*) AS n FROM users WHERE role='worker' AND is_active").fetchone()['n']
                    context['refund_count']=db.execute("SELECT count(*) AS n FROM refund_requests WHERE status IN ('requested','approved')").fetchone()['n'] if g.user['admin_role']=='owner' else 0
                elif tab in ('bookings','reports','cancellations'):
                    f=filters();context.update(start=f[0],end=f[1],selected_status=f[2],q=f[3]);
                    if tab=='cancellations':
                        context['rows']=[r for r in booking_rows(db,(f[0],f[1],'cancelled',f[3]),500)]+[r for r in booking_rows(db,(f[0],f[1],'rejected',f[3]),500)]
                    elif tab=='reports':
                        context['rows']=db.execute("SELECT status,count(*) AS n,coalesce(sum(weight_kg),0) AS weight,coalesce(sum(price_inr),0) AS value FROM bookings WHERE pickup_date BETWEEN %s AND %s GROUP BY status ORDER BY status",f[:2]).fetchall()
                    else:
                        context['rows']=booking_rows(db,f);context['workers']=db.execute("SELECT id,name FROM users WHERE role='worker' AND is_active ORDER BY name").fetchall();context['vehicles']=db.execute("SELECT * FROM fleet_vehicles WHERE status='available' ORDER BY registration").fetchall()
                elif tab=='fleet': context['rows']=db.execute('SELECT * FROM fleet_vehicles ORDER BY registration').fetchall()
                elif tab in ('workers','customers','roles'):
                    role={'workers':'worker','customers':'customer','roles':'admin'}[tab];q=request.args.get('q','').strip()[:100];context['q']=q
                    context['rows']=db.execute("SELECT u.id,u.name,u.email,u.phone,u.is_active,u.admin_role,(SELECT count(*) FROM bookings b WHERE b.customer_id=u.id OR b.worker_id=u.id) AS bookings FROM users u WHERE u.role=%s AND (u.name ILIKE %s OR u.email ILIKE %s) ORDER BY u.id DESC LIMIT 200",(role,'%'+q+'%','%'+q+'%')).fetchall()
                elif tab=='areas':
                    overrides={r['pincode']:r for r in db.execute('SELECT * FROM service_areas').fetchall()};context['rows']=[overrides.get(pin,dict(pincode=pin,label='Default service area',is_active=True)) for pin in sorted(set(overrides)|pins)]
                elif tab=='slots':
                    day=date.fromisoformat(request.args.get('day') or today().isoformat());context['day']=day
                    context['rows']=[dict(slot=s,capacity=core['capacity_for'](db,day,s),used=core['count_slot'](db,day,s)) for s in slots]
                elif tab=='pricing':
                    context['rows']=db.execute('SELECT * FROM waste_categories ORDER BY sort_order').fetchall();context['fees'],context['minimum']=pricing(db)
                elif tab=='refunds':
                    context['rows']=db.execute('SELECT r.*,b.price_inr,b.status AS booking_status FROM refund_requests r JOIN bookings b ON b.id=r.booking_id ORDER BY r.id DESC LIMIT 200').fetchall()
                elif tab=='audit': context['rows']=db.execute('SELECT a.*,u.name FROM admin_audit a LEFT JOIN users u ON u.id=a.actor_id ORDER BY a.id DESC LIMIT 250').fetchall()
        except ValueError as e: flash(str(e),'error');return redirect(url_for('operations'))
        return render_template('admin_operations.html',**context)
    @app.post('/admin/operations/<tab>')
    @admin
    def operations_save(tab):
        if tab not in {'fleet','workers','customers','areas','slots','pricing','roles','refunds'}: abort(404)
        check(tab)
        try:
            with dbconn() as db:
                lock(db); action=request.form.get('action','')
                if tab=='fleet':
                    reg=required('registration',30).upper();label=required('label',100);kg=amount(request.form.get('capacity_kg'),Decimal('100000'),True);status=request.form.get('status')
                    if status not in {'available','maintenance','inactive'}: raise ValueError('Invalid vehicle status.')
                    if action=='create': target=db.execute('INSERT INTO fleet_vehicles(registration,label,capacity_kg,status) VALUES(%s,%s,%s,%s) RETURNING id',(reg,label,kg,status)).fetchone()['id']
                    elif action=='edit':
                        target=checked_id();busy=db.execute("SELECT 1 FROM bookings WHERE vehicle_id=%s AND status IN ('assigned','in_progress') GROUP BY pickup_date,slot HAVING SUM(weight_kg)>%s OR %s<>'available'",(target,kg,status)).fetchone()
                        if busy: raise ValueError('Reassign active jobs before reducing capacity or changing availability.')
                        if not db.execute('UPDATE fleet_vehicles SET registration=%s,label=%s,capacity_kg=%s,status=%s WHERE id=%s RETURNING id',(reg,label,kg,status,target)).fetchone(): abort(404)
                    else: abort(400)
                elif tab in ('workers','customers','roles'):
                    role={'workers':'worker','customers':'customer','roles':'admin'}[tab]
                    if tab=='roles' and action=='create':
                        name=required('name',100);email=required('email',254).lower();password=request.form.get('password','');level=request.form.get('admin_role')
                        if level not in PERMISSIONS or not core['email_valid'](email) or not 10<=len(password)<=128: raise ValueError('Invalid email, role or password (10–128 characters).')
                        target=db.execute("INSERT INTO users(name,email,password_hash,role,admin_role) VALUES(%s,%s,%s,'admin',%s) RETURNING id",(name,email,generate_password_hash(password),level)).fetchone()['id']
                    else:
                        target=checked_id();u=db.execute('SELECT * FROM users WHERE id=%s AND role=%s FOR UPDATE',(target,role)).fetchone()
                        if not u: abort(404)
                        active=request.form.get('active')=='on';name=required('name',100);phone=text('phone',25)
                        if phone and not re.fullmatch(r'[+0-9() -]{7,25}',phone): raise ValueError('Invalid phone number.')
                        level=request.form.get('admin_role') if tab=='roles' else u['admin_role']
                        if level not in PERMISSIONS: raise ValueError('Invalid administrator role.')
                        if target==g.user['id'] and (not active or level!='owner'): raise ValueError('You cannot deactivate or demote your own owner account.')
                        if not active and tab=='workers' and db.execute("SELECT 1 FROM bookings WHERE worker_id=%s AND status IN ('assigned','in_progress')",(target,)).fetchone(): raise ValueError('Reassign active bookings first.')
                        if not active and tab=='customers' and db.execute("SELECT 1 FROM bookings WHERE customer_id=%s AND status IN ('requested','confirmed','assigned','in_progress')",(target,)).fetchone(): raise ValueError('Resolve active bookings before deactivating this customer.')
                        db.execute('UPDATE users SET name=%s,phone=%s,is_active=%s,admin_role=%s,session_version=session_version+CASE WHEN is_active IS DISTINCT FROM %s OR admin_role IS DISTINCT FROM %s THEN 1 ELSE 0 END WHERE id=%s',(name,phone or None,active,level,active,level,target))
                elif tab=='areas':
                    target=required('pincode',6);label=required('label',100)
                    if not re.fullmatch(r'[0-9]{6}',target): raise ValueError('Enter a six-digit PIN code.')
                    db.execute('INSERT INTO service_areas(pincode,label,is_active) VALUES(%s,%s,%s) ON CONFLICT(pincode) DO UPDATE SET label=EXCLUDED.label,is_active=EXCLUDED.is_active',(target,label,request.form.get('active')=='on'))
                elif tab=='slots':
                    day=date.fromisoformat(required('day',10));slot=required('slot',30);n=int(request.form.get('capacity','-1'))
                    if slot not in slots or not today()<=day<=today()+timedelta(days=366) or not 0<=n<=500: raise ValueError('Invalid date, slot or capacity (0–500).')
                    if n<core['count_slot'](db,day,slot): raise ValueError('Capacity cannot be below existing reservations.')
                    db.execute('INSERT INTO slot_overrides(pickup_date,slot,capacity) VALUES(%s,%s,%s) ON CONFLICT(pickup_date,slot) DO UPDATE SET capacity=EXCLUDED.capacity',(day,slot,n));target=f'{day} {slot}'
                elif tab=='pricing':
                    if action=='settings':
                        for key in ('minimum','special_fee','bulk_fee'):
                            v=amount(request.form.get(key),Decimal('100000'))
                            db.execute('INSERT INTO operations_settings(key,value) VALUES(%s,%s) ON CONFLICT(key) DO UPDATE SET value=EXCLUDED.value',(key,v))
                        target='booking fees'
                    elif action=='category':
                        target=required('code',40);rate=amount(request.form.get('rate'),Decimal('100000'))
                        if not db.execute('UPDATE waste_categories SET rate_per_kg=%s WHERE code=%s RETURNING code',(rate,target)).fetchone(): abort(404)
                    else: abort(400)
                elif tab=='refunds':
                    if action=='request':
                        bid=checked_id('booking_id');b=db.execute('SELECT * FROM bookings WHERE id=%s FOR UPDATE',(bid,)).fetchone()
                        if not b or b['status'] not in {'cancelled','rejected','completed'}: raise ValueError('Choose a cancelled, rejected or completed booking.')
                        p=db.execute("SELECT * FROM booking_payments WHERE booking_id=%s FOR UPDATE",(bid,)).fetchone()
                        if not p or p['state']!='paid': raise ValueError('Refund requires a verified payment.')
                        v=amount(request.form.get('amount'),Decimal(p['amount_paise'])/100,True);reason=required('reason',500)
                        target=db.execute('INSERT INTO refund_requests(booking_id,amount,reason,created_by,updated_by) VALUES(%s,%s,%s,%s,%s) RETURNING id',(bid,v,reason,g.user['id'],g.user['id'])).fetchone()['id']
                    else:
                        target=checked_id(); base=db.execute('SELECT booking_id FROM refund_requests WHERE id=%s',(target,)).fetchone()
                        if not base: abort(404)
                        db.execute('SELECT id FROM bookings WHERE id=%s FOR UPDATE',(base['booking_id'],))
                        p=db.execute('SELECT * FROM booking_payments WHERE booking_id=%s FOR UPDATE',(base['booking_id'],)).fetchone()
                        r=db.execute('SELECT * FROM refund_requests WHERE id=%s FOR UPDATE',(target,)).fetchone()
                        if action=='record': raise ValueError('Use Finance to verify or process the refund.')
                        if action=='approve' and (not p or p['state']!='paid' or r['amount']>Decimal(p['amount_paise'])/100): raise ValueError('Refund requires verified payment and matching amount.')
                        if action=='reject' and r['status']=='approved' and p and p['channel']=='online': raise ValueError('Approved online refunds cannot be rejected here; reconcile with finance.')
                        state=refund_transition(r['status'],action);ref=None
                        db.execute('UPDATE refund_requests SET status=%s,external_reference=%s,updated_by=%s,updated_at=now() WHERE id=%s',(state,ref,g.user['id'],target))
                audit(db,tab+'.'+(action or 'save'),target)
            flash('Operation saved.','success')
        except (ValueError,psycopg.errors.UniqueViolation) as e: flash(str(e) if isinstance(e,ValueError) else 'A record with this identifier already exists.','error')
        return redirect(url_for('operations',tab=tab,**({'day':request.form.get('day')} if tab=='slots' else {})))
    @app.get('/admin/reports/bookings.csv')
    @admin
    def operations_export():
        check('dispatch')
        try: f=filters()
        except ValueError as e: abort(400,description=str(e))
        with dbconn() as db: rows=booking_rows(db,f,10001)
        if len(rows)>10000: abort(400,description='Too many records; shorten the date range.')
        fields=['id','pickup_date','slot','status','waste_label','weight_kg','price_inr','pincode','worker_name','registration']
        return send_file(io.BytesIO(csv_bytes(fields,([r[k] for k in fields] for r in rows))),mimetype='text/csv',as_attachment=True,download_name='ecolift-bookings.csv')
