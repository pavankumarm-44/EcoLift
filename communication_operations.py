"""Notification delivery and account recovery. Never expose outbox bodies in admin UI."""
import os
from datetime import timedelta
from flask import g, request, session, render_template, redirect, url_for, flash, abort
from werkzeug.security import generate_password_hash, check_password_hash
from communication_rules import digest,new_token,valid_token,phone_e164,TOKEN_TTL,phone_alert
import communication_gateway as gateway
from database import get_db


def rate_limit(db,key,maximum,minutes):
    row=db.execute('''INSERT INTO communication_limits(bucket,hits) VALUES(%s,1)
      ON CONFLICT(bucket) DO UPDATE SET hits=CASE WHEN communication_limits.window_start <= now() - (%s * interval '1 minute') THEN 1 ELSE communication_limits.hits+1 END,
      window_start=CASE WHEN communication_limits.window_start <= now() - (%s * interval '1 minute') THEN now() ELSE communication_limits.window_start END RETURNING hits''',(digest(key),minutes,minutes)).fetchone()
    return row['hits']<=maximum

def queue_account_link(db,user,purpose):
    if not gateway.origin() or not gateway.email_ready(): return False
    # Serialize issuance, consumption, email changes and password changes on the account row.
    user=db.execute('SELECT * FROM users WHERE id=%s AND is_active FOR UPDATE',(user['id'],)).fetchone()
    if not user or (purpose=='verify' and user['email_verified_at']): return False
    if not rate_limit(db,f'account:{purpose}:{user["id"]}',3,60): return False
    db.execute("UPDATE account_tokens SET used_at=now() WHERE user_id=%s AND purpose=%s AND used_at IS NULL",(user['id'],purpose))
    token,h=new_token(); ttl=TOKEN_TTL[purpose]
    db.execute("INSERT INTO account_tokens(token_hash,user_id,purpose,email,expires_at) VALUES(%s,%s,%s,%s,now()+(%s * interval '1 minute'))",(h,user['id'],purpose,user['email'],ttl))
    endpoint='verify_email' if purpose=='verify' else 'reset_password'
    link=gateway.origin()+url_for(endpoint,token=token)
    subject='Verify your EcoLift email' if purpose=='verify' else 'Reset your EcoLift password'
    db.execute('INSERT INTO email_outbox(recipient,subject,body,user_id,token_hash) VALUES(%s,%s,%s,%s,%s)',(user['email'],subject,f'{subject}:\n{link}\nThis link expires in {ttl} minutes. If you did not request it, ignore this email.',user['id'],h))
    g.email_queued=True
    return True

def queue_notice(db,uid,bid,message,milestone=False):
    user=db.execute('''SELECT u.email,u.phone,u.role,u.admin_role,COALESCE(p.email_enabled,true) AS email_enabled,
      p.sms_enabled,p.whatsapp_enabled,p.consent_phone FROM users u LEFT JOIN notification_preferences p ON p.user_id=u.id WHERE u.id=%s AND u.is_active''',(uid,)).fetchone()
    if not user or (user['role']=='customer' and not milestone): return
    db.execute('INSERT INTO notifications(user_id,booking_id,message,admin_scope,milestone) VALUES(%s,%s,%s,%s,%s)',(uid,bid,message[:500],user['admin_role'] if user['role']=='admin' else None,milestone))
    if user['email_enabled']:
        db.execute('INSERT INTO email_outbox(recipient,subject,body,user_id) VALUES(%s,%s,%s,%s)',(user['email'],'EcoLift service update',message[:500]+'\nSign in to EcoLift to view your account.',uid)); g.email_queued=True
    phone=phone_e164(user['phone'])
    if phone and phone==user['consent_phone']:
        for channel in ('sms','whatsapp'):
            if user[channel+'_enabled'] and gateway.message_ready(channel):
                # At most 10 queued alerts per user/channel per hour; in-app alerts are never suppressed.
                if rate_limit(db,f'outbound:{uid}:{channel}',10,60):
                    db.execute('INSERT INTO message_outbox(user_id,channel,recipient,body) VALUES(%s,%s,%s,%s)',(uid,channel,phone,phone_alert(message))); g.email_queued=True

