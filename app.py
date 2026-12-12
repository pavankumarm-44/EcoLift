import os, re, secrets, io, ssl, smtplib, json
from datetime import date, timedelta
from decimal import Decimal
from email.message import EmailMessage
from functools import wraps
from pathlib import Path
import psycopg
from flask import Flask, abort, flash, g, jsonify, redirect, render_template, request, session, url_for, send_file, send_from_directory
from werkzeug.security import check_password_hash, generate_password_hash
from PIL import Image, ImageOps, UnidentifiedImageError
from reportlab.pdfgen import canvas
from reportlab.lib.pagesizes import A4
from database import get_db, init_db, bootstrap_admin
from communication_operations import queue_notice, queue_account_link, send_email_batch, alert_admins, send_message_batch
import communication_gateway as communication_gateway
from admin_rules import PERMISSIONS, permits, amount, refund_transition, csv_bytes
from booking_rules import SLOTS, CAPACITY, UNITS, SERVICES, MINIMUM, today, slot_open, quote, schedule

from security_operations import SafeFlask, authenticate
from release_rules import split_quote, dispatch_eligible, customer_event_message, department_tabs
app=SafeFlask(__name__)
app.config.update(SECRET_KEY=os.getenv('SECRET_KEY') or secrets.token_hex(32), SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE='Lax', SESSION_COOKIE_SECURE=os.getenv('SESSION_COOKIE_SECURE','true').lower()=='true', PERMANENT_SESSION_LIFETIME=timedelta(days=7), MAX_CONTENT_LENGTH=14*1024*1024, MAX_FORM_MEMORY_SIZE=500000)
VERSION='1.0.0'
PINS=set(os.getenv('SERVICE_PINCODES','560001,560002,560003,560004,560005,560006,560008,560009,560010,560011,560017,560018,560025,560027,560034,560038,560041,560043,560066,560068,560076,560078,560085,560095,560102,560103').split(',')); PINS={p.strip() for p in PINS}
EDITABLE={'requested','confirmed','assigned'}
CLOSED={'completed','rejected','cancelled'}
SPECIAL={'ewaste','bulky'}
EMAIL_RE=r'[^@\s]+@[^@\s]+\.[^@\s]+'
Image.MAX_IMAGE_PIXELS=20_000_000

@app.template_filter('inr')
def money(value): return f'₹{Decimal(value):,.2f}'

def text(name,limit,default=''):
    val=request.form.get(name,default).strip()
    if len(val)>limit: raise ValueError(f'{name.replace("_"," ").capitalize()} is too long')
    return val

def email_valid(email): return len(email)<=254 and re.fullmatch(EMAIL_RE,email)

def fail(message,endpoint,**kwargs):
    flash(str(message),'error'); return redirect(url_for(endpoint,**kwargs))

@app.before_request
def load_user():
    g.request_id=secrets.token_hex(16)
    g.user=None
    if request.endpoint in {'static','service_worker','manifest','offline','health','health_db','razorpay_webhook'}: return
    if session.get('user_id'):
        with get_db() as db:
            g.user=db.execute('SELECT id,name,email,phone,role,admin_role,email_verified_at,session_version FROM users WHERE id=%s AND is_active=true',(session['user_id'],)).fetchone()
            if not g.user or session.get('session_version',0)!=g.user['session_version']:
                g.user=None; session.clear()
            elif request.method=='GET':
                scopes=['user:'+str(g.user['id'])]
                if g.user['role']=='admin': scopes.append('role:'+g.user['admin_role'])
                rows=db.execute('SELECT scope,revision FROM portal_revisions WHERE scope=ANY(%s) ORDER BY scope',(scopes,)).fetchall()
                g.portal_revision=':'.join(r['scope']+'='+str(r['revision']) for r in rows)
    if 'csrf_token' not in session: session['csrf_token']=secrets.token_urlsafe(32)
    if request.method=='POST':
        sent=request.form.get('csrf_token') or request.headers.get('X-CSRF-Token','')
        if not secrets.compare_digest(sent,session['csrf_token']): abort(400,description='Refresh the page and try again (security token expired).')

@app.after_request
def headers(response):
    if getattr(g,'email_queued',False) and response.status_code<400 and os.getenv('COMMUNICATION_AUTO_SEND',os.getenv('SMTP_AUTO_SEND','false')).lower()=='true':
        try: send_pending(1); send_message_batch(1)
        except Exception: app.logger.warning('Queued email delivery deferred')
    response.headers.setdefault('X-Content-Type-Options','nosniff')
    response.headers.setdefault('X-Frame-Options','DENY')
    response.headers.setdefault('Referrer-Policy','no-referrer' if request.endpoint in {'verify_email','reset_password'} else 'same-origin')
    response.headers.setdefault('Permissions-Policy','camera=(), microphone=(), geolocation=(self)' if request.endpoint=='booking_tracking' and getattr(g,'user',None) and g.user['role']=='worker' else 'camera=(), microphone=(), geolocation=()')
    response.headers.setdefault('Content-Security-Policy',"default-src 'self'; img-src 'self' data: blob:; style-src 'self'; script-src 'self'; object-src 'none'; base-uri 'self'; frame-ancestors 'none'; form-action 'self'")
    if request.endpoint not in {'static','manifest','offline'}: response.headers['Cache-Control']='no-store'
    return response

@app.context_processor
def globals_for_templates(): return dict(current_user=getattr(g,'user',None),csrf_token=session.get('csrf_token',''),version=VERSION,portal_revision=getattr(g,'portal_revision',''),live_path=request.path)

def login_required(fn):
    @wraps(fn)
    def wrapped(*a,**kw):
        if not g.user: return redirect(url_for('login'))
        return fn(*a,**kw)
    return wrapped

def roles_required(*roles):
    def decorator(fn):
        @wraps(fn)
        @login_required
        def wrapped(*a,**kw):
            if g.user['role'] not in roles: abort(403)
            return fn(*a,**kw)
        return wrapped
    return decorator

