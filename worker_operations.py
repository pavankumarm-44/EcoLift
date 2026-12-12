"""Worker portal. Use core role, CSRF and booking-ownership enforcement."""
from datetime import date,timedelta
from io import BytesIO
from flask import abort,flash,g,redirect,render_template,request,send_file,url_for
from worker_rules import actual_weight,transition,navigation_url


def register_worker_operations(app,core):
    connect=core['get_db']; worker=core['roles_required']('worker'); admin=core['roles_required']('admin'); login=core['login_required']; today=core['today']; lock=core['lock_operations']; text=core['text']; notify=core['notify']; event=core['event']; booking_for=core['booking_for']; fail=core['fail']
    def attendance(db,uid,day):
        return db.execute("SELECT worker_id,work_date,checked_in_at AT TIME ZONE 'Asia/Kolkata' AS checked_in_at,checked_out_at AT TIME ZONE 'Asia/Kolkata' AS checked_out_at FROM worker_attendance WHERE worker_id=%s AND work_date=%s",(uid,day)).fetchone()
    def in_shift(db,uid,day):
        row=attendance(db,uid,day)
        return bool(row and not row['checked_out_at'])
    def available(db,uid,day):
        row=db.execute('SELECT is_available FROM worker_availability WHERE worker_id=%s AND work_date=%s',(uid,day)).fetchone()
        return row is None or row['is_available']
    def operations_notice(db,bid,message):
        for row in db.execute("SELECT id FROM users WHERE role='admin' AND is_active AND admin_role IN ('owner','operations')").fetchall():
            notify(db,row['id'],bid,message)
    def dashboard_context(db,uid):
        day=today(); start=day-timedelta(days=29)
        rows=db.execute("""SELECT b.*,u.name AS customer_name,v.registration AS vehicle_registration FROM bookings b JOIN users u ON u.id=b.customer_id LEFT JOIN fleet_vehicles v ON v.id=b.vehicle_id WHERE b.worker_id=%s AND b.status IN ('assigned','in_progress') ORDER BY b.pickup_date,b.slot,b.id""",(uid,)).fetchall()
        for row in rows: row['navigation_url']=navigation_url(row['address'],row['pincode'])
        history=db.execute("""SELECT id,booking_id,pickup_date,slot,outcome,actual_weight,reason,created_at FROM worker_attempts WHERE worker_id=%s AND pickup_date BETWEEN %s AND %s ORDER BY created_at DESC,id DESC LIMIT 200""",(uid,start,day)).fetchall()
        metrics=db.execute("""SELECT count(*) FILTER(WHERE outcome='completed') AS completed,count(*) FILTER(WHERE outcome='failed') AS failed,count(*) FILTER(WHERE outcome='declined') AS declined,coalesce(sum(actual_weight) FILTER(WHERE outcome='completed'),0) AS weight FROM worker_attempts WHERE worker_id=%s AND pickup_date BETWEEN %s AND %s""",(uid,start,day)).fetchone()
        attendance_days=db.execute('SELECT count(*) AS n FROM worker_attendance WHERE worker_id=%s AND work_date BETWEEN %s AND %s',(uid,start,day)).fetchone()['n']
        return dict(bookings=rows,history=history,metrics=metrics,attendance_days=attendance_days,shift=attendance(db,uid,day),today=day,unread=db.execute('SELECT count(*) AS n FROM notifications WHERE user_id=%s AND NOT is_read',(uid,)).fetchone()['n'])
    @app.get('/worker')
    @worker
    def worker_dashboard():
        with connect() as db: ctx=dashboard_context(db,g.user['id'])
        return render_template('worker.html',**ctx)
    @app.route('/worker/profile',methods=['GET','POST'])
    @worker
    def worker_profile():
        uid=g.user['id']
        if request.method=='POST':
            try:
                name=text('name',100); phone=text('phone',25); contact=text('emergency_contact',100); notes=text('notes',500)
                import re
                if len(name)<2 or (phone and not re.fullmatch(r'[+0-9() -]{7,25}',phone)): raise ValueError('Enter a valid name and phone number.')
                with connect() as db:
                    db.execute("UPDATE users SET name=%s,phone=%s WHERE id=%s AND role='worker'",(name,phone or None,uid))
                    db.execute('INSERT INTO worker_profiles(worker_id,emergency_contact,notes) VALUES(%s,%s,%s) ON CONFLICT(worker_id) DO UPDATE SET emergency_contact=EXCLUDED.emergency_contact,notes=EXCLUDED.notes,updated_at=now()',(uid,contact or None,notes or None))
                flash('Worker profile saved.','success')
            except ValueError as e: return fail(e,'worker_profile')
            return redirect(url_for('worker_profile'))
        with connect() as db: profile=db.execute('SELECT * FROM worker_profiles WHERE worker_id=%s',(uid,)).fetchone() or {}
        return render_template('worker_profile.html',profile=profile)
    @app.post('/worker/attendance')
    @worker
    def worker_attendance():
        uid=g.user['id']; day=today(); action=request.form.get('action')
        try:
            with connect() as db:
                lock(db); row=attendance(db,uid,day)
                if action=='check_in':
                    if row: raise ValueError('Attendance is already recorded for today.')
                    if not available(db,uid,day): raise ValueError('Mark yourself available before checking in.')
                    db.execute('INSERT INTO worker_attendance(worker_id,work_date) VALUES(%s,%s)',(uid,day))
                elif action=='check_out':
                    if not row or row['checked_out_at']: raise ValueError('No active shift today.')
                    if db.execute("SELECT 1 FROM bookings WHERE worker_id=%s AND status='in_progress'",(uid,)).fetchone(): raise ValueError('Finish or report active collections before checking out.')
                    db.execute('UPDATE worker_attendance SET checked_out_at=now() WHERE worker_id=%s AND work_date=%s',(uid,day))
                else: abort(400)
            flash('Attendance recorded.','success')
        except ValueError as e: return fail(e,'worker_dashboard')
        return redirect(url_for('worker_dashboard'))
    @app.route('/worker/availability',methods=['GET','POST'])
    @worker
    def worker_availability():
        uid=g.user['id']; day=today(); end=day+timedelta(days=30)
        if request.method=='POST':
            try:
                selected=date.fromisoformat(request.form.get('work_date','')); value=request.form.get('availability')
                if not day<=selected<=end or value not in ('available','unavailable'): raise ValueError('Choose a date in the next 30 days and a valid availability.')
                with connect() as db:
                    lock(db)
                    if value=='unavailable' and (db.execute("SELECT 1 FROM bookings WHERE worker_id=%s AND pickup_date=%s AND status IN ('assigned','in_progress')",(uid,selected)).fetchone() or in_shift(db,uid,selected)): raise ValueError('Resolve assigned jobs and active attendance before marking unavailable.')
                    db.execute('INSERT INTO worker_availability(worker_id,work_date,is_available) VALUES(%s,%s,%s) ON CONFLICT(worker_id,work_date) DO UPDATE SET is_available=EXCLUDED.is_available',(uid,selected,value=='available'))
                flash('Availability updated.','success')
            except ValueError as e: return fail(e,'worker_availability')
            return redirect(url_for('worker_availability'))
        with connect() as db: rows=db.execute('SELECT * FROM worker_availability WHERE worker_id=%s AND work_date BETWEEN %s AND %s ORDER BY work_date',(uid,day,end)).fetchall()
        return render_template('worker_availability.html',rows=rows,today=day,end=end)
    @app.post('/worker/booking/<int:booking_id>')
    @worker
    def worker_update(booking_id):
        uid=g.user['id']; action=request.form.get('status',''); reason=None; kg=None; proof=None; recipient=None
        try:
            if action in ('failed','decline'):
                reason=text('reason',500)
                if len(reason)<5: raise ValueError('Provide a clear reason (at least five characters).')
            elif action=='completed':
                kg=actual_weight(request.form.get('actual_weight','')); recipient=text('recipient',100)
                if not recipient or request.form.get('confirmed')!='on': raise ValueError('Enter who confirmed collection and acknowledge the handover.')
                photos=core['read_photos']()
                if len(photos)!=1: raise ValueError('Upload exactly one collection verification photo.')
                proof=photos[0]
            with connect() as db:
                lock(db); b=booking_for(db,booking_id,True)
                next_status=transition(b['status'],bool(b['worker_accepted_at']),action)
                if action=='accept':
                    if not available(db,uid,b['pickup_date']): raise ValueError('You are marked unavailable for this date.')
                    db.execute('UPDATE bookings SET worker_accepted_at=now(),updated_at=now() WHERE id=%s',(booking_id,))
                    event(db,booking_id,b['status'],b['status'],'Worker accepted assignment'); operations_notice(db,booking_id,f'Worker accepted pickup #{booking_id}.')
                elif action=='in_progress':
                    if b['pickup_date']!=today(): raise ValueError('Start the pickup on its scheduled date. Contact dispatch for overdue jobs.')
                    if not in_shift(db,uid,today()): raise ValueError('Check in for today before starting a collection.')
                    if db.execute("SELECT 1 FROM bookings WHERE worker_id=%s AND status='in_progress' AND id<>%s",(uid,booking_id)).fetchone(): raise ValueError('Complete or report your active collection before starting another.')
                    db.execute("UPDATE bookings SET status='in_progress',collection_started_at=now(),updated_at=now() WHERE id=%s",(booking_id,)); event(db,booking_id,b['status'],next_status,'Worker started collection'); notify(db,b['customer_id'],booking_id,f'Pickup #{booking_id} is in progress.')
                else:
                    outcome='declined' if action=='decline' else action
                    db.execute('INSERT INTO worker_attempts(booking_id,worker_id,pickup_date,slot,outcome,actual_weight,reason,recipient,proof) VALUES(%s,%s,%s,%s,%s,%s,%s,%s,%s)',(booking_id,uid,b['pickup_date'],b['slot'],outcome,kg,reason,recipient,proof))
                    if action=='completed':
                        db.execute("UPDATE bookings SET status='completed',updated_at=now() WHERE id=%s",(booking_id,)); event(db,booking_id,b['status'],next_status,'Worker recorded weight, evidence and handover'); notify(db,b['customer_id'],booking_id,f'Pickup #{booking_id} completed. Measured weight: {kg} kg.'); operations_notice(db,booking_id,f'Pickup #{booking_id} completed with collection evidence.')
                    else:
                        db.execute("UPDATE bookings SET status='confirmed',worker_id=NULL,vehicle_id=NULL,updated_at=now() WHERE id=%s",(booking_id,)); event(db,booking_id,b['status'],next_status,'Worker declined assignment' if action=='decline' else 'Collection unsuccessful; dispatch review required'); notify(db,b['customer_id'],booking_id,f'Pickup #{booking_id} returned to dispatch for review.'); operations_notice(db,booking_id,f'Pickup #{booking_id}: {outcome}. Review the worker report before redispatch.')
            flash('Job updated.','success')
        except ValueError as e: return fail(e,'worker_dashboard')
        return redirect(url_for('worker_dashboard'))
    @app.get('/worker/history')
    @worker
    def worker_history():
        try:
            day=date.fromisoformat(request.args.get('day',today().isoformat()))
        except ValueError: return fail('Choose a valid date.','worker_dashboard')
        with connect() as db:
            rows=db.execute('SELECT id,booking_id,pickup_date,slot,outcome,actual_weight,reason,created_at FROM worker_attempts WHERE worker_id=%s AND pickup_date=%s ORDER BY created_at DESC',(g.user['id'],day)).fetchall()
            legacy=db.execute("SELECT b.id,b.pickup_date,b.slot,b.status FROM bookings b WHERE b.worker_id=%s AND b.pickup_date=%s AND b.status IN ('completed','cancelled','rejected') AND NOT EXISTS(SELECT 1 FROM worker_attempts a WHERE a.booking_id=b.id AND a.outcome='completed') ORDER BY b.id",(g.user['id'],day)).fetchall()
        return render_template('worker_history.html',rows=rows,legacy=legacy,day=day)
    @app.get('/worker/evidence/<int:attempt_id>')
    @login
    def worker_evidence(attempt_id):
        with connect() as db:
            row=db.execute('SELECT a.worker_id,a.proof,a.outcome,b.customer_id FROM worker_attempts a JOIN bookings b ON b.id=a.booking_id WHERE a.id=%s',(attempt_id,)).fetchone()
        if not row or row['proof'] is None: abort(404)
        role=g.user['role']; uid=g.user['id']
        if not ((role=='admin' and core['permits'](g.user['admin_role'],'workers')) or (role=='worker' and row['worker_id']==uid) or (role=='customer' and row['customer_id']==uid and row['outcome']=='completed')): abort(404)
        return send_file(BytesIO(bytes(row['proof'])),mimetype='image/jpeg',max_age=0)
    @app.get('/admin/worker-reports')
    @admin
    def worker_reports():
        core['admin_permission']('workers')
        try: day=date.fromisoformat(request.args.get('day',today().isoformat()))
        except ValueError: return fail('Choose a valid date.','admin_dashboard')
        with connect() as db:
            shifts=db.execute("SELECT u.id,u.name,u.email,a.checked_in_at AT TIME ZONE 'Asia/Kolkata' AS checked_in_at,a.checked_out_at AT TIME ZONE 'Asia/Kolkata' AS checked_out_at,coalesce(v.is_available,true) AS available,p.emergency_contact,p.notes FROM users u LEFT JOIN worker_profiles p ON p.worker_id=u.id LEFT JOIN worker_attendance a ON a.worker_id=u.id AND a.work_date=%s LEFT JOIN worker_availability v ON v.worker_id=u.id AND v.work_date=%s WHERE u.role='worker' AND u.is_active ORDER BY u.name",(day,day)).fetchall()
            attempts=db.execute('SELECT a.id,a.booking_id,a.worker_id,a.outcome,a.actual_weight,a.reason,a.recipient,a.created_at,u.name FROM worker_attempts a JOIN users u ON u.id=a.worker_id WHERE a.pickup_date=%s ORDER BY a.created_at DESC',(day,)).fetchall()
        return render_template('worker_reports.html',day=day,shifts=shifts,attempts=attempts)
