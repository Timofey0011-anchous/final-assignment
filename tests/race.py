"""Two independent operator sessions on a fresh demo database. This test commits."""
import os
from getpass import getpass
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
import psycopg

gate=Barrier(2)
password=os.getenv('desk_user') or getpass('desk_user: ')
def connect():
    return psycopg.connect(user='desk_user',password=password,
        host=os.getenv('PGHOST','127.0.0.1'),dbname=os.getenv('PGDATABASE','lab'),
        client_encoding='UTF8', require_auth='scram-sha-256', options='-c timezone=Asia/Novosibirsk')

def worker(holder):
    try:
        with connect() as c:
            gate.wait(timeout=10)
            c.execute('CALL desk.issue(6,%s::int,current_date)',(holder,))
            return 'OK'
    except psycopg.errors.RaiseException as err:
        return err.diag.message_primary
with ThreadPoolExecutor(2) as ex:
    result=sorted(ex.map(worker,[1,2]))
with connect() as c:
    n=c.execute('SELECT count(*) FROM desk.loan WHERE device_id=6 AND returned IS NULL').fetchone()[0]
print(result,'Открытых выдач HD-01:',n)
if result != ['OK','Устройство уже выдано'] or n != 1:
    raise AssertionError((result, n))