def lock_operations(db): db.execute('SELECT pg_advisory_xact_lock(72940002)')

def admin_permission(permission):
    if not g.user or g.user['role']!='admin' or not permits(g.user['admin_role'],permission): abort(403)

def audit(db,action,target):
    db.execute('INSERT INTO admin_audit(actor_id,action,target) VALUES(%s,%s,%s)',(g.user['id'],action,str(target)[:100]))

def serviceable(db,pin):
    row=db.execute('SELECT is_active FROM service_areas WHERE pincode=%s',(pin,)).fetchone()
    return row['is_active'] if row else pin in PINS

def capacity_for(db,day,slot):
    row=db.execute('SELECT capacity FROM slot_overrides WHERE pickup_date=%s AND slot=%s',(day,slot)).fetchone()
    return row['capacity'] if row else CAPACITY

def pricing_config(db):
    rows={r['key']:r['value'] for r in db.execute('SELECT key,value FROM operations_settings').fetchall()}
    return {**SERVICES,'special':rows.get('special_fee',SERVICES['special']),'bulk':rows.get('bulk_fee',SERVICES['bulk'])},rows.get('minimum',MINIMUM)

def addresses(db,uid): return db.execute('SELECT * FROM customer_addresses WHERE customer_id=%s AND is_active=true ORDER BY is_default DESC,created_at DESC',(uid,)).fetchall()
def categories(db): return db.execute('SELECT * FROM waste_categories WHERE is_active=true ORDER BY sort_order').fetchall()
def booking_for(db,bid,lock=False):
    row=db.execute('SELECT * FROM bookings WHERE id=%s'+(' FOR UPDATE' if lock else ''),(bid,)).fetchone()
    if not row: abort(404)
    if g.user['role']=='customer' and row['customer_id']!=g.user['id']: abort(404)
    if g.user['role']=='worker' and row['worker_id']!=g.user['id']: abort(404)
    if g.user['role']=='admin' and g.user['admin_role'] not in ('owner','operations'):
        if not (g.user['admin_role']=='finance' and request.endpoint in {'payment_page','cash_verify','process_refund','receipt_pdf','refresh_payment','invoice'}): abort(403)
    return row

def event(db,bid,old,new,note):
    db.execute('INSERT INTO booking_events(booking_id,actor_id,old_status,new_status,note) VALUES(%s,%s,%s,%s,%s)',(bid,g.user['id'],old,new,note[:250]))
    message=customer_event_message(bid,new)
    if message and old!=new and db.execute('INSERT INTO customer_milestone_notices(booking_id,stage) VALUES(%s,%s) ON CONFLICT DO NOTHING RETURNING booking_id',(bid,new)).fetchone():
        uid=db.execute('SELECT customer_id FROM bookings WHERE id=%s',(bid,)).fetchone()['customer_id']; queue_notice(db,uid,bid,message,milestone=True)

def notify(db,uid,bid,message):
    queue_notice(db,uid,bid,message)

def send_pending(limit=10):
    return send_email_batch(limit)

@app.cli.command('send-emails')
def send_emails_command(): print(f'Sent {send_pending(100)} queued emails')

@app.post('/admin/email/send')
@roles_required('admin')
def send_emails():
    admin_permission("support")
    with get_db() as db: audit(db,'email.send','outbox')
    if not communication_gateway.email_ready(): flash('Email provider is not configured; emails remain queued.','info')
    else: flash(f'{send_pending(1)} queued email(s) accepted by provider.','success')
    return redirect(url_for('admin_dashboard'))

@app.get('/health')
def health(): return jsonify(status='ok',service='EcoLift',version=VERSION)
@app.get('/health/db')
def health_db():
    try:
        with get_db() as db:
            if not db.execute("SELECT 1 FROM schema_migrations WHERE version='009_final_refinement'").fetchone(): raise RuntimeError('Migration pending')
        return jsonify(status='ok',database='connected',version=VERSION)
    except Exception: return jsonify(status='error',database='unavailable or migration pending',version=VERSION),503
@app.get('/manifest.webmanifest')
def manifest(): return send_from_directory(app.static_folder,'manifest.webmanifest',mimetype='application/manifest+json')
@app.get('/sw.js')
def service_worker(): return send_from_directory(app.static_folder,'sw.js',mimetype='application/javascript')
@app.get('/offline')
def offline(): return send_from_directory(app.static_folder,'offline.html')
@app.get('/')
def index():
    if g.user: return redirect(url_for('dashboard'))
    with get_db() as db: cats=categories(db)
    return render_template('index.html',waste_types=cats)

@app.route('/register',methods=['GET','POST'])
def register():
    if g.user: return redirect(url_for('dashboard'))
    if request.method=='POST':
        try:
            name=text('name',100); email=text('email',254).lower(); password=request.form.get('password','')
            if len(name)<2 or not email_valid(email) or not 10<=len(password)<=128: raise ValueError('Enter a valid name, email and password (10–128 characters).')
            with get_db() as db:
                user=db.execute("INSERT INTO users(name,email,password_hash,role) VALUES(%s,%s,%s,'customer') RETURNING id,session_version",(name,email,generate_password_hash(password))).fetchone()
                queue_account_link(db,user,'verify')
            session.clear(); session['user_id']=user['id']; session['session_version']=user['session_version']; session.permanent=True
            return redirect(url_for('dashboard'))
        except ValueError as e: flash(str(e),'error')
        except psycopg.errors.UniqueViolation: flash('An account with this email already exists.','error')
    return render_template('auth.html',mode='register')
