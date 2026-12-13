"""Run only against a fresh installation with demo data."""
import os
from getpass import getpass
import psycopg

def db(user):
    return psycopg.connect(user=user,password=os.getenv(user) or getpass(user+': '),
        host=os.getenv('PGHOST','127.0.0.1'),dbname=os.getenv('PGDATABASE','lab'),
        options='-c timezone=Asia/Novosibirsk',client_encoding='UTF8')

def check(label, actual, expected):
    if actual != expected:
        raise AssertionError((label,actual,expected))
    print('OK',label,actual)

def deny(conn,stmt,code):
    try:
        with conn.transaction():
            conn.execute(stmt)
    except psycopg.Error as error:
        check(stmt,error.sqlstate,code)
    else:
        raise AssertionError(stmt)

with db('desk_view') as g, db('desk_user') as u, db('desk_admin') as a:
    for c in (g,u,a):
        c.execute('BEGIN')
    check('Свободно',g.execute('select tag from desk.catalog where free order by tag').fetchall(),
          [('HD-01',),('NB-02',)])
    deny(g,'select * from desk.holder','42501')
    deny(g,'call desk.issue(6,1,current_date)','42501')
    deny(u,'update desk.loan set returned=current_date where id=2','42501')
    deny(u,'select * from desk.audit','42501')
    deny(a,"insert into desk.device(tag,title) values ('NB-01','Дубль')",'23505')
    deny(a,"insert into desk.holder(card,cohort) values ('xyz','Test')",'23514')
    check('Сводка',u.execute("""select tag,total,closed from desk.turnover('2026-12-08','2026-12-14')
                                 order by tag""").fetchall(),
          [('CM-01',1,0),('HD-01',0,0),('NB-01',1,0),('NB-02',1,1),('PJ-01',2,1),('TB-01',1,0)])
    for day, expected in [(10,[]),(11,[('NB-01',1),('NB-02',1)]),
                          (12,[('NB-01',2)]),(14,[('NB-01',4),('CM-01',1)])]:
        check('Просрочки '+str(day),u.execute('select tag,days from desk.overdue(%s::date)',
              (f'2026-12-{day}',)).fetchall(),expected)
    check('Один день',u.execute("""select tag from desk.turnover('2026-12-12','2026-12-12')
                                   where total>0""").fetchall(),[('CM-01',)])
    deny(u,'call desk.issue(6,1,current_date+31)','P0001')
    deny(u,'call desk.issue(6,1,current_date-1)','P0001')
    deny(u,'call desk.issue(6,999999,current_date)','23503')
    a.execute('call desk.issue(6,1,current_date+30)')
    number=a.execute('select id from desk.loan where device_id=6 and returned is null').fetchone()[0]
    deny(a,'call desk.issue(6,2,current_date)','P0001')
    a.execute('call desk.take_back(%s::int)',(number,))
    deny(a,f'call desk.take_back({number})','P0001')
    check('Журнал',a.execute('select action,actor from desk.audit where loan_id=%s order by id',
                             (number,)).fetchall(),[('Выдача','desk_admin'),('Возврат','desk_admin')])
    check('Статус',a.execute('select free from desk.catalog where id=6').fetchone(),(True,))
    for c in (g,u,a):
        c.rollback()
