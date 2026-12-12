"""Account throttling, sanitized monitoring and retention controls."""
import os, secrets
import click
from flask import Flask, g, request, session, render_template, redirect, url_for, flash, abort
from werkzeug.security import generate_password_hash, check_password_hash
from security_rules import bucket, valid_login_input, safe_label, review_transition

# Use a dummy hash for missing or inactive accounts to reduce timing differences.
DUMMY_HASH=generate_password_hash(secrets.token_hex(32))
class SafeFlask(Flask):
    def log_exception(self, exc_info):
        # Default Flask logging may print reset-token paths, query parameters and database exceptions.
        self.logger.error('application_error request_id=%s endpoint=%s kind=%s',getattr(g,'request_id','unknown'),safe_label(request.endpoint),safe_label(exc_info[0].__name__))
        g.error_type=safe_label(exc_info[0].__name__)

def consume(db,key,limit):
    row=db.execute("""INSERT INTO login_limits(bucket,hits) VALUES(%s,1)
        ON CONFLICT(bucket) DO UPDATE SET hits=CASE WHEN login_limits.window_start<=now()-interval '15 minutes' THEN 1 ELSE LEAST(login_limits.hits+1,1000000) END,
        window_start=CASE WHEN login_limits.window_start<=now()-interval '15 minutes' THEN now() ELSE login_limits.window_start END RETURNING hits""",(key,)).fetchone()
    return row['hits']<=limit

def authenticate(db,email,password,secret,ip):
    # Always acquire buckets in the same order. IP cap is deliberately high for shared networks.
    ip_key=bucket(secret,'ip',ip); account_key=bucket(secret,'account',email)
    if not consume(db,ip_key,120): return None
    if not consume(db,account_key,10): return None
    if not valid_login_input(email,password): return None
    user=db.execute('SELECT * FROM users WHERE email=%s FOR UPDATE',(email,)).fetchone()
    ok=check_password_hash(user['password_hash'] if user and user['is_active'] else DUMMY_HASH,password)
    if not user or not user['is_active'] or not ok: return None
    db.execute('DELETE FROM login_limits WHERE bucket=%s',(account_key,))
    return user

def retention_cleanup(db):
    # Financial, booking, collection proof and audit records are NOT automatically deleted.
    statements=["DELETE FROM worker_live_locations WHERE expires_at<=now()",
        "DELETE FROM cash_handover_challenges WHERE expires_at<now()-interval '1 day'",
        "DELETE FROM login_limits WHERE window_start<now()-interval '1 day'",
        "DELETE FROM communication_limits WHERE window_start<now()-interval '7 days'",
        "UPDATE email_outbox e SET body='[expired or invalidated account link]',status=CASE WHEN status='sent' THEN 'sent' ELSE 'cancelled' END,token_hash=NULL FROM account_tokens t WHERE e.token_hash=t.token_hash AND (t.used_at IS NOT NULL OR t.expires_at<=now())",
        "DELETE FROM account_tokens WHERE (used_at IS NOT NULL OR expires_at<=now()) AND created_at<now()-interval '7 days'",
        "DELETE FROM operational_errors WHERE created_at<now()-interval '30 days'",
        "DELETE FROM email_outbox WHERE status IN ('sent','cancelled','failed') AND created_at<now()-interval '90 days' AND token_hash IS NULL",
        "DELETE FROM message_outbox WHERE status IN ('submitted','cancelled','review') AND created_at<now()-interval '90 days'"]
    return sum(db.execute(s).rowcount for s in statements)