@app.route('/login',methods=['GET','POST'])
def login():
    if g.user: return redirect(url_for('dashboard'))
    if request.method=='POST':
        email=request.form.get('email','').strip().lower()[:255]
        password=request.form.get('password','')
        with get_db() as db: user=authenticate(db,email,password,app.secret_key,str(request.remote_addr or 'unknown'))
        if user:
            session.clear(); session['user_id']=user['id']; session['session_version']=user['session_version']; session.permanent=True; return redirect(url_for('dashboard'))
        flash('Sign-in unsuccessful. Check your details or try again in 15 minutes.','error')
    return render_template('auth.html',mode='login')
@app.post('/logout')
@login_required
def logout(): session.clear(); return redirect(url_for('index'))
@app.get('/dashboard')
@login_required
def dashboard():
    if g.user['role']!='customer': return redirect(url_for(g.user['role']+'_dashboard'))
    with get_db() as db:
        rows=db.execute('SELECT * FROM bookings WHERE customer_id=%s ORDER BY created_at DESC,id DESC',(g.user['id'],)).fetchall()
        count=len(addresses(db,g.user['id'])); unread=db.execute('SELECT count(*) AS n FROM notifications WHERE user_id=%s AND NOT is_read AND milestone',(g.user['id'],)).fetchone()['n']
    return render_template('customer_dashboard.html',bookings=rows,address_count=count,unread=unread)

@app.get('/account/orders')
@roles_required('customer')
def customer_orders():
    state=request.args.get('status',''); q=request.args.get('q','').strip()[:100]
    if state and state not in {'requested','confirmed','assigned','in_progress','completed','cancelled','rejected'}: abort(400)
    with get_db() as db:
        rows=db.execute("SELECT * FROM bookings WHERE customer_id=%s AND (%s='' OR status=%s) AND (%s='' OR CAST(id AS text)=%s OR waste_label ILIKE %s) ORDER BY created_at DESC,id DESC",(g.user['id'],state,state,q,q,'%'+q+'%')).fetchall()
    return render_template('customer_orders.html',bookings=rows,selected_status=state,q=q)

@app.get('/api/portal-revision')
@login_required
def portal_revision():
    return jsonify(revision=getattr(g,'portal_revision',''))
@app.route('/account/profile',methods=['GET','POST'])
@roles_required('customer')
def customer_profile():
    if request.method=='POST':
        try:
            name=text('name',100); email=text('email',254).lower(); phone=text('phone',25)
            if len(name)<2 or not email_valid(email) or (phone and not re.fullmatch(r'[+0-9() -]{7,25}',phone)): raise ValueError('Enter a valid name, email and phone.')
            with get_db() as db:
                u=db.execute('SELECT * FROM users WHERE id=%s FOR UPDATE',(g.user['id'],)).fetchone()
                changed=email!=u['email']
                if changed and not check_password_hash(u['password_hash'],request.form.get('current_password','')[:128]): raise ValueError('Enter your current password to change email.')
                db.execute('UPDATE users SET name=%s,email=%s,phone=%s,email_verified_at=CASE WHEN %s THEN NULL ELSE email_verified_at END,session_version=session_version+CASE WHEN %s THEN 1 ELSE 0 END WHERE id=%s',(name,email,phone or None,changed,changed,u['id']))
                if changed:
                    db.execute('UPDATE account_tokens SET used_at=now() WHERE user_id=%s AND used_at IS NULL',(u['id'],))
                    db.execute("UPDATE email_outbox SET status='cancelled',body='[cancelled]' WHERE status='pending' AND recipient=%s AND (user_id=%s OR user_id IS NULL)",(u['email'],u['id']))
                    queue_account_link(db,u,'verify')
            if changed: session['session_version']=u['session_version']+1
            flash('Profile updated.','success')
        except ValueError as e: flash(str(e),'error')
        except psycopg.errors.UniqueViolation: flash('Email is already in use.','error')
        return redirect(url_for('customer_profile'))
    return render_template('profile.html')

def address_values():
    fields=[text('label',40,'Home') or 'Home',text('recipient_name',100) or g.user['name'],text('phone',25) or g.user['phone'],text('address_line1',180),text('address_line2',180),text('landmark',180),text('city',100),text('state',100,'Karnataka'),text('pincode',6)]
    if len(fields[3])<4 or not fields[6] or not fields[7] or not re.fullmatch(r"[0-9]{6}",fields[8]) or (fields[2] and not re.fullmatch(r'[+0-9() -]{7,25}',fields[2])): raise ValueError('Enter a complete address, valid phone and serviceable PIN code.')
    if len(', '.join(x for x in fields[3:8] if x))>500: raise ValueError('Full address must be at most 500 characters.')
    with get_db() as db:
        if not serviceable(db,fields[8]): raise ValueError('This PIN code is outside our service area.')
    return fields
@app.route('/account/addresses',methods=['GET','POST'])
@roles_required('customer')
def customer_addresses():
    if request.method=='POST':
        try:
            vals=address_values()
            with get_db() as db:
                db.execute('SELECT id FROM users WHERE id=%s FOR UPDATE',(g.user['id'],)); default=not addresses(db,g.user['id']) or request.form.get('is_default')=='on'
                if default: db.execute('UPDATE customer_addresses SET is_default=false WHERE customer_id=%s',(g.user['id'],))
                db.execute('INSERT INTO customer_addresses(customer_id,label,recipient_name,phone,address_line1,address_line2,landmark,city,state,pincode,is_default) VALUES(%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)',(g.user['id'],*vals,default))
            flash('Address saved.','success')
        except ValueError as e: flash(str(e),'error')
        return redirect(url_for('customer_addresses'))
    with get_db() as db: rows=addresses(db,g.user['id'])
    return render_template('addresses.html',addresses=rows)