def alert_admins(db,message,bid=None,roles=('owner','operations')):
    for row in db.execute("SELECT id FROM users WHERE role='admin' AND is_active AND admin_role=ANY(%s)",(list(roles),)).fetchall(): queue_notice(db,row['id'],bid,message)

def scrub_expired(db):
    db.execute("""UPDATE email_outbox e SET body='[expired or invalidated account link]',status=CASE WHEN e.status='sent' THEN 'sent' ELSE 'cancelled' END
    FROM account_tokens t WHERE e.token_hash=t.token_hash AND (t.used_at IS NOT NULL OR t.expires_at<=now()) AND e.body NOT LIKE '[%'""")

def send_email_batch(limit=10):
    with get_db() as db: scrub_expired(db)
    if not gateway.email_ready(): return 0
    sent=0
    for _ in range(min(limit,100)):
        with get_db() as db:
            row=db.execute("SELECT * FROM email_outbox WHERE status='pending' AND attempts<5 AND next_attempt_at<=now() ORDER BY id LIMIT 1 FOR UPDATE SKIP LOCKED").fetchone()
            if not row: break
            if row['user_id']:
                current=db.execute('SELECT u.email,u.is_active,COALESCE(p.email_enabled,true) AS enabled FROM users u LEFT JOIN notification_preferences p ON p.user_id=u.id WHERE u.id=%s',(row['user_id'],)).fetchone()
                if not current or not current['is_active'] or current['email']!=row['recipient'] or (not row['token_hash'] and not current['enabled']):
                    db.execute("UPDATE email_outbox SET status='cancelled',body='[cancelled]' WHERE id=%s",(row['id'],)); continue
            if row['token_hash'] and not db.execute('SELECT 1 FROM account_tokens WHERE token_hash=%s AND used_at IS NULL AND expires_at>now()',(row['token_hash'],)).fetchone():
                db.execute("UPDATE email_outbox SET status='cancelled',body='[expired account link]' WHERE id=%s",(row['id'],)); continue
            try: pid=gateway.send_email(row)
            except Exception:
                db.execute("UPDATE email_outbox SET attempts=attempts+1,status=CASE WHEN attempts+1>=5 THEN 'failed' ELSE 'pending' END,next_attempt_at=now()+interval '5 minutes' WHERE id=%s",(row['id'],)); continue
            db.execute("UPDATE email_outbox SET status='sent',provider_id=%s,sent_at=now(),attempts=attempts+1,body=CASE WHEN token_hash IS NOT NULL THEN '[account link sent]' ELSE body END WHERE id=%s",(str(pid)[:160],row['id'])); sent+=1
    return sent

def send_message_batch(limit=10):
    channels=[c for c in ('sms','whatsapp') if gateway.message_ready(c)]
    if not channels: return 0
    sent=0
    for _ in range(min(limit,100)):
        with get_db() as db:
            row=db.execute("SELECT * FROM message_outbox WHERE status='pending' AND channel=ANY(%s) ORDER BY id LIMIT 1 FOR UPDATE SKIP LOCKED",(channels,)).fetchone()
            if not row: break
            p=db.execute('SELECT u.phone,u.is_active,p.* FROM users u JOIN notification_preferences p ON p.user_id=u.id WHERE u.id=%s',(row['user_id'],)).fetchone()
            if not p or not p['is_active'] or not p[row['channel']+'_enabled'] or p['consent_phone']!=row['recipient'] or phone_e164(p['phone'])!=row['recipient']:
                db.execute("UPDATE message_outbox SET status='cancelled' WHERE id=%s",(row['id'],)); continue
            try: pid,state=gateway.send_message(row)
            except Exception:
                # A timeout may mean the provider accepted it. Do not automatically resend.
                db.execute("UPDATE message_outbox SET status='review',attempts=attempts+1 WHERE id=%s",(row['id'],)); continue
            db.execute("UPDATE message_outbox SET status='submitted',provider_id=%s,provider_status=%s,sent_at=now(),attempts=attempts+1 WHERE id=%s",(str(pid)[:160],str(state)[:40],row['id'])); sent+=1
    return sent

