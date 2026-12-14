"""Возврат NB-01 в другом сеансе. Только для одноразовой копии демобазы."""
import argparse
import os
from datetime import date
from getpass import getpass

import psycopg

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('--demo-copy', required=True, action='store_true',
                    help='Подтверждение работы на копии. Возврат будет сохранён.')
parser.parse_args()
database = os.getenv('PGDATABASE', '').strip()
if not database or database.lower() == 'lab':
    raise SystemExit('Укажите в PGDATABASE отдельную копию базы, отличную от lab.')
password = os.getenv('desk_user') or getpass('desk_user: ')


def connect():
    return psycopg.connect(user='desk_user', password=password, autocommit=True,
                           host=os.getenv('PGHOST', '127.0.0.1'),
                           dbname=database,
                           require_auth='scram-sha-256', client_encoding='UTF8',
                           options='-c timezone=Asia/Novosibirsk -c statement_timeout=5000')


def movement(c, start, end):
    return c.execute("""SELECT total, closed FROM desk.turnover(%s,%s)
                        WHERE tag='NB-01'""", (start, end)).fetchone()


def late(c, day):
    return c.execute("""SELECT count(*) FROM desk.overdue(%s)
                        WHERE tag='NB-01'""", (day,)).fetchone()[0]


def check(title, actual, expected):
    if actual != expected:
        raise AssertionError((title, actual, expected))
    print('OK', title, actual)


start = date(2026, 12, 8)
old_day = date(2026, 12, 11)
with connect() as reader, connect() as writer:
    today = reader.execute("SELECT current_date").fetchone()[0]
    rows = reader.execute("""SELECT count(*), count(returned),
        count(*) FILTER (WHERE id=2 AND tag='NB-01' AND card='1002'
            AND issued='2026-12-09' AND due='2026-12-10' AND returned IS NULL)
        FROM desk.history""").fetchone()
    if rows != (7, 3, 1) or today < date(2026, 12, 14):
        raise SystemExit('Нужны исходные данные примера и дата от 14.12.2026.')
    with reader.transaction():
        reader.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY')
        check('До возврата. Выдано и закрыто', movement(reader, start, today), (1, 0))
        writer.execute('CALL desk.take_back(2)')
        check('Прежний снимок. Просрочка NB-01', late(reader, today), 1)
    check('После обновления. Выдано и закрыто', movement(reader, start, today), (1, 1))
    check('После обновления. Просрочка NB-01', late(reader, today), 0)
    check('Только день возврата. Выдано и закрыто', movement(reader, today, today), (0, 0))
    check('На 11 декабря. Выдано и закрыто', movement(reader, start, old_day), (1, 0))
    check('На 11 декабря. Просрочка NB-01', late(reader, old_day), 1)