@app.route('/account/addresses/<int:address_id>/edit',methods=['GET','POST'])
@roles_required('customer')
def edit_address(address_id):
    with get_db() as db:
        row=db.execute('SELECT * FROM customer_addresses WHERE id=%s AND customer_id=%s AND is_active',(address_id,g.user['id'])).fetchone()
        if not row: abort(404)
        if request.method=='POST':
            try: vals=address_values()
            except ValueError as e: return fail(e,'edit_address',address_id=address_id)
            db.execute('UPDATE customer_addresses SET label=%s,recipient_name=%s,phone=%s,address_line1=%s,address_line2=%s,landmark=%s,city=%s,state=%s,pincode=%s,updated_at=now() WHERE id=%s AND customer_id=%s AND is_active',(*vals,address_id,g.user['id']))
            flash('Address updated.','success'); return redirect(url_for('customer_addresses'))
    return render_template('address_edit.html',address=row)
@app.post('/account/addresses/<int:address_id>/default')
@roles_required('customer')
def set_default_address(address_id):
    with get_db() as db:
        db.execute('SELECT id FROM users WHERE id=%s FOR UPDATE',(g.user['id'],))
        if not db.execute('SELECT 1 FROM customer_addresses WHERE id=%s AND customer_id=%s AND is_active',(address_id,g.user['id'])).fetchone(): abort(404)
        db.execute('UPDATE customer_addresses SET is_default=false WHERE customer_id=%s',(g.user['id'],)); db.execute('UPDATE customer_addresses SET is_default=true WHERE id=%s',(address_id,))
    return redirect(url_for('customer_addresses'))
@app.post('/account/addresses/<int:address_id>/delete')
@roles_required('customer')
def delete_address(address_id):
    with get_db() as db:
        db.execute('SELECT id FROM users WHERE id=%s FOR UPDATE',(g.user['id'],))
        row=db.execute('UPDATE customer_addresses SET is_active=false,is_default=false WHERE id=%s AND customer_id=%s AND is_active RETURNING id',(address_id,g.user['id'])).fetchone()
        if not row: abort(404)
        active=addresses(db,g.user['id'])
        if active and not any(a['is_default'] for a in active): db.execute('UPDATE customer_addresses SET is_default=true WHERE id=%s',(active[0]['id'],))
    return redirect(url_for('customer_addresses'))

# Photos are normalized to JPEG, stored in PostgreSQL, and served only after authorization.
def read_photos():
    uploads=[f for f in request.files.getlist('photos') if f and f.filename]
    if len(uploads)>3: raise ValueError('Upload at most three photos.')
    result=[]
    for f in uploads:
        data=f.stream.read(4*1024*1024+1)
        if len(data)>4*1024*1024 or not data: raise ValueError('Each photo must be non-empty and at most 4 MB.')
        try:
            with Image.open(io.BytesIO(data)) as im:
                if im.format not in {'JPEG','PNG','WEBP'} or im.width*im.height>20_000_000: raise ValueError('Use JPEG, PNG or WebP images up to 20 megapixels.')
                im=ImageOps.exif_transpose(im).convert('RGB'); im.thumbnail((1600,1600)); output=io.BytesIO(); im.save(output,'JPEG',quality=83); result.append(output.getvalue())
        except (UnidentifiedImageError,OSError,Image.DecompressionBombError): raise ValueError('Invalid or damaged photo.') from None
    return result

def count_slot(db,day,slot,exclude=0):
    return db.execute("SELECT count(*) AS n FROM bookings WHERE pickup_date=%s AND slot=%s AND status NOT IN ('cancelled','rejected') AND id<>%s",(day,slot,exclude)).fetchone()['n']

@app.get('/api/availability')
@roles_required('customer')
def availability():
    try: day=date.fromisoformat(request.args.get('date',''))
    except ValueError: return jsonify(error='Invalid date'),400
    if not today()<=day<=today()+timedelta(days=30): return jsonify(error='Date outside booking window'),400
    with get_db() as db:
        exclude=0
        if request.args.get('exclude'):
            try: candidate=int(request.args['exclude'])
            except ValueError: return jsonify(error='Invalid booking'),400
            row=booking_for(db,candidate)
            if row['status'] in EDITABLE: exclude=candidate
        return jsonify(slots=[dict(slot=s,remaining=max(0,capacity_for(db,day,s)-count_slot(db,day,s,exclude)) if slot_open(day,s) else 0) for s in SLOTS])

def reject_duplicate_pickup(db,customer_id,address_id,day,slot,material,exclude=0):
    # All booking creates/edits call this under the existing operations advisory lock.
    codes=material if isinstance(material,list) else [material]
    if db.execute("SELECT id FROM bookings WHERE customer_id=%s AND address_id=%s AND pickup_date=%s AND slot=%s AND (waste_type=ANY(%s) OR EXISTS(SELECT 1 FROM jsonb_array_elements(material_lines) AS line WHERE line->>'code'=ANY(%s))) AND status IN ('requested','confirmed','assigned','in_progress') AND id<>%s LIMIT 1",(customer_id,address_id,day,slot,codes,codes,exclude)).fetchone():
        raise ValueError('You already have an active pickup for this material, address and slot. Modify your existing booking instead.')