def register_communications(app,core):
    login_required=core['login_required']; roles_required=core['roles_required']; admin_permission=core['admin_permission']; audit=core['audit']
    def token_row(db,token,purpose,lock=False):
        if not valid_token(token): return None
        row=db.execute('SELECT * FROM account_tokens WHERE token_hash=%s AND purpose=%s AND used_at IS NULL AND expires_at>now()',(digest(token),purpose)).fetchone()
        if not row: return None
        user=db.execute('SELECT * FROM users WHERE id=%s AND is_active'+(' FOR UPDATE' if lock else ''),(row['user_id'],)).fetchone()
        if not user or user['email']!=row['email']: return None
        if lock and not db.execute('SELECT 1 FROM account_tokens WHERE token_hash=%s AND used_at IS NULL AND expires_at>now() FOR UPDATE',(digest(token),)).fetchone(): return None
        return user

    @app.get('/account/communications')
    @login_required
    def communication_settings():
        with get_db() as db: p=db.execute('SELECT * FROM notification_preferences WHERE user_id=%s',(g.user['id'],)).fetchone()
        return render_template('communication_settings.html',prefs=p or dict(email_enabled=True,sms_enabled=False,whatsapp_enabled=False,consent_phone=None),phone=phone_e164(g.user['phone']),email_available=bool(gateway.origin() and gateway.email_ready()),sms_available=gateway.message_ready('sms'),whatsapp_available=gateway.message_ready('whatsapp'))

    @app.post('/account/communications')
    @login_required
    def save_communication_settings():
        with get_db() as db:
            u=db.execute('SELECT * FROM users WHERE id=%s FOR UPDATE',(g.user['id'],)).fetchone(); phone=phone_e164(u['phone'])
            sms=request.form.get('sms')=='on'; wa=request.form.get('whatsapp')=='on'
            if (sms or wa) and (not phone or request.form.get('consent')!='on' or not check_password_hash(u['password_hash'],request.form.get('password','')[:128])):
                flash('Confirm your phone ownership, consent and current password to enable phone alerts.','error'); return redirect(url_for('communication_settings'))
            db.execute('''INSERT INTO notification_preferences(user_id,email_enabled,sms_enabled,whatsapp_enabled,consent_phone) VALUES(%s,%s,%s,%s,%s)
             ON CONFLICT(user_id) DO UPDATE SET email_enabled=EXCLUDED.email_enabled,sms_enabled=EXCLUDED.sms_enabled,whatsapp_enabled=EXCLUDED.whatsapp_enabled,consent_phone=EXCLUDED.consent_phone,updated_at=now()''',(u['id'],request.form.get('email')=='on',sms,wa,phone if sms or wa else None))
        flash('Notification preferences saved.','success'); return redirect(url_for('communication_settings'))

    @app.post('/account/verify/request')
    @login_required
    def request_verification():
        with get_db() as db: queued=queue_account_link(db,g.user,'verify')
        flash('Verification email queued.' if queued else 'Already verified, temporarily rate limited, or email delivery is not configured.','info'); return redirect(url_for('communication_settings'))

    @app.route('/account/verify/<token>',methods=['GET','POST'])
    def verify_email(token):
        with get_db() as db:
            user=token_row(db,token,'verify',request.method=='POST')
            if user and request.method=='POST':
                db.execute('UPDATE users SET email_verified_at=now() WHERE id=%s',(user['id'],)); db.execute("UPDATE account_tokens SET used_at=now() WHERE user_id=%s AND purpose='verify' AND used_at IS NULL",(user['id'],))
                flash('Email verified.','success'); return redirect(url_for('login'))
        return render_template('account_link.html',mode='verify',valid=bool(user))

    @app.route('/forgot-password',methods=['GET','POST'])
    def forgot_password():
        if request.method=='POST':
            email=request.form.get('email','').strip().lower()[:254]
            with get_db() as db:
                if rate_limit(db,'reset-ip:'+str(request.remote_addr),15,60) and rate_limit(db,'reset-email:'+email,3,60):
                    u=db.execute('SELECT * FROM users WHERE email=%s AND is_active',(email,)).fetchone()
                    if u: queue_account_link(db,u,'reset')
            flash('If an eligible account exists and email is configured, a reset link will be sent.','info'); return redirect(url_for('forgot_password'))
        return render_template('account_link.html',mode='forgot',valid=True)

    @app.route('/reset-password/<token>',methods=['GET','POST'])
    def reset_password(token):
        with get_db() as db:
            user=token_row(db,token,'reset',request.method=='POST')
            if user and request.method=='POST':
                password=request.form.get('password','')
                if not 10<=len(password)<=128 or password!=request.form.get('confirm'): flash('Enter matching passwords of 10–128 characters.','error')
                else:
                    db.execute('UPDATE users SET password_hash=%s,session_version=session_version+1,email_verified_at=COALESCE(email_verified_at,now()) WHERE id=%s',(generate_password_hash(password),user['id']))
                    db.execute('UPDATE account_tokens SET used_at=now() WHERE user_id=%s AND used_at IS NULL',(user['id'],)); session.clear(); flash('Password reset. Sign in again.','success'); return redirect(url_for('login'))
        return render_template('account_link.html',mode='reset',valid=bool(user))

    @app.post('/notifications/<int:notification_id>/read')
    @login_required
    def read_notification(notification_id):
        with get_db() as db:
            if not db.execute("UPDATE notifications SET is_read=true WHERE id=%s AND user_id=%s AND (%s<>'customer' OR milestone) AND (%s<>'admin' OR %s='owner' OR admin_scope=%s) RETURNING id",(notification_id,g.user['id'],g.user['role'],g.user['role'],g.user['admin_role'],g.user['admin_role'])).fetchone(): abort(404)
        return redirect(url_for('notifications'))

    @app.get('/admin/communications')
    @roles_required('admin')
    def communications_admin():
        admin_permission('support')
        with get_db() as db:
            emails=db.execute('SELECT status,count(*) AS n FROM email_outbox GROUP BY status ORDER BY status').fetchall()
            messages=db.execute('SELECT channel,status,count(*) AS n FROM message_outbox GROUP BY channel,status ORDER BY channel,status').fetchall()
            recent=db.execute('SELECT id,channel,status,provider_status,created_at FROM message_outbox ORDER BY id DESC LIMIT 50').fetchall()
        return render_template('communications_admin.html',emails=emails,messages=messages,recent=recent,email_available=gateway.email_ready(),sms_available=gateway.message_ready('sms'),whatsapp_available=gateway.message_ready('whatsapp'))

    @app.post('/admin/communications/send')
    @roles_required('admin')
    def communications_send():
        admin_permission('support')
        with get_db() as db: audit(db,'communications.send','outbox')
        # Bound request time; CLI handles larger batches.
        e=send_email_batch(1); m=send_message_batch(1)
        flash(f'{e} email(s) accepted, {m} phone message(s) submitted. Provider acceptance is not delivery confirmation.','info'); return redirect(url_for('communications_admin'))

    @app.cli.command('send-communications')
    def send_communications_command(): print(f'Email accepted: {send_email_batch(100)}; phone submitted: {send_message_batch(100)}')
