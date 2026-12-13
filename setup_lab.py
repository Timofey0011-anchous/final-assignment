"""Install into an empty training database. Use an isolated PostgreSQL cluster."""
import argparse
import getpass
import os
from pathlib import Path
import secrets
import subprocess
import psycopg
from psycopg import sql

root = Path(__file__).resolve().parent
parser = argparse.ArgumentParser()
parser.add_argument('--mode', choices=['restore','demo','empty'], default='restore')
parser.add_argument('--reuse-roles', action='store_true')
args = parser.parse_args()
db = os.getenv('PGDATABASE','lab')
user = os.getenv('PGUSER','postgres')
host = os.getenv('PGHOST','127.0.0.1')
port = os.getenv('PGPORT','5432')
password = os.getenv('PGPASSWORD') or getpass.getpass('Пароль администратора PostgreSQL: ')
env = dict(os.environ, PGUSER=user, PGHOST=host, PGPORT=port, PGPASSWORD=password)
credentials = {}
with psycopg.connect(dbname=db, user=user, host=host, port=port, password=password,
                     client_encoding='UTF8') as conn:
    if conn.execute("SELECT to_regnamespace('desk')").fetchone()[0]:
        raise SystemExit('Схема desk уже есть. Выберите пустую БД.')
    if not args.reuse_roles:
        conn.execute((root/'sql/roles.sql').read_text('utf8'))
        for login in ('desk_admin','desk_user','desk_view'):
            pw = secrets.token_urlsafe(15)
            credentials[login] = pw
            conn.execute(sql.SQL("ALTER ROLE {} PASSWORD {}").format(
                sql.Identifier(login), sql.Literal(pw)))
    for stmt in ('REVOKE ALL ON DATABASE {} FROM PUBLIC',
                 'GRANT CREATE ON DATABASE {} TO lab_owner',
                 'GRANT CONNECT ON DATABASE {} TO lab_guest'):
        conn.execute(sql.SQL(stmt).format(sql.Identifier(db)))
    conn.execute('REVOKE CREATE ON SCHEMA public FROM PUBLIC')
    if args.mode != 'restore':
        conn.execute('SET LOCAL ROLE lab_owner')
        conn.execute((root/'sql/schema.sql').read_text('utf8'))
        if args.mode == 'demo':
            conn.execute((root/'sql/demo.sql').read_text('utf8'))
for login, pw in credentials.items():
    print(login, pw)
if args.mode == 'restore':
    subprocess.run(['pg_restore', '--single-transaction', '--no-owner',
                    '--role=lab_owner','--dbname',db,str(root/'sql/lab.dump')],
                   env=env, check=True)
print('База готова:', db)