def booking_input(db,old=None):
    addr=db.execute('SELECT * FROM customer_addresses WHERE id=%s AND customer_id=%s AND is_active',(int(request.form.get('address_id','0')),g.user['id'])).fetchone()
    codes=request.form.getlist('waste_types') or [request.form.get('waste_type','')]
    if not 1<=len(codes)<=4 or len(set(codes))!=len(codes): raise ValueError('Choose 1–4 distinct waste categories.')
    cats=db.execute('SELECT * FROM waste_categories WHERE code=ANY(%s) AND is_active ORDER BY sort_order,code',(codes,)).fetchall()
    if not addr or not serviceable(db,addr['pincode']) or len(cats)!=len(codes): raise ValueError('Select a valid serviceable address and waste category.')
    cat=dict(cats[0]); cat['name']=' + '.join(c['name'] for c in cats)[:100]; cat['codes']=codes
    service=request.form.get('service_type','standard'); unit=request.form.get('quantity_unit','kg'); value=request.form.get('quantity_value',request.form.get('weight',''))
    if SPECIAL.intersection(codes) and service=='standard': raise ValueError('This category requires special or bulk service and staff review.')
    fees,minimum=pricing_config(db); q=split_quote(value,unit,service,cats,fees,minimum); day=date.fromisoformat(request.form.get('pickup_date','')); slot=request.form.get('slot','')
    if not today()<=day<=today()+timedelta(days=30) or not slot_open(day,slot): raise ValueError('Select an upcoming time slot within 30 days.')
    address=', '.join(x for x in [addr['address_line1'],addr['address_line2'],addr['landmark'],addr['city'],addr['state']] if x)
    if len(address)>500: raise ValueError('Saved address exceeds 500 characters. Edit it first.')
    notes=(text('gate_access',180),text('floor_number',40),text('special_instructions',500))
    if service!='standard' and len(notes[2])<5: raise ValueError('Describe special or bulk materials in collection instructions.')
    return addr,cat,service,unit,q,day,slot,address,notes

def booking_page(old=None):
    with get_db() as db: addrs=addresses(db,g.user['id']); cats=categories(db); fees,minimum=pricing_config(db)
    if not addrs: return redirect(url_for('customer_addresses'))
    return render_template('book.html',addresses=addrs,waste_types=cats,slots=SLOTS,min_date=today().isoformat(),max_date=(today()+timedelta(days=30)).isoformat(),idem=secrets.token_urlsafe(24),old=old,units=UNITS,services=fees,minimum=minimum)
@app.route('/book',methods=['GET','POST'])
@roles_required('customer')
def book():
    if request.method=='GET': return booking_page()
    try:
        idem=text('idempotency_key',64)
        if not re.fullmatch(r'[A-Za-z0-9_-]{20,64}',idem): raise ValueError('Refresh the booking form and retry.')
        photos=read_photos(); pattern=request.form.get('recurrence_pattern','once'); count=int(request.form.get('occurrences','1'))
        with get_db() as db:
            lock_operations(db)
            existing=db.execute('SELECT id,customer_id FROM bookings WHERE idempotency_key=%s',(idem,)).fetchone()
            if existing:
                if existing['customer_id']!=g.user['id']: abort(409)
                return redirect(url_for('booking_detail',booking_id=existing['id']))
            addr,cat,service,unit,q,day,slot,address,notes=booking_input(db)
            days=schedule(day,pattern,count)
            for d in days:
                reject_duplicate_pickup(db,g.user['id'],addr['id'],d,slot,cat['codes'])
                if not slot_open(d,slot) or count_slot(db,d,slot)>=capacity_for(db,d,slot): raise ValueError(f'{d}: selected time slot is unavailable. No bookings were created.')
            group=secrets.token_urlsafe(18) if len(days)>1 else None; first=None
            for i,d in enumerate(days):
                key=idem if i==0 else f'{idem}:{i}'
                b=db.execute("""INSERT INTO bookings(customer_id,address_id,pincode,address,waste_type,waste_label,weight_kg,pickup_date,slot,price_inr,status,idempotency_key,gate_access,floor_number,special_instructions,service_type,quantity_unit,quantity_value,rate_snapshot,fee_snapshot,minimum_snapshot,recurrence_group,recurrence_pattern,review_required) VALUES(%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,'requested',%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING id""",(g.user['id'],addr['id'],addr['pincode'],address,cat['code'],cat['name'],q['kg'],d,slot,q['total'],key,*notes,service,unit,q['quantity'],q['rate'],q['fee'],q['minimum'],group,pattern,service!='standard')).fetchone()['id']
                db.execute('UPDATE bookings SET material_lines=%s::jsonb WHERE id=%s',(json.dumps(q['lines']),b))
                for photo in photos: db.execute('INSERT INTO booking_photos(booking_id,content) VALUES(%s,%s)',(b,photo))
                event(db,b,None,'requested','Booking created'); notify(db,g.user['id'],b,f'Booking #{b} requested for {d}, {slot}. Awaiting EcoLift confirmation.')
                alert_admins(db,f'New pickup #{b} requires review.',b)
                if first is None: first=b
        flash(f'{len(days)} pickup request(s) created.','success'); return redirect(url_for('booking_detail',booking_id=first))
    except (ValueError,OverflowError) as e: return fail(e,'book')

@app.get('/bookings/<int:booking_id>')
@login_required
def booking_detail(booking_id):
    with get_db() as db:
        b=booking_for(db,booking_id); events=db.execute('SELECT * FROM booking_events WHERE booking_id=%s ORDER BY created_at,id',(booking_id,)).fetchall(); photos=db.execute('SELECT id FROM booking_photos WHERE booking_id=%s ORDER BY id',(booking_id,)).fetchall(); feedback=db.execute('SELECT * FROM feedback WHERE booking_id=%s',(booking_id,)).fetchone(); siblings=db.execute('SELECT id,pickup_date,status FROM bookings WHERE recurrence_group=%s ORDER BY pickup_date',(b['recurrence_group'],)).fetchall() if b['recurrence_group'] and g.user['role']!='worker' else []
        attempts=db.execute('SELECT a.id,a.outcome,a.actual_weight,a.recipient,a.reason,a.created_at,a.proof IS NOT NULL AS has_proof,u.name AS worker_name FROM worker_attempts a JOIN users u ON u.id=a.worker_id WHERE a.booking_id=%s ORDER BY a.id DESC',(booking_id,)).fetchall() if g.user['role']=='admin' and g.user['admin_role'] in ('owner','operations') else []
    return render_template('booking_detail.html',b=b,events=events,photos=photos,feedback=feedback,siblings=siblings,editable=b['status'] in EDITABLE,attempts=attempts)