def register_security(app,core):
    connect=core['get_db']; login=core['login_required']; roles=core['roles_required']; permission=core['admin_permission']; audit=core['audit']; text=core['text']; fail=core['fail']
    @app.after_request
    def monitor(response):
        rid=getattr(g,'request_id',None) or secrets.token_hex(16)
        response.headers['X-Request-ID']=rid
        if os.getenv('SESSION_COOKIE_SECURE','true').lower()=='true': response.headers.setdefault('Strict-Transport-Security','max-age=31536000')
        if response.status_code>=500:
            endpoint=safe_label(request.endpoint); kind=getattr(g,'error_type','http_'+str(response.status_code))
            app.logger.error('request_failed request_id=%s endpoint=%s kind=%s',rid,endpoint,kind)
            try:
                with connect() as db: db.execute('INSERT INTO operational_errors(request_id,endpoint,error_type) VALUES(%s,%s,%s)',(rid,endpoint,kind))
            except Exception: app.logger.warning('monitor_store_unavailable request_id=%s',rid)
        return response
    @app.get('/privacy')
    def privacy_policy(): return render_template('legal.html',page='privacy')
    @app.get('/terms')
    def terms(): return render_template('legal.html',page='terms')
    @app.route('/account/privacy',methods=['GET','POST'])
    @login
    def privacy_requests():
        if request.method=='POST':
            try:
                kind=request.form.get('kind'); note=text('note',500)
                if kind not in {'access','correction','deletion'}: raise ValueError('Select a valid request type.')
                with connect() as db:
                    u=db.execute('SELECT password_hash FROM users WHERE id=%s AND is_active FOR UPDATE',(g.user['id'],)).fetchone()
                    password=request.form.get('password','')
                    if not u or not 0<len(password)<=128 or not check_password_hash(u['password_hash'],password): raise ValueError('Confirm your current password.')
                    if not db.execute("INSERT INTO privacy_requests(user_id,kind,note) VALUES(%s,%s,%s) ON CONFLICT(user_id,kind) WHERE status IN ('requested','reviewing') DO NOTHING RETURNING id",(g.user['id'],kind,note)).fetchone(): raise ValueError('An open request of this type already exists.')
                flash('Privacy request submitted for review. No records have been deleted automatically.','success')
            except ValueError as e: return fail(e,'privacy_requests')
            return redirect(url_for('privacy_requests'))
        with connect() as db: rows=db.execute('SELECT * FROM privacy_requests WHERE user_id=%s ORDER BY id DESC',(g.user['id'],)).fetchall()
        return render_template('privacy_requests.html',rows=rows)
    @app.route('/admin/reliability',methods=['GET','POST'])
    @roles('admin')
    def reliability():
        permission('roles')
        if request.method=='POST':
            try:
                with connect() as db:
                    if request.form.get('action')=='cleanup':
                        n=retention_cleanup(db); audit(db,'security.retention_cleanup',n); flash(f'Cleanup affected {n} expired or old records.','success')
                    elif request.form.get('action')=='review':
                        target=int(request.form.get('id','0')); resolution=text('resolution',1000)
                        row=db.execute('SELECT * FROM privacy_requests WHERE id=%s FOR UPDATE',(target,)).fetchone()
                        if not row: abort(404)
                        state=review_transition(row['status'],request.form.get('status'))
                        if len(resolution)<5: raise ValueError('Describe the review outcome and any retained records.')
                        db.execute('UPDATE privacy_requests SET status=%s,resolution=%s,reviewed_by=%s,updated_at=now() WHERE id=%s',(state,resolution,g.user['id'],target)); audit(db,'privacy.'+state,target)
                    else: abort(400)
            except ValueError as e: return fail(e,'reliability')
            return redirect(url_for('reliability'))
        with connect() as db:
            errors=db.execute('SELECT * FROM operational_errors ORDER BY id DESC LIMIT 100').fetchall()
            requests=db.execute('SELECT p.*,u.name,u.email FROM privacy_requests p JOIN users u ON u.id=p.user_id ORDER BY p.id DESC LIMIT 200').fetchall()
            migrations=db.execute('SELECT version,applied_at FROM schema_migrations ORDER BY version').fetchall()
        return render_template('reliability.html',errors=errors,requests=requests,migrations=migrations)
    @app.cli.command('recover-owner')
    @click.option('--email',prompt='Owner account email')
    def recover_owner(email):
        """Emergency recovery from a trusted private shell, not a public endpoint."""
        if not click.confirm('Reset an existing active owner password and revoke its sessions?'): return
        password=click.prompt('New password (12–128 characters)',hide_input=True,confirmation_prompt=True)
        if not 12<=len(password)<=128: raise click.ClickException('Password length must be 12–128 characters.')
        email=email.strip().lower()
        with connect() as db:
            # Same lock ordering as sign-in: account bucket before user row.
            db.execute('DELETE FROM login_limits WHERE bucket=%s',(bucket(app.secret_key,'account',email),))
            u=db.execute("SELECT id FROM users WHERE email=%s AND role='admin' AND admin_role='owner' AND is_active FOR UPDATE",(email,)).fetchone()
            if not u: raise click.ClickException('No active owner matches that account.')
            db.execute('UPDATE users SET password_hash=%s,session_version=session_version+1 WHERE id=%s',(generate_password_hash(password),u['id']))
            db.execute('UPDATE account_tokens SET used_at=now() WHERE user_id=%s AND used_at IS NULL',(u['id'],))
            db.execute("UPDATE email_outbox SET body='[invalidated account link]',status=CASE WHEN status='sent' THEN 'sent' ELSE 'cancelled' END WHERE user_id=%s AND token_hash IS NOT NULL",(u['id'],))
            db.execute("INSERT INTO admin_audit(actor_id,action,target) VALUES(NULL,'security.owner_recovery',%s)",(str(u['id']),))
        click.echo('Owner password updated. Existing sessions and account links are invalidated.')

    @app.cli.command('retention-cleanup')
    def cleanup_command():
        with connect() as db: n=retention_cleanup(db)
        print(f'Cleanup affected {n} rows.')
