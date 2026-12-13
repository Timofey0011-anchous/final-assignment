"""Независимый пересчёт срезов и сводок на контрольном наборе."""
import os
from datetime import date
from getpass import getpass
import psycopg

def day(n):
    return date(2026, 12, n)

# Номер, билет, группа, день выдачи, срок, день возврата в декабре.
records = [
    ('NB-01','1001','ЛАБ-01',7,8,8), ('NB-01','1002','ЛАБ-01',9,10,None),
    ('NB-02','1001','ЛАБ-01',8,10,12), ('PJ-01','1003','ЛАБ-02',10,11,11),
    ('TB-01','1004','ЛАБ-03',11,14,None), ('CM-01','1003','ЛАБ-02',12,13,None),
    ('PJ-01','1001','ЛАБ-01',14,15,None)
]
devices = {'NB-01','NB-02','PJ-01','TB-01','CM-01','HD-01'}
with psycopg.connect(user='desk_user', host=os.getenv('PGHOST','127.0.0.1'),
        dbname=os.getenv('PGDATABASE','lab'), client_encoding='UTF8',
        require_auth='scram-sha-256', options='-c timezone=Asia/Novosibirsk',
        password=os.getenv('desk_user') or getpass('desk_user: ')) as c:
    count = 0
    for end in range(6,15):
        expected = sorted((tag,card,cohort,day(due),end-due)
            for tag,card,cohort,start,due,back in records
            if start <= end and end > due and (back is None or end < back))
        actual = sorted(c.execute('SELECT * FROM desk.overdue(%s)',(day(end),)).fetchall())
        if actual != expected:
            raise AssertionError((end,actual,expected))
        for begin in range(6,end+1):
            counts = {tag:[0,0] for tag in devices}
            for tag,card,cohort,start,due,back in records:
                if begin <= start <= end:
                    counts[tag][0] += 1
                    if back is not None and back <= end:
                        counts[tag][1] += 1
            actual = sorted(c.execute('SELECT tag,total,closed FROM desk.turnover(%s,%s)',
                                      (day(begin),day(end))).fetchall())
            if actual != sorted((tag,*values) for tag,values in counts.items()):
                raise AssertionError((begin,end,actual,counts))
            count += 1
        print(f'OK {day(end)}. Просрочек: {len(expected)}. Интервалов с этим концом: {end-5}.')
    print(f'Проверено сводок: {count}. Срезов: 9.')