@app.get('/api/bookings/<int:booking_id>/timeline')
@login_required
def booking_timeline(booking_id):
    with get_db() as db:
        b=booking_for(db,booking_id)
        rows=db.execute('SELECT new_status,note,created_at FROM booking_events WHERE booking_id=%s ORDER BY created_at,id',(booking_id,)).fetchall()
    return jsonify(status=b['status'],events=[dict(status=e['new_status'],note=e['note'] or '',at=e['created_at'].isoformat()) for e in rows])
@app.get('/bookings/<int:booking_id>/photos/<int:photo_id>')
@login_required
def booking_photo(booking_id,photo_id):
    with get_db() as db:
        booking_for(db,booking_id); row=db.execute('SELECT content FROM booking_photos WHERE id=%s AND booking_id=%s',(photo_id,booking_id)).fetchone()
    if not row: abort(404)
    return send_file(io.BytesIO(bytes(row['content'])),mimetype='image/jpeg',download_name='waste.jpg',max_age=0)
@app.route('/bookings/<int:booking_id>/edit',methods=['GET','POST'])
@roles_required('customer')
def edit_booking(booking_id):
    if request.method=='GET':
        with get_db() as db: b=booking_for(db,booking_id)
        if b['status'] not in EDITABLE: return fail('This pickup can no longer be modified.','booking_detail',booking_id=booking_id)
        return booking_page(b)
    try:
        photos=read_photos()
        with get_db() as db:
            lock_operations(db); b=booking_for(db,booking_id,True)
            if b['status'] not in EDITABLE: raise ValueError('This pickup can no longer be modified.')
            addr,cat,service,unit,q,day,slot,address,notes=booking_input(db,b)
            reject_duplicate_pickup(db,g.user['id'],addr['id'],day,slot,cat['codes'],booking_id)
            if count_slot(db,day,slot,booking_id)>=capacity_for(db,day,slot): raise ValueError('This slot is full.')
            if photos or request.form.get('remove_photos')=='on':
                db.execute('DELETE FROM booking_photos WHERE booking_id=%s',(booking_id,))
                for photo in photos: db.execute('INSERT INTO booking_photos(booking_id,content) VALUES(%s,%s)',(booking_id,photo))
            db.execute("""UPDATE bookings SET address_id=%s,pincode=%s,address=%s,waste_type=%s,waste_label=%s,weight_kg=%s,pickup_date=%s,slot=%s,price_inr=%s,gate_access=%s,floor_number=%s,special_instructions=%s,service_type=%s,quantity_unit=%s,quantity_value=%s,rate_snapshot=%s,fee_snapshot=%s,minimum_snapshot=%s,review_required=%s,status='requested',worker_id=NULL,vehicle_id=NULL,updated_at=now() WHERE id=%s""",(addr['id'],addr['pincode'],address,cat['code'],cat['name'],q['kg'],day,slot,q['total'],*notes,service,unit,q['quantity'],q['rate'],q['fee'],q['minimum'],service!='standard',booking_id))
            db.execute('UPDATE bookings SET material_lines=%s::jsonb WHERE id=%s',(json.dumps(q['lines']),booking_id))
            event(db,booking_id,b['status'],'requested','Customer modified/rescheduled; reconfirmation required'); notify(db,b['customer_id'],booking_id,f'Booking #{booking_id} updated; awaiting reconfirmation.')
            if b['worker_id']: notify(db,b['worker_id'],None,f'Pickup #{booking_id} was modified and is no longer assigned to you.')
            alert_admins(db,f'Pickup #{booking_id} modified; review the new request.',booking_id)
        flash('Booking updated. EcoLift will reconfirm the pickup.','success')
    except ValueError as e: return fail(e,'edit_booking',booking_id=booking_id)
    return redirect(url_for('booking_detail',booking_id=booking_id))
@app.post('/bookings/<int:booking_id>/cancel')
@roles_required('customer')
def cancel_booking(booking_id):
    try:
        reason=text('reason',500) or 'Customer cancelled'
        with get_db() as db:
            lock_operations(db); b=booking_for(db,booking_id,True)
            if b['status'] not in EDITABLE: raise ValueError('Cancellation is unavailable after collection starts.')
            db.execute("UPDATE bookings SET status='cancelled',cancel_reason=%s,worker_id=NULL,vehicle_id=NULL,updated_at=now() WHERE id=%s",(reason,booking_id)); event(db,booking_id,b['status'],'cancelled','Customer cancelled'); notify(db,b['customer_id'],booking_id,f'Booking #{booking_id} cancelled.')
            if b['worker_id']: notify(db,b['worker_id'],None,f'Pickup #{booking_id} was cancelled.')
            alert_admins(db,f'Pickup #{booking_id} cancelled by customer.',booking_id)
    except ValueError as e: return fail(e,'booking_detail',booking_id=booking_id)
    return redirect(url_for('booking_detail',booking_id=booking_id))
@app.post('/bookings/<int:booking_id>/feedback')
@roles_required('customer')
def leave_feedback(booking_id):
    try:
        rating=int(request.form.get('rating','0')); comment=text('comment',1000)
        if not 1<=rating<=5: raise ValueError('Select 1–5 stars.')
        with get_db() as db:
            b=booking_for(db,booking_id,True)
            if b['status']!='completed': raise ValueError('Feedback is available after completion.')
            db.execute('INSERT INTO feedback(booking_id,rating,comment) VALUES(%s,%s,%s) ON CONFLICT(booking_id) DO UPDATE SET rating=EXCLUDED.rating,comment=EXCLUDED.comment',(booking_id,rating,comment))
        flash('Thank you for your feedback.','success')
    except ValueError as e: return fail(e,'booking_detail',booking_id=booking_id)
    return redirect(url_for('booking_detail',booking_id=booking_id))
