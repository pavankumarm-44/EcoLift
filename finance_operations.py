"""Post-collection payment, reconciliation, receipts, refunds and cash handover."""
import io, os, json, secrets
from datetime import date,timedelta,datetime,timezone
from urllib.parse import urlencode
from flask import g,request,abort,render_template,redirect,url_for,flash,send_file,jsonify
from reportlab.pdfgen import canvas
from reportlab.lib.pagesizes import A4
from payment_rules import paise,rupees,signature_ok,provider_id,hosted_url,validate_link,captured_payment,validate_refund
import payment_gateway as gateway
from admin_rules import csv_bytes
from release_rules import handover_code, handover_digest, handover_matches

def register_finance(app,core):
    conn=core['get_db']; roles=core['roles_required']; booking_for=core['booking_for']; notify=core['notify']; audit=core['audit']; check=core['admin_permission']; today=core['today']
    def payment(db,bid): return db.execute('SELECT * FROM booking_payments WHERE booking_id=%s FOR UPDATE',(bid,)).fetchone()
    def log(db,bid,action,detail=''):
        db.execute('INSERT INTO payment_events(booking_id,action,actor_id,detail) VALUES(%s,%s,%s,%s)',(bid,action,g.user['id'] if g.user else None,detail[:200]))
    def finance(): check('refunds')
    def completed(b):
        if b['status']!='completed': raise ValueError('Payment is available after collection completion.')
    def ensure_mode(p):
        if gateway.mode()!=p['mode']: raise ValueError('Gateway mode differs from this transaction. Contact finance.')
    def save_link(db,p,link):
        lid=validate_link(link,p)
        url=hosted_url(link['short_url']) if link.get('short_url') else None
        db.execute("UPDATE booking_payments SET gateway_link_id=%s,gateway_url=%s,state=CASE WHEN state='creating' THEN 'pending' ELSE state END WHERE booking_id=%s",(lid,url,p['booking_id']))
        return url
    def reconcile(db,p,link):
        ensure_mode(p); save_link(db,p,link)
        if link.get('status')!='paid': return False
        entries=link.get('payments') or []
        if len(entries)!=1: raise ValueError('Unexpected number of payments; contact finance.')
        pid=provider_id(entries[0].get('payment_id'),'pay_')
        if p['state']=='paid':
            if p['gateway_payment_id']!=pid: raise ValueError('Conflicting payment ID.')
            return True
        entity=gateway.api('payments/'+pid); captured_payment(link,entity,p)
        db.execute("UPDATE booking_payments SET state='paid',gateway_payment_id=%s,method=%s,paid_at=now() WHERE booking_id=%s",(pid,str(entity.get('method') or 'online')[:30],p['booking_id']))
        log(db,p['booking_id'],'online.verified',pid)
        b=db.execute('SELECT customer_id FROM bookings WHERE id=%s',(p['booking_id'],)).fetchone()
        notify(db,b['customer_id'],p['booking_id'],f'Payment verified for pickup #{p["booking_id"]} ({p["mode"]} mode).')
        return True
    def fetch_link(p):
        ensure_mode(p)
        if p['gateway_link_id']: return gateway.api('payment_links/'+provider_id(p['gateway_link_id'],'plink_'))
        result=gateway.api('payment_links?'+urlencode({'reference_id':p['reference']}))
        items=result.get('payment_links')
        if not isinstance(items,list): raise ValueError('Unexpected gateway response. Contact finance.')
        matches=[x for x in items if x.get('reference_id')==p['reference']]
        if len(matches)>1: raise ValueError('Multiple provider links; contact finance.')
        return gateway.api('payment_links/'+provider_id(matches[0]['id'],'plink_')) if matches else None
    @app.get('/payments/<int:bid>')
    @roles('customer','worker','admin')
    def payment_page(bid):
        with conn() as db:
            b=booking_for(db,bid)
            if g.user['role']=='admin': finance()
            p=db.execute('SELECT * FROM booking_payments WHERE booking_id=%s',(bid,)).fetchone()
            r=db.execute('SELECT * FROM refund_requests WHERE booking_id=%s',(bid,)).fetchone()
            events=db.execute('SELECT action,detail,created_at FROM payment_events WHERE booking_id=%s ORDER BY id DESC',(bid,)).fetchall()
        return render_template('payment.html',b=b,p=p,r=r,events=events,mode=gateway.mode())
    @app.post('/payments/<int:bid>/online')
    @roles('customer')
    def online_payment(bid):
        try:
            current_mode=gateway.mode()
            if not current_mode: raise ValueError('Online payments are not configured; contact EcoLift about cash payment.')
            # Commit stable reference before any external side effect. All paths lock booking first.
            with conn() as db:
                b=booking_for(db,bid,True); completed(b); p=payment(db,bid)
                if not p:
                    db.execute("INSERT INTO booking_payments(booking_id,amount_paise,channel,mode,state,reference) VALUES(%s,%s,'online',%s,'creating',%s)",(bid,paise(b['price_inr']),current_mode,'EL-'+str(bid)+'-'+secrets.token_hex(8)))
                elif p['channel']!='online': raise ValueError('Cash payment is already recorded for this booking.')
            with conn() as db:
                b=booking_for(db,bid,True); p=payment(db,bid); ensure_mode(p)
                if p['state']=='paid': return redirect(url_for('payment_page',bid=bid))
                link=fetch_link(p)
                if link is None:
                    # Provider reference is unique. Never generate a new reference after an ambiguous timeout.
                    link=gateway.api('payment_links',{'amount':p['amount_paise'],'currency':'INR','accept_partial':False,'reference_id':p['reference'],'description':f'EcoLift pickup #{bid}','notify':{'sms':False,'email':False},'reminder_enable':False})
                if reconcile(db,p,link): return redirect(url_for('payment_page',bid=bid))
                if link.get('status')!='created': raise ValueError('Payment link is not active. Contact finance before paying.')
                url=hosted_url(link.get('short_url'))
            return redirect(url,303)
        except ValueError as e: flash(str(e),'error'); return redirect(url_for('payment_page',bid=bid))
    @app.post('/payments/<int:bid>/refresh')
    @roles('customer','admin')
    def refresh_payment(bid):
        try:
            if g.user['role']=='admin': finance()
            with conn() as db:
                booking_for(db,bid,True); p=payment(db,bid)
                if not p or p['channel']!='online': raise ValueError('No online payment to verify.')
                link=fetch_link(p)
                if not link: raise ValueError('No matching provider link yet. Try opening the payment link again.')
                paid=reconcile(db,p,link)
            flash('Payment verified.' if paid else 'Payment not captured yet.','success' if paid else 'info')
        except ValueError as e: flash(str(e),'error')
        return redirect(url_for('payment_page',bid=bid))
    @app.post('/webhooks/razorpay')
    def razorpay_webhook():
        raw=request.get_data(cache=True)
        if not signature_ok(raw,request.headers.get('X-Razorpay-Signature',''),os.getenv('RAZORPAY_WEBHOOK_SECRET','')): abort(403)
        try:
            body=json.loads(raw)
            if body.get('event')!='payment_link.paid': return jsonify(ok=True)
            link=body['payload']['payment_link']['entity']; ref=link['reference_id']
            with conn() as db:
                record=db.execute('SELECT booking_id FROM booking_payments WHERE reference=%s AND channel=\'online\'',(ref,)).fetchone()
                if not record: return jsonify(ok=True)
                bid=record['booking_id']; db.execute('SELECT id FROM bookings WHERE id=%s FOR UPDATE',(bid,)); p=payment(db,bid)
                ensure_mode(p)
                # Re-fetch provider record; never trust browser result or webhook amount alone.
                actual=gateway.api('payment_links/'+provider_id(link['id'],'plink_'))
                if not reconcile(db,p,actual): return jsonify(ok=False),503
            return jsonify(ok=True)
        except (KeyError,TypeError,ValueError,AttributeError): return jsonify(ok=False),503
    @app.get('/worker/cash')
    @roles('worker')
    def worker_cash():
        with conn() as db:
            rows=db.execute("SELECT b.id,b.pickup_date,b.price_inr,p.state,p.channel,p.mode,p.cash_remitted_at FROM bookings b LEFT JOIN booking_payments p ON p.booking_id=b.id WHERE b.status='completed' AND b.worker_id=%s ORDER BY b.pickup_date DESC,b.id DESC LIMIT 200",(g.user['id'],)).fetchall()
        return render_template('worker_cash.html',rows=rows)
    @app.post('/payments/<int:bid>/cash')
    @roles('worker')
    def cash_report(bid):
        try:
            if g.user['role']=='admin': finance()
            if request.form.get('confirmed')!='on': raise ValueError('Confirm actual cash received.')
            with conn() as db:
                b=booking_for(db,bid,True); completed(b); p=payment(db,bid)
                if p: raise ValueError('A payment record already exists. Contact finance before collecting again.')
                if paise(request.form.get('amount'))!=paise(b['price_inr']): raise ValueError('Cash amount must equal the booking charge.')
                collector=g.user['id'] if g.user['role']=='worker' else None
                db.execute("INSERT INTO booking_payments(booking_id,amount_paise,channel,mode,state,reference,collector_id,reported_at,method) VALUES(%s,%s,'cash','cash','cash_reported',%s,%s,now(),'cash')",(bid,paise(b['price_inr']),'CASH-'+str(bid),collector))
                log(db,bid,'cash.reported')
                core['alert_admins'](db,f'Cash reported for pickup #{bid}. Verify the physical handover in Finance.',None,roles=('owner','finance'))
            flash('Cash reported. Finance must verify receipt.','success')
        except ValueError as e: flash(str(e),'error')
        return redirect(url_for('payment_page',bid=bid))
    @app.post('/payments/<int:bid>/handover-code')
    @roles('worker')
    def issue_handover_code(bid):
        try:
            with conn() as db:
                booking_for(db,bid,True); p=payment(db,bid)
                if not p or p['channel']!='cash' or p['collector_id']!=g.user['id'] or p['state'] not in ('cash_reported','paid') or p['cash_remitted_at']: raise ValueError('No outstanding cash handover for this booking.')
                prior=db.execute('SELECT issued_at FROM cash_handover_challenges WHERE booking_id=%s FOR UPDATE',(bid,)).fetchone()
                if prior and prior['issued_at']>datetime.now(timezone.utc)-timedelta(seconds=60): raise ValueError('Wait 60 seconds before requesting another code.')
                code=handover_code(); nonce=secrets.token_hex(16); h=handover_digest(app.secret_key,bid,g.user['id'],p['amount_paise'],nonce,code)
                db.execute("""INSERT INTO cash_handover_challenges(booking_id,worker_id,amount_paise,nonce,code_hash,expires_at) VALUES(%s,%s,%s,%s,%s,now()+interval '5 minutes') ON CONFLICT(booking_id) DO UPDATE SET worker_id=EXCLUDED.worker_id,amount_paise=EXCLUDED.amount_paise,nonce=EXCLUDED.nonce,code_hash=EXCLUDED.code_hash,issued_at=now(),expires_at=EXCLUDED.expires_at,attempts=0,used_at=NULL""",(bid,g.user['id'],p['amount_paise'],nonce,h))
            return render_template('handover_code.html',bid=bid,code=code,amount=rupees(p['amount_paise']))
        except ValueError as e: return core['fail'](e,'payment_page',bid=bid)
    @app.post('/admin/finance/<int:bid>/cash')
    @roles('admin')
    def cash_verify(bid):
        finance(); error=None
        try:
            with conn() as db:
                b=booking_for(db,bid,True); p=payment(db,bid)
                if not p or p['channel']!='cash' or p['state'] not in ('cash_reported','paid') or p['cash_remitted_at']: raise ValueError('No outstanding cash report found.')
                ref=core['text']('reference',150) or f'EL-HANDOVER-{bid}'
                if request.form.get('confirmed')!='on': raise ValueError('Confirm the actual counted cash.')
                if paise(request.form.get('amount'))!=p['amount_paise']: raise ValueError('Counted cash must equal the reported amount. Reconcile any discrepancy before verification.')
                if p['collector_id']:
                    ch=db.execute('SELECT * FROM cash_handover_challenges WHERE booking_id=%s FOR UPDATE',(bid,)).fetchone()
                    if not ch or ch['used_at'] or ch['expires_at']<=datetime.now(timezone.utc) or ch['attempts']>=5 or ch['worker_id']!=p['collector_id'] or ch['amount_paise']!=p['amount_paise']:
                        raise ValueError('Ask the worker for a new handover code.')
                    if not handover_matches(app.secret_key,bid,p['collector_id'],p['amount_paise'],ch['nonce'],request.form.get('otp',''),ch['code_hash']):
                        db.execute('UPDATE cash_handover_challenges SET attempts=attempts+1 WHERE booking_id=%s',(bid,)); error='Invalid handover code. After five incorrect attempts, a new code is required.'
                    else: db.execute('UPDATE cash_handover_challenges SET used_at=now() WHERE booking_id=%s',(bid,))
                elif p['state']=='paid': raise ValueError('Direct legacy store cash was already verified.')
                if not error:
                    db.execute("UPDATE booking_payments SET state='paid',paid_at=COALESCE(paid_at,now()),verified_by=COALESCE(verified_by,%s),cash_remitted_at=now(),cash_remitted_by=%s,cash_remittance_ref=%s WHERE booking_id=%s",(g.user['id'],g.user['id'],ref,bid))
                    log(db,bid,'cash.handover_verified',ref); audit(db,'cash.handover_verified',bid)
                    if p['collector_id']: notify(db,p['collector_id'],bid,f'Cash handover for pickup #{bid} verified by finance.')
            flash(error or 'Cash counted, handover verified and receipt available.','error' if error else 'success')
        except ValueError as e: flash(str(e),'error')
        return redirect(url_for('payment_page',bid=bid))
    @app.post('/admin/finance/refunds/<int:rid>')
    @roles('admin')
    def process_refund(rid):
        finance(); bid=None
        try:
            with conn() as db:
                base=db.execute('SELECT booking_id FROM refund_requests WHERE id=%s',(rid,)).fetchone()
                if not base: abort(404)
                bid=base['booking_id']; b=booking_for(db,bid,True); p=payment(db,bid); r=db.execute('SELECT * FROM refund_requests WHERE id=%s FOR UPDATE',(rid,)).fetchone()
                if not p or p['state']!='paid' or r['status']!='approved' or paise(r['amount'])>p['amount_paise']: raise ValueError('An approved refund and verified payment are required.')
                if p['channel']=='cash':
                    ref=core['text']('reference',150)
                    if not ref or request.form.get('confirmed')!='on': raise ValueError('Record cash refund only after actual money has been returned.')
                    if p['collector_id'] and not p['cash_remitted_at']: raise ValueError('Reconcile worker cash handover first.')
                    db.execute("UPDATE refund_requests SET status='recorded',payment_verified=true,external_reference=%s,updated_by=%s,updated_at=now() WHERE id=%s",(ref,g.user['id'],rid)); log(db,bid,'refund.cash',ref); audit(db,'refund.cash',rid); notify(db,b['customer_id'],bid,f'Cash refund recorded for pickup #{bid}.')
                else:
                    ensure_mode(p); pid=provider_id(p['gateway_payment_id'],'pay_'); receipt='EL-refund-'+str(rid); amt=paise(r['amount'])
                    if r['gateway_refund_id']: entity=gateway.api('refunds/'+provider_id(r['gateway_refund_id'],'rfnd_'))
                    elif request.form.get('confirmed')=='on': entity=gateway.api('payments/'+pid+'/refund',{'amount':amt,'receipt':receipt,'speed':'normal'},headers={'X-Refund-Idempotency':receipt})
                    else: raise ValueError('Confirm refund initiation.')
                    remote,state=validate_refund(entity,pid,amt,receipt)
                    db.execute("UPDATE refund_requests SET gateway_refund_id=%s,gateway_state=%s,status=CASE WHEN %s='processed' THEN 'recorded' ELSE status END,payment_verified=(%s='processed'),external_reference=%s,updated_by=%s,updated_at=now() WHERE id=%s",(remote,state,state,state,remote,g.user['id'],rid)); log(db,bid,'refund.'+state,remote); audit(db,'refund.'+state,rid)
                    if state=='processed': notify(db,b['customer_id'],bid,f'Online refund processed for pickup #{bid} ({p["mode"]} mode).')
            flash('Refund status updated; pending is not a completed refund.','success')
        except ValueError as e: flash(str(e),'error')
        return redirect(url_for('payment_page',bid=bid)) if bid else redirect(url_for('finance_dashboard'))
    @app.get('/payments/<int:bid>/receipt.pdf')
    @roles('customer','admin')
    def receipt_pdf(bid):
        if g.user['role']=='admin': finance()
        with conn() as db:
            b=booking_for(db,bid); p=payment(db,bid); r=db.execute("SELECT amount FROM refund_requests WHERE booking_id=%s AND status='recorded' AND payment_verified",(bid,)).fetchone()
        if not p or p['state']!='paid': abort(409,description='Receipt available after verified payment.')
        out=io.BytesIO(); pdf=canvas.Canvas(out,pagesize=A4); pdf.setTitle(f'EcoLift payment receipt {bid}'); pdf.setFont('Helvetica-Bold',22); pdf.drawString(45,790,'EcoLift | Payment receipt'); pdf.setFont('Helvetica',12)
        lines=[f'Receipt EL-P-{bid}',f'Mode: {p["mode"].upper()}'+(' (TEST ONLY - NO REAL MONEY)' if p['mode']=='test' else ''),f'Amount: INR {rupees(p["amount_paise"]):.2f}',f'Method: {p["method"]}',f'Verified: {p["paid_at"]}',f'Reference: {p["gateway_payment_id"] or p["reference"]}',f'Verified refund: INR {r["amount"] if r else 0:.2f}','Not a GST tax invoice.']
        for i,line in enumerate(lines): pdf.drawString(45,750-i*25,line)
        pdf.save(); out.seek(0); return send_file(out,mimetype='application/pdf',as_attachment=True,download_name=f'EcoLift-receipt-{bid}.pdf')
    def report(db):
        start=date.fromisoformat(request.args.get('start') or (today()-timedelta(days=30)).isoformat()); end=date.fromisoformat(request.args.get('end') or today().isoformat())
        if end<start or (end-start).days>366: raise ValueError('Choose a date range of up to 366 days.')
        rows=db.execute("SELECT b.id,b.pickup_date,b.price_inr,u.name AS customer_name,p.*,w.name AS collector_name,r.amount AS refund_amount,r.status AS refund_status,r.payment_verified FROM bookings b JOIN users u ON u.id=b.customer_id LEFT JOIN booking_payments p ON p.booking_id=b.id LEFT JOIN users w ON w.id=p.collector_id LEFT JOIN refund_requests r ON r.booking_id=b.id WHERE b.status='completed' AND b.pickup_date BETWEEN %s AND %s ORDER BY b.pickup_date DESC,b.id DESC",(start,end)).fetchall()
        # Cohort by pickup date, not bank settlement date. Separate test funds.
        totals={k:0 for k in ('online','cash','test','refund','test_refund','unremitted','due','reported','store')}
        for r in rows:
            if r['channel']=='cash' and r['collector_id'] and r['state'] in ('cash_reported','paid'): totals['reported']+=r['amount_paise']
            if r['channel']=='cash' and r['state']=='paid' and (r['cash_remitted_at'] or not r['collector_id']): totals['store']+=r['amount_paise']
            if r['state']=='cash_reported' and r['collector_id']: totals['unremitted']+=r['amount_paise']
            if r['state']!='paid': totals['due']+=int(r['price_inr']*100); continue
            n=r['amount_paise']; k='test' if r['mode']=='test' else r['channel']; totals[k]+=n
            if r['refund_status']=='recorded' and r['payment_verified']: totals['test_refund' if k=='test' else 'refund']+=paise(r['refund_amount'])
            if k=='cash' and r['collector_id'] and not r['cash_remitted_at']: totals['unremitted']+=n
        return start,end,rows,{k:rupees(v) for k,v in totals.items()}
    @app.get('/admin/finance')
    @roles('admin')
    def finance_dashboard():
        finance()
        try:
            with conn() as db: start,end,rows,totals=report(db)
        except ValueError as e: abort(400,description=str(e))
        return render_template('finance.html',start=start,end=end,rows=rows,totals=totals,mode=gateway.mode())
    @app.get('/admin/finance/report.csv')
    @roles('admin')
    def finance_csv():
        finance()
        try:
            with conn() as db: _,_,rows,_=report(db)
        except ValueError as e: abort(400,description=str(e))
        fields=['id','pickup_date','customer_name','price_inr','channel','mode','state','paid_at','gateway_payment_id','collector_name','cash_remitted_at','refund_status','refund_amount','payment_verified']
        return send_file(io.BytesIO(csv_bytes(fields,[[r[k] for k in fields] for r in rows])),mimetype='text/csv',as_attachment=True,download_name='EcoLift-finance.csv')
