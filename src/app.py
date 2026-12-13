"""Локальное рабочее место. Один процесс Waitress."""
import os
import secrets
from datetime import timedelta, date
from threading import RLock
from time import monotonic

from flask import (Flask, abort, flash, redirect, render_template, request,
                   session, url_for)
import psycopg
from waitress import serve

app = Flask(__name__)
app.config.update(SECRET_KEY=secrets.token_bytes(32), SESSION_COOKIE_SAMESITE='Strict',
                  SESSION_COOKIE_HTTPONLY=True, MAX_CONTENT_LENGTH=16384)
users = {'desk_view': 'Гость', 'desk_user': 'Оператор', 'desk_admin': 'Администратор'}
pool = {}
lock = RLock()
menus = {'catalog':'Каталог', 'loans':'Выдача и возврат', 'reports':'Отчёты',
         'manage':'Справочники', 'audit':'Журнал'}

@app.before_request
def protect():
    session.setdefault('csrf', secrets.token_urlsafe(24))
    if request.method == 'POST' and request.form.get('csrf') != session['csrf']:
        abort(400)
    with lock:
        for key, (conn, last, guard) in list(pool.items()):
            if monotonic() - last >= 900 or conn.closed:
                with guard:
                    pool.pop(key)[0].close()

@app.after_request
def headers(response):
    response.headers['Cache-Control'] = 'no-store'
    response.headers['Content-Security-Policy'] = "default-src 'self'; frame-ancestors 'none'; form-action 'self'"
    return response

@app.post('/logout')
def logout():
    with lock:
        if session.get('key') in pool:
            conn, _, guard = pool.pop(session['key'])
            with guard:
                conn.close()
    session.clear()
    return redirect('/')

@app.route('/', methods=['GET','POST'])
def login():
    if session.get('key') in pool:
        return redirect('/catalog')
    if request.method == 'POST':
        name = request.form.get('login','').strip()
        pw = request.form.get('password')
        if name in users and pw:
            try:
                conn = psycopg.connect(host=os.getenv('PGHOST','127.0.0.1'),
                    port=os.getenv('PGPORT','5432'), dbname=os.getenv('PGDATABASE','lab'),
                    user=name, password=pw, require_auth='scram-sha-256',
                    connect_timeout=4, autocommit=True,
                    options='-c statement_timeout=5000 -c timezone=Asia/Novosibirsk',
                    client_encoding='UTF8')
                with lock:
                    if len(pool) >= 30:
                        conn.close()
                        abort(503)
                    session.clear()
                    session.update(key=secrets.token_urlsafe(32), user=name)
                    pool[session['key']] = (conn, monotonic(), RLock())
                return redirect('/catalog')
            except psycopg.Error:
                pass
        flash('Вход не выполнен. Проверьте данные и соединение с базой.')
    return render_template('desk.html', page='login')

def change(conn, page, form):
    if page == 'loans' and form['action'] == 'issue':
        conn.execute('CALL desk.issue(%s::int,%s::int,%s)',
                     (int(form['device']), int(form['holder']),
                      date.fromisoformat(form['due'])))
        return 'Выдача зарегистрирована'
    if page == 'loans' and form['action'] == 'return':
        conn.execute('CALL desk.take_back(%s::int)', (int(form['loan']),))
        return 'Возврат зарегистрирован'
    if page == 'manage' and form['action'] == 'device':
        conn.execute('INSERT INTO desk.device(tag,title) VALUES (%s,%s)',
                     (form['tag'].strip().upper(),form['title'].strip()))
        return 'Устройство добавлено'
    if page == 'manage' and form['action'] == 'holder':
        conn.execute('INSERT INTO desk.holder(card,cohort) VALUES (%s,%s)',
                     (form['card'].strip(),form['cohort'].strip()))
        return 'Карточка добавлена'
    abort(403)

def fetch(conn, page):
    data = {}
    today = conn.execute('SELECT current_date').fetchone()[0]
    data.update(today=today, limit=today+timedelta(days=30))
    if page == 'catalog':
        q = request.args.get('q','').strip()[:60]
        data.update(q=q, rows=conn.execute("""
            SELECT tag,title,free FROM desk.catalog
            WHERE strpos(lower(tag || ' ' || title),lower(%s)) > 0
            ORDER BY tag""",(q,)).fetchall())
    if page == 'loans':
        data['devices'] = conn.execute('SELECT * FROM desk.catalog WHERE free ORDER BY tag').fetchall()
        data['holders'] = conn.execute('SELECT * FROM desk.holder ORDER BY card').fetchall()
        data['rows'] = conn.execute("""
            SELECT id,tag,card,due FROM desk.history
            WHERE returned IS NULL ORDER BY due,tag""").fetchall()
    if page == 'reports':
        a, b = today-timedelta(days=6), today
        try:
            start = date.fromisoformat(request.args.get('start',str(a)))
            end = date.fromisoformat(request.args.get('end',str(b)))
            if start > end or end > today:
                raise ValueError
        except ValueError:
            flash('Проверьте границы периода. Начало должно быть не позже конца, конец — не позже текущей даты.')
            return dict(data,start=a,end=b)
        totals = conn.execute('SELECT * FROM desk.turnover(%s,%s)', (start,end)).fetchall()
        late = conn.execute('SELECT * FROM desk.overdue(%s)', (end,)).fetchall()
        data.update(start=start, end=end, totals=totals, late=late)
    if page == 'audit':
        data['rows'] = conn.execute("""
            SELECT logged,actor,action,loan_id FROM desk.audit
            ORDER BY id DESC LIMIT 100""").fetchall()
    return data

@app.route('/<page>', methods=['GET','POST'])
def desk(page):
    key = session.get('key')
    with lock:
        if key not in pool:
            return redirect('/')
        conn, _, guard = pool[key]
        pool[key] = (conn, monotonic(), guard)
    with guard:
        if conn.closed:
            return redirect('/')
        return handle_page(conn, page)

def handle_page(conn, page):
    user = session['user']
    access = {'desk_admin': set(menus), 'desk_user': {'catalog','loans','reports'},
              'desk_view': {'catalog'}}
    allowed = {k:v for k,v in menus.items() if k in access[user]}
    if page not in allowed:
        abort(403)
    try:
        if request.method == 'POST':
            try:
                flash(change(conn, page, request.form))
            except psycopg.errors.RaiseException as exc:
                flash(exc.diag.message_primary)
            except psycopg.errors.UniqueViolation:
                flash('Этот номер уже существует')
            except (psycopg.IntegrityError, psycopg.DataError, ValueError, KeyError):
                flash('Проверьте значения полей и выбранные записи')
            return redirect(url_for('desk',page=page))
        # На обеих таблицах отчёта отражено одно состояние базы.
        with conn.transaction():
            conn.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY')
            data = fetch(conn, page)
        return render_template('desk.html', page=page, menus=allowed,
                               role=users[user], **data)
    except psycopg.errors.InsufficientPrivilege:
        abort(403)
    except psycopg.Error:
        return 'Операция не выполнена. Проверьте соединение и войдите снова.', 503

if __name__ == '__main__':
    serve(app, host='127.0.0.1', port=int(os.getenv('WEB_PORT','5050')))