@app.get('/bookings/<int:booking_id>/invoice.pdf')
@roles_required('customer','admin')
def invoice(booking_id):
    if g.user['role']=='admin' and g.user['admin_role'] not in ('owner','finance'): abort(403)
    with get_db() as db:
        b=booking_for(db,booking_id)
        payment=db.execute('SELECT state,mode FROM booking_payments WHERE booking_id=%s',(booking_id,)).fetchone()
    if b['status']!='completed': abort(409,description='Invoice is available after collection completion.')
    out=io.BytesIO(); pdf=canvas.Canvas(out,pagesize=A4); pdf.setTitle(f'EcoLift service invoice {booking_id}'); pdf.setFont('Helvetica-Bold',23); pdf.setFillColorRGB(.02,.27,.13); pdf.drawString(45,790,'EcoLift | Service invoice'); pdf.setFont('Helvetica',11); pdf.setFillColorRGB(.12,.17,.14)
    lines=[f'Invoice reference: EL-{booking_id:06d}',f'Pickup date: {b["pickup_date"]} / {b["slot"]}',f'Waste category: {b["waste_label"]}',f'Estimated weight: {b["weight_kg"]} kg',f'Service: {b["service_type"]}',f'Collection charge: INR {b["price_inr"]:.2f}','Payment: '+(('verified ('+payment['mode']+')') if payment and payment['state']=='paid' else 'not verified'),'This is a service charge statement, not a GST tax invoice.']
    for i,line in enumerate(lines): pdf.drawString(45,747-i*26,line)
    pdf.showPage(); pdf.save(); out.seek(0); return send_file(out,mimetype='application/pdf',as_attachment=True,download_name=f'EcoLift-invoice-{booking_id}.pdf')
@app.route('/support',methods=['GET','POST'])
@roles_required('customer')
def support():
    if request.method=='POST':
        try:
            subject=text('subject',120); message=text('message',2000); bid=int(request.form['booking_id']) if request.form.get('booking_id') else None
            if len(subject)<3 or len(message)<10: raise ValueError('Enter a subject and a message of at least 10 characters.')
            with get_db() as db:
                if bid: booking_for(db,bid)
                ticket=db.execute('INSERT INTO support_tickets(customer_id,booking_id,subject,message) VALUES(%s,%s,%s,%s) RETURNING id',(g.user['id'],bid,subject,message)).fetchone()
                alert_admins(db,f'New support ticket #{ticket["id"]} requires attention.',None,('owner','support'))
            flash('Support ticket submitted.','success')
        except ValueError as e: return fail(e,'support')
        return redirect(url_for('support'))
    with get_db() as db:
        tickets=db.execute('SELECT * FROM support_tickets WHERE customer_id=%s ORDER BY created_at DESC',(g.user['id'],)).fetchall(); bookings=db.execute('SELECT id,waste_label FROM bookings WHERE customer_id=%s ORDER BY id DESC',(g.user['id'],)).fetchall()
    return render_template('support.html',tickets=tickets,bookings=bookings)
@app.get('/notifications')
@login_required
def notifications():
    with get_db() as db:
        rows=db.execute("SELECT * FROM notifications WHERE user_id=%s AND (%s<>'customer' OR milestone) AND (%s<>'admin' OR %s='owner' OR admin_scope=%s) ORDER BY id DESC LIMIT 200",(g.user['id'],g.user['role'],g.user['role'],g.user['admin_role'],g.user['admin_role'])).fetchall()
        if g.user['role']=='admin' and g.user['admin_role'] not in ('owner','operations'):
            for row in rows: row['booking_id']=None
        if g.user['role']=='worker':
            assigned={r['id'] for r in db.execute('SELECT id FROM bookings WHERE worker_id=%s',(g.user['id'],)).fetchall()}
            for row in rows:
                if row['booking_id'] not in assigned: row['booking_id']=None
    return render_template('notifications.html',notifications=rows)
@app.post('/notifications/read')
@login_required
def mark_notifications():
    with get_db() as db: db.execute('UPDATE notifications SET is_read=true WHERE user_id=%s',(g.user['id'],))
    return redirect(url_for('notifications'))

@app.get('/admin')
@roles_required('admin')
def admin_dashboard():
    level=g.user['admin_role']
    if level=='finance': return redirect(url_for('finance_dashboard'))
    if level=='viewer': return render_template('department_home.html',title='Viewer workspace',description='No operational department has been assigned to this account.')
    if level=='support': return redirect(url_for('support_workspace'))
    with get_db() as db:
        rows=db.execute('SELECT b.id,b.pickup_date,b.slot,b.status,u.name AS customer_name FROM bookings b JOIN users u ON u.id=b.customer_id ORDER BY b.created_at DESC LIMIT 6').fetchall()
        stats=db.execute("SELECT count(*) AS total,count(*) FILTER (WHERE status='requested') AS requested,count(*) FILTER (WHERE status='assigned') AS assigned,count(*) FILTER (WHERE status='completed') AS completed FROM bookings").fetchone()
    return render_template('admin.html',bookings=rows,stats=stats,rights=PERMISSIONS.get(level,set()))
@app.get('/admin/support')
@roles_required('admin')
def support_workspace():
    admin_permission('support')
    with get_db() as db:
        tickets=db.execute('SELECT t.*,u.name FROM support_tickets t JOIN users u ON u.id=t.customer_id ORDER BY t.id DESC LIMIT 100').fetchall()
        pending=db.execute("SELECT count(*) AS n FROM email_outbox WHERE status='pending'").fetchone()['n']
        failed=db.execute("SELECT count(*) AS n FROM email_outbox WHERE status='failed'").fetchone()['n']
    return render_template('support_admin.html',tickets=tickets,pending=pending,failed=failed)

