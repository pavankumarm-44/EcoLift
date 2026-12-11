"""Material ledger, recycling partners and conservative impact reporting."""
from datetime import date,timedelta
from flask import g,request,render_template,redirect,url_for,flash,abort,Response
from sustainability_rules import DESTINATIONS,DIVERTED,quantity,validate_movement,impact_summary
from admin_rules import csv_bytes
import psycopg


def register_sustainability(app,core):
    connect=core['get_db']; roles=core['roles_required']; permission=core['admin_permission']; audit=core['audit']; lock=core['lock_operations']; text=core['text']; fail=core['fail']; today=core['today']
    def report(db,uid=None,start=None,end=None):
        db.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ")
        # Use pickup date consistently for the numerator and denominator; never mix cohorts.
        where="b.status='completed'"; args=[]
        if uid is not None: where+=' AND b.customer_id=%s'; args.append(uid)
        if start is not None: where+=' AND b.pickup_date BETWEEN %s AND %s'; args.extend([start,end])
        measured=db.execute('SELECT COALESCE(sum(a.actual_weight),0) AS kg FROM worker_attempts a JOIN bookings b ON b.id=a.booking_id WHERE a.outcome=\'completed\' AND '+where,tuple(args)).fetchone()['kg']
        rows=db.execute('SELECT m.*, b.pickup_date,c.name AS material_name,p.name AS partner_name FROM material_movements m JOIN bookings b ON b.id=m.booking_id JOIN waste_categories c ON c.code=m.material LEFT JOIN recycling_partners p ON p.id=m.partner_id WHERE m.voided_at IS NULL AND '+where+' ORDER BY m.recorded_at DESC',tuple(args)).fetchall()
        return impact_summary(measured,rows),rows
    @app.get('/account/impact')
    @roles('customer')
    def customer_impact():
        with connect() as db: summary,rows=report(db,g.user['id'])
        return render_template('impact.html',summary=summary,rows=rows[:100])
    def dates():
        end=date.fromisoformat(request.args.get('end',today().isoformat())); start=date.fromisoformat(request.args.get('start',(end-timedelta(days=29)).isoformat()))
        if end<start or (end-start).days>366: raise ValueError('Select a date range of at most 367 days.')
        return start,end
    @app.get('/admin/sustainability')
    @roles('admin')
    def sustainability():
        permission('dispatch')
        try: start,end=dates()
        except ValueError as e: return fail(e,'sustainability')
        with connect() as db:
            summary,rows=report(db,start=start,end=end)
            partners=db.execute('SELECT * FROM recycling_partners ORDER BY name').fetchall()
            materials=db.execute('SELECT code,name FROM waste_categories ORDER BY name').fetchall()
            factors=db.execute('SELECT f.*,c.name FROM impact_factors f JOIN waste_categories c ON c.code=f.material ORDER BY c.name,f.destination').fetchall()
            jobs=db.execute("""SELECT b.id,b.waste_label,b.pickup_date,a.actual_weight, COALESCE((SELECT sum(m.weight_kg) FROM material_movements m WHERE m.booking_id=b.id AND m.voided_at IS NULL),0) AS allocated FROM bookings b JOIN worker_attempts a ON a.booking_id=b.id AND a.outcome='completed' WHERE b.status='completed' AND b.pickup_date BETWEEN %s AND %s ORDER BY b.pickup_date DESC,b.id DESC LIMIT 300""",(start,end)).fetchall()
        return render_template('sustainability.html',summary=summary,rows=rows[:200],partners=partners,materials=materials,factors=factors,jobs=jobs,start=start,end=end,destinations=DESTINATIONS,diverted=sorted(DIVERTED))
    @app.post('/admin/sustainability')
    @roles('admin')
    def sustainability_update():
        permission('dispatch'); action=request.form.get('action')
        try:
            with connect() as db:
                lock(db)
                if action=='partner':
                    pid=int(request.form.get('id','0')); name=text('name',120); facility=text('facility',200); ref=text('reference',150)
                    if len(name)<2 or len(facility)<3: raise ValueError('Enter a partner name and facility.')
                    if pid:
                        row=db.execute('UPDATE recycling_partners SET name=%s,facility=%s,reference=%s,is_active=%s WHERE id=%s RETURNING id',(name,facility,ref or None,request.form.get('active')=='on',pid)).fetchone()
                        if not row: abort(404)
                    else:
                        pid=db.execute('INSERT INTO recycling_partners(name,facility,reference) VALUES(%s,%s,%s) RETURNING id',(name,facility,ref or None)).fetchone()['id']
                    audit(db,'sustainability.partner',pid)
                elif action=='factor':
                    permission('roles'); material=text('material',40); destination=request.form.get('destination'); source=text('source',500)
                    if destination not in DIVERTED or len(source)<10 or not db.execute('SELECT 1 FROM waste_categories WHERE code=%s',(material,)).fetchone(): raise ValueError('Select a material, diversion destination and documented factor source.')
                    factor=quantity(request.form.get('factor'),1000,'0.00001',True)
                    db.execute('INSERT INTO impact_factors(material,destination,kg_co2e_per_kg,source) VALUES(%s,%s,%s,%s) ON CONFLICT(material,destination) DO UPDATE SET kg_co2e_per_kg=EXCLUDED.kg_co2e_per_kg,source=EXCLUDED.source',(material,destination,factor,source)); audit(db,'sustainability.factor',material+':'+destination)
                elif action=='movement':
                    bid=int(request.form.get('booking_id','0')); material=text('material',40); destination=request.form.get('destination'); pid=int(request.form.get('partner_id') or 0) or None; ref=text('reference',150)
                    b=db.execute("SELECT id FROM bookings WHERE id=%s AND status='completed' FOR UPDATE",(bid,)).fetchone()
                    if not b: raise ValueError('Select a completed booking.')
                    a=db.execute("SELECT actual_weight FROM worker_attempts WHERE booking_id=%s AND outcome='completed'",(bid,)).fetchone()
                    allocated=db.execute('SELECT COALESCE(sum(weight_kg),0) AS kg FROM material_movements WHERE booking_id=%s AND voided_at IS NULL',(bid,)).fetchone()['kg']
                    weight=validate_movement(request.form.get('weight'),a['actual_weight'] if a else None,allocated,destination,pid,ref)
                    if not db.execute('SELECT 1 FROM waste_categories WHERE code=%s',(material,)).fetchone(): raise ValueError('Invalid material.')
                    if pid and not db.execute('SELECT 1 FROM recycling_partners WHERE id=%s AND is_active',(pid,)).fetchone(): raise ValueError('Select an active partner.')
                    factor=db.execute('SELECT * FROM impact_factors WHERE material=%s AND destination=%s',(material,destination)).fetchone()
                    mid=db.execute('INSERT INTO material_movements(booking_id,material,weight_kg,destination,partner_id,reference,recorded_by,factor_snapshot,factor_source) VALUES(%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING id',(bid,material,weight,destination,pid,ref,g.user['id'],factor['kg_co2e_per_kg'] if factor else None,factor['source'] if factor else None)).fetchone()['id']; audit(db,'sustainability.movement',mid)
                elif action=='void':
                    permission('roles'); mid=int(request.form.get('id','0')); reason=text('reason',500)
                    if len(reason)<5: raise ValueError('Explain the correction.')
                    if not db.execute('UPDATE material_movements SET voided_at=now(),voided_by=%s,void_reason=%s WHERE id=%s AND voided_at IS NULL RETURNING id',(g.user['id'],reason,mid)).fetchone(): abort(404)
                    audit(db,'sustainability.void',mid)
                else: abort(400)
            flash('Sustainability records updated.','success')
        except (ValueError,OverflowError) as e: return fail(e,'sustainability')
        except psycopg.errors.UniqueViolation: return fail('That name or reference already exists.','sustainability')
        return redirect(url_for('sustainability'))
    @app.get('/admin/sustainability/report.csv')
    @roles('admin')
    def sustainability_csv():
        permission('dispatch')
        try: start,end=dates()
        except ValueError as e: return fail(e,'sustainability')
        with connect() as db: summary,rows=report(db,start=start,end=end)
        data=csv_bytes(['booking_id','pickup_date','material','kg','destination','partner','handover_reference','kg_co2e_per_kg','factor_source'],[(r['booking_id'],r['pickup_date'],r['material_name'],r['weight_kg'],r['destination'],r['partner_name'],r['reference'],r['factor_snapshot'],r['factor_source']) for r in rows])
        return Response(data,mimetype='text/csv',headers={'Content-Disposition':'attachment; filename=ecolift-material-report.csv'})
