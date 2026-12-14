"""Два оператора выдают один диск. Запускайте только на копии учебной базы."""
import argparse
import os
from concurrent.futures import ThreadPoolExecutor
from getpass import getpass
from threading import Barrier

import psycopg

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('--demo-copy', required=True, action='store_true',
                    help='Подтверждение работы на копии. Выдача будет сохранена.')
parser.parse_args()
database = os.getenv('PGDATABASE', '').strip()
if not database or database.lower() == 'lab':
    raise SystemExit('Укажите в PGDATABASE отдельную копию базы, отличную от lab.')
password = os.getenv('desk_user') or getpass('desk_user: ')


def connect():
    return psycopg.connect(user='desk_user', password=password,
                           host=os.getenv('PGHOST', '127.0.0.1'),
                           dbname=database,
                           client_encoding='UTF8', require_auth='scram-sha-256',
                           options='-c timezone=Asia/Novosibirsk -c statement_timeout=10000')


gate = Barrier(2)


def worker(holder):
    try:
        with connect() as conn:
            gate.wait(timeout=10)
            conn.execute('CALL desk.issue(6,%s::int,current_date)', (holder,))
            return 'OK'
    except psycopg.errors.RaiseException as err:
        return err.diag.message_primary


# Тест сохраняет одну выдачу, поэтому проверяем номера из исходного примера.
with connect() as conn:
    ready = conn.execute("""
        SELECT (SELECT count(*) FROM desk.history) = 7
           AND EXISTS (SELECT FROM desk.catalog WHERE id=6 AND tag='HD-01' AND free)
           AND EXISTS (SELECT FROM desk.holder WHERE id=1 AND card='1001')
           AND EXISTS (SELECT FROM desk.holder WHERE id=2 AND card='1002')
    """).fetchone()[0]
    if not ready:
        raise SystemExit('Для проверки нужна свежая копия демонстрационной базы.')

with ThreadPoolExecutor(2) as executor:
    result = sorted(executor.map(worker, [1, 2]))
with connect() as conn:
    count = conn.execute("""
        SELECT count(*) FROM desk.loan WHERE device_id=6 AND returned IS NULL
    """).fetchone()[0]
print(result, 'Открытых выдач HD-01:', count)
if result != ['OK', 'Устройство уже выдано'] or count != 1:
    raise AssertionError((result, count))