@app.post('/admin/worker')
@roles_required('admin')
def create_worker():
    admin_permission("workers")
    try:
        name=text('name',100); email=text('email',254).lower(); password=request.form.get('password','')
        if len(name)<2 or not email_valid(email) or not 10<=len(password)<=128: raise ValueError('Enter a valid worker name, email and password (10–128 characters).')
        with get_db() as db:
            uid=db.execute("INSERT INTO users(name,email,password_hash,role) VALUES(%s,%s,%s,'worker') RETURNING id",(name,email,generate_password_hash(password))).fetchone()['id']; audit(db,"worker.create",uid)
        flash('Worker account created.','success')
    except ValueError as e: return fail(e,'operations',tab='workers')
    except psycopg.errors.UniqueViolation: return fail('Email already exists.','operations',tab='workers')
    return redirect(url_for('operations',tab='workers'))
@app.post('/admin/booking/<int:booking_id>')
@roles_required('admin')
def update_booking(booking_id):
    admin_permission("dispatch")
    action=request.form.get('action'); allowed={'confirm':('requested','confirmed'),'assign':('confirmed','assigned'),'reassign':('assigned','assigned'),'reject':('requested','rejected'),'cancel':(None,'cancelled')}
    if action not in allowed: abort(400)
    try:
        with get_db() as db:
            lock_operations(db); b=booking_for(db,booking_id,True); before,after=allowed[action]
            if b['status'] not in EDITABLE or (before and b['status']!=before): raise ValueError('Invalid booking status transition.')
            if b['review_required'] and action=='confirm' and request.form.get('review_approved')!='on': raise ValueError('Approve special/bulk material eligibility before confirmation.')
            worker=None; vehicle=None; reason=None
            if action in {'cancel','reject'}: reason=text('reason',500) or 'Cancelled/rejected by operations'
            if action in {'assign','reassign'}:
                worker=int(request.form.get('worker_id') or 0)
                if not db.execute("SELECT id FROM users WHERE id=%s AND role='worker' AND is_active",(worker,)).fetchone(): raise ValueError('Choose an active worker.')
                if db.execute("SELECT 1 FROM worker_availability WHERE worker_id=%s AND work_date=%s AND NOT is_available",(worker,b['pickup_date'])).fetchone(): raise ValueError('Worker is unavailable on the pickup date.')
                vehicle=int(request.form.get('vehicle_id') or 0) or None
                v=None
                if vehicle:
                    v=db.execute("SELECT * FROM fleet_vehicles WHERE id=%s AND status='available'",(vehicle,)).fetchone()
                    if not v or v['capacity_kg']<b['weight_kg']: raise ValueError('Choose an available vehicle with sufficient capacity.')
                occupied=db.execute("SELECT id,worker_id,vehicle_id,slot,weight_kg FROM bookings WHERE pickup_date=%s AND slot=%s AND status IN ('assigned','in_progress','completed')",(b['pickup_date'],b['slot'])).fetchall()
                if not dispatch_eligible(b,worker,v,occupied): raise ValueError('Worker slot limit, vehicle sharing or total vehicle capacity would be exceeded.')
            db.execute('UPDATE bookings SET status=%s,worker_id=%s,vehicle_id=%s,cancel_reason=%s,updated_at=now() WHERE id=%s',(after,worker,vehicle,reason,booking_id)); event(db,booking_id,b['status'],after,'Admin '+action); audit(db,'booking.'+action,booking_id); notify(db,b['customer_id'],booking_id,f'Booking #{booking_id}: {after.replace("_"," ")}.')
            if b['worker_id'] and b['worker_id']!=worker: notify(db,b['worker_id'],None,f'Pickup #{booking_id} is no longer assigned to you.')
            if worker: notify(db,worker,booking_id,f'Pickup #{booking_id} assigned for {b["pickup_date"]}, {b["slot"]}. Review your worker dashboard.')
        flash('Booking updated.','success')
    except ValueError as e: return fail(e,'operations',tab='bookings')
    return redirect(url_for('operations',tab='bookings'))
@app.post('/admin/support/<int:ticket_id>')
@roles_required('admin')
def reply_ticket(ticket_id):
    admin_permission("support")
    try:
        reply=text('reply',2000); status=request.form.get('status')
        if not reply or status not in {'open','resolved'}: raise ValueError('Enter a reply and valid ticket status.')
        with get_db() as db:
            t=db.execute('UPDATE support_tickets SET reply=%s,status=%s,updated_at=now() WHERE id=%s RETURNING customer_id,booking_id',(reply,status,ticket_id)).fetchone()
            if not t: abort(404)
            audit(db,'support.reply',ticket_id); notify(db,t['customer_id'],t['booking_id'],f'Support ticket #{ticket_id} has a response. View it in the support centre.')
    except ValueError as e: return fail(e,'support_workspace')
    return redirect(url_for('support_workspace'))
@app.errorhandler(400)
@app.errorhandler(403)
@app.errorhandler(404)
@app.errorhandler(409)
@app.errorhandler(413)
@app.errorhandler(500)
def error_page(error):
    code=error.code; message='Something went wrong. Please try again.' if code==500 else error.description
    return render_template('error.html',code=code,message=message),code

from admin_operations import register_operations
register_operations(app, globals())
from worker_operations import register_worker_operations
register_worker_operations(app, globals())
from finance_operations import register_finance
register_finance(app, globals())
from communication_operations import register_communications
register_communications(app, globals())
from logistics_operations import register_logistics
register_logistics(app, globals())
from sustainability_operations import register_sustainability
register_sustainability(app, globals())
from security_operations import register_security
register_security(app, globals())

if os.getenv('DATABASE_URL'):
    if not os.getenv('SECRET_KEY') or len(os.getenv('SECRET_KEY',''))<32: raise RuntimeError('Set a persistent SECRET_KEY of at least 32 characters.')
    try:
        init_db(); bootstrap_admin()
    except Exception as exc:
        # Do not expose connection strings, SQL statements, passwords or raw provider errors in startup logs.
        raise RuntimeError(f'Database startup failed ({type(exc).__name__}); verify DATABASE_URL, permissions and migrations on a staging branch.') from None
if __name__=='__main__': app.run()
