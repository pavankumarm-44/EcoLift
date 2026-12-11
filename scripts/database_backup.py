"""Scheduled PostgreSQL backup and explicit, empty-staging restore. Never prints connection secrets."""
import argparse, os, pathlib, subprocess, sys, tempfile
from datetime import datetime, timezone


def pg_env(url):
    from psycopg.conninfo import conninfo_to_dict
    try: p=conninfo_to_dict(url)
    except Exception: raise ValueError('Invalid PostgreSQL connection configuration.') from None
    if not all(p.get(k) for k in ('host','dbname','user')): raise ValueError('Connection must explicitly identify host, database and user.')
    supported={'host':'PGHOST','port':'PGPORT','dbname':'PGDATABASE','user':'PGUSER','password':'PGPASSWORD','sslmode':'PGSSLMODE','channel_binding':'PGCHANNELBINDING','connect_timeout':'PGCONNECT_TIMEOUT','sslrootcert':'PGSSLROOTCERT','sslcert':'PGSSLCERT','sslkey':'PGSSLKEY','options':'PGOPTIONS'}
    if set(p)-set(supported): raise ValueError('Unsupported connection parameters; use a direct PostgreSQL URL.')
    env={k:v for k,v in os.environ.items() if not k.startswith('PG') and k not in {'DATABASE_URL','BACKUP_DATABASE_URL','RESTORE_DATABASE_URL'}}
    env.update({supported[k]:str(v) for k,v in p.items()}); env.setdefault('PGSSLMODE','require'); env.setdefault('PGCONNECT_TIMEOUT','15')
    return env,(p['host'],p['dbname'])

def run(cmd,env):
    result=subprocess.run(cmd,env=env,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,check=False,timeout=3600)
    if result.returncode: raise RuntimeError(f'{cmd[0]} failed (exit {result.returncode}); check credentials, database availability and client version privately.')

def backup(directory):
    url=os.environ.get('BACKUP_DATABASE_URL')
    if not url: raise ValueError('Set BACKUP_DATABASE_URL to a direct database connection, outside Git.')
    env,_=pg_env(url); directory=pathlib.Path(directory).expanduser().resolve(); directory.mkdir(mode=0o700,parents=True,exist_ok=True)
    # Reject files inside the project; backups must never be committed or served.
    root=pathlib.Path(__file__).resolve().parents[1]
    if directory==root or root in directory.parents: raise ValueError('Choose a private directory outside the repository.')
    fd,name=tempfile.mkstemp(prefix='.ecolift-',suffix='.partial',dir=directory); os.close(fd); temp=pathlib.Path(name)
    try:
        run(['pg_dump','--no-password','--format=custom','--no-owner','--no-privileges','--file',str(temp)],env)
        run(['pg_restore','--list',str(temp)],env)
        stamp=datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
        dest=directory/('ecolift-'+stamp+'.dump'); temp.rename(dest)
        print(f'Backup archive created: {dest.name} ({dest.stat().st_size} bytes). Restore verification is separate.')
    finally: temp.unlink(missing_ok=True)

def restore(file,confirm):
    if confirm!='EMPTY-STAGING': raise ValueError('Confirm EMPTY-STAGING explicitly.')
    from psycopg import connect
    src=os.environ.get('BACKUP_DATABASE_URL'); target=os.environ.get('RESTORE_DATABASE_URL')
    if not src or not target: raise ValueError('Set both backup source and separate staging target URLs.')
    _,source_id=pg_env(src); env,target_id=pg_env(target)
    if source_id==target_id: raise ValueError('Refusing to restore to the backup source database.')
    # Check staging is empty. No destructive clean/drop operation is used.
    with connect(target,connect_timeout=15) as db:
        if db.execute("SELECT 1 FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace WHERE n.nspname NOT IN ('pg_catalog','information_schema') AND n.nspname NOT LIKE 'pg_%' AND c.relkind IN ('r','p','v','m','S','f') LIMIT 1").fetchone(): raise ValueError('Staging database is not empty; refusing restore.')
    path=pathlib.Path(file).expanduser().resolve(strict=True)
    run(['pg_restore','--list',str(path)],env)
    run(['pg_restore','--no-password','--exit-on-error','--single-transaction','--no-owner','--no-privileges','--dbname',env['PGDATABASE'],str(path)],env)
    print('Staging restore completed. Verify row counts, migration markers and application smoke tests before relying on it.')

def main():
    parser=argparse.ArgumentParser(); sub=parser.add_subparsers(dest='action',required=True)
    b=sub.add_parser('backup'); b.add_argument('--directory',required=True)
    r=sub.add_parser('restore-staging'); r.add_argument('--file',required=True); r.add_argument('--confirm',required=True)
    args=parser.parse_args()
    try:
        if args.action=='backup': backup(args.directory)
        else: restore(args.file,args.confirm)
    except (ValueError,RuntimeError,OSError,subprocess.TimeoutExpired) as e:
        # Never print connection values or raw database exceptions.
        print(str(e) if isinstance(e,(ValueError,RuntimeError)) and '://' not in str(e) else 'Backup/restore failed. Inspect the private configuration and client tools.',file=sys.stderr); return 1
    except Exception:
        print('Backup/restore failed. Inspect the private configuration and client tools.',file=sys.stderr); return 1
    return 0
if __name__=='__main__': sys.exit(main())
