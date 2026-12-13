import csv
import hashlib
import hmac
import io
import json
import os
import re
import secrets
import sqlite3
import time
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import parse_qsl

import qrcode
import zxingcpp
import news
from flask import Flask, abort, g, jsonify, request, send_file
from icalendar import Calendar
from PIL import Image
from werkzeug.exceptions import HTTPException

ROOT = Path(__file__).resolve().parent
if (ROOT / '.env').exists():
    for line in (ROOT / '.env').read_text('utf-8-sig').splitlines():
        key, _, value = line.partition('=')
        if key.strip() in ('BOT_TOKEN', 'ADMIN_IDS', 'APP_URL'):
            os.environ.setdefault(key.strip(), value.strip())

TOKEN = os.getenv('BOT_TOKEN', '')
ADMINS = os.getenv('ADMIN_IDS', '').replace(' ', '').split(',')
DEMO = os.getenv('ITAM_DEMO') == '1'
DB = ROOT / ('demo.sqlite' if DEMO else 'itam.sqlite')
MSK = timezone(timedelta(hours=3))
app = Flask(__name__, static_folder='itam-mini-app', static_url_path='')
app.config['MAX_CONTENT_LENGTH'] = 16 * 1024**2
Image.MAX_IMAGE_PIXELS = 16_000_000


def now():
    return datetime.now(MSK).replace(tzinfo=None, microsecond=0)


def connect():
    db = sqlite3.connect(DB, isolation_level=None)
    db.row_factory = sqlite3.Row
    db.execute('pragma foreign_keys=on')
    return db


def setup():
    db = connect()
    db.executescript("""
    CREATE TABLE IF NOT EXISTS students(id INTEGER PRIMARY KEY,name TEXT,grp TEXT,custom TEXT,calendar TEXT DEFAULT '[]');
    CREATE TABLE IF NOT EXISTS groupset(name TEXT PRIMARY KEY,lessons TEXT);
    CREATE TABLE IF NOT EXISTS courses(item INTEGER PRIMARY KEY REFERENCES items,lessons TEXT);
    CREATE TABLE IF NOT EXISTS terms(item INTEGER PRIMARY KEY REFERENCES items,format TEXT,club INTEGER REFERENCES items,ends TEXT,repeat TEXT,finish TEXT);
    CREATE TABLE IF NOT EXISTS items(id INTEGER PRIMARY KEY,kind TEXT,title TEXT,body TEXT,place TEXT,start TEXT,capacity INTEGER,updated TEXT,change TEXT DEFAULT '',contact TEXT,photo BLOB);
    CREATE TABLE IF NOT EXISTS members(item INTEGER REFERENCES items,id INTEGER REFERENCES students,PRIMARY KEY(item,id));
    CREATE TABLE IF NOT EXISTS files(id INTEGER PRIMARY KEY,item INTEGER REFERENCES items,title TEXT,opens TEXT,filename TEXT,data BLOB);
    CREATE TABLE IF NOT EXISTS codes(item INTEGER PRIMARY KEY REFERENCES items,code TEXT UNIQUE,expires INTEGER,day TEXT);
    CREATE TABLE IF NOT EXISTS visits(item INTEGER REFERENCES items,id INTEGER REFERENCES students,day TEXT,PRIMARY KEY(item,id,day));
    """)
    if DEMO and not db.execute('select 1 from items').fetchone():
        template = (ROOT / 'itam-mini-app/schedule.csv').read_text('utf-8-sig')
        for n in (1, 2):
            db.execute('insert into groupset values(?,?)', (f'ИКН-0{n} · демо', json.dumps(parse_csv(template.replace('Б-204',f'Б-20{n}')))))
        for kind, title, body, place, days in [
            ('Курс','Алгоритмы с нуля','Разберём поиск и сортировку на Python. Возьми ноутбук.','Б-204',1),
            ('Хакатон','ITAM Hack','Знакомство с кейсами и формирование команд.','Точка кипения',2),
            ('Встреча','Знакомство с ITAM','Клубы, проекты и ответы на вопросы первокурсников.','Холл Г',0),
            ('Ментор','Алекс','Помогу выбрать первый проект и подготовиться к стажировке.','Python · Backend',0),
            ('Ментор','Саша','Разберём портфолио и соберём первый прототип.','UX/UI · Figma',0),
            ('Ментор','Женя','Подскажу, с чего начать изучение нейросетей.','ML · Data Science',0)]:
            start = (now()+timedelta(days=days)).strftime('%Y-%m-%dT18:00') if kind!='Ментор' else ''
            db.execute('insert into items(kind,title,body,place,start,capacity,updated) values(?,?,?,?,?,?,?)',
                       (kind,title,body,place,start,30,now().isoformat()))
    if DEMO:
        for name, field, about in [
            ('Лера', 'Frontend · React', 'Помогу собрать первый сайт и разобраться с JavaScript.'),
            ('Тимур', 'Алгоритмы · C++', 'Разберём задачи для первого контеста.'),
            ('Ника', 'Аналитика · SQL', 'Покажу, как исследовать данные и строить отчёты.'),
            ('Даня', 'Android · Kotlin', 'Помогу опубликовать первое приложение.'),
            ('Аня', 'Продукт · UX', 'Помогу провести интервью и проверить идею проекта.')]:
            db.execute("""insert into items(kind,title,body,place,start,capacity,updated)
                select 'Ментор',?,?,?,'',30,? where not exists
                (select 1 from items where kind='Ментор' and title=?)""",
                (name,about,field,now().isoformat(),name))
    for channel, (title, description) in news.CLUBS.items():
        db.execute("""insert into items(kind,title,body,place,start,capacity,updated,contact)
                    select 'Клуб',?,?,?,'',0,?,? where not exists
                    (select 1 from items where kind='Клуб' and contact=?)""",
                   (title,description,'@'+channel,now().isoformat(),channel,channel))
    if DEMO and not db.execute("select 1 from items where kind='Курс' and title='Основы C++'").fetchone():
        first = now().date()+timedelta(days=2)
        course = db.execute("""insert into items(kind,title,body,place,start,capacity,updated)
            values('Курс','Основы C++','Три вечера практики. От первой программы до работы с векторами.','Г-112',?,20,?)""",
            (first.isoformat()+'T18:00',now().isoformat())).lastrowid
        db.execute("insert into terms values(?,'Интенсив',null,?,'daily','19:30')",
                   (course,(first+timedelta(days=2)).isoformat()))
    if DEMO:
        db.execute("""insert or ignore into terms
            select c.id,'Семестровый',club.id,date(c.start,'+112 days'),
            case when exists(select 1 from courses where item=c.id) then 'csv' else 'weekly' end,'19:30'
            from items c, items club where c.id=1 and c.title='Алгоритмы с нуля'
            and club.kind='Клуб' and club.contact='hack_misis'""")
    db.close()


def parse_csv(text):
    rows = csv.reader(io.StringIO(text), delimiter=';')
    if next(rows, []) != 'Неделя;День;Начало;Конец;Предмет;Место'.split(';'):
        raise ValueError('Нужен CSV по шаблону с разделителем ;')
    result = []
    for i, row in enumerate(rows, 2):
        if not row:
            continue
        try:
            week, day, start, end, title, place = map(str.strip,row)
            if week not in ('верхняя','нижняя','обе') or day not in 'Пн Вт Ср Чт Пт Сб Вс'.split():
                raise ValueError
            if not title or not place or not start < end or any(datetime.strptime(t,'%H:%M').strftime('%H:%M')!=t for t in (start,end)):
                raise ValueError
            result.append([week,day,start,end,title,place])
        except ValueError:
            raise ValueError(f'Проверь строку {i} в CSV')
    if not 1 <= len(result) <= 200:
        raise ValueError('Допустимо от 1 до 200 занятий')
    return result


def identity(raw):
    try:
        data = dict(parse_qsl(raw, strict_parsing=True))
        signature = data.pop('hash')
        key = hmac.digest(b'WebAppData', TOKEN.encode(), 'sha256')
        payload = '\n'.join(f'{k}={v}' for k,v in sorted(data.items()))
        if TOKEN and hmac.compare_digest(signature, hmac.new(key,payload.encode(),hashlib.sha256).hexdigest()) and -30 <= time.time()-int(data['auth_date']) <= 86400:
            user = json.loads(data['user'])
            return int(user['id']), user['first_name']
    except (KeyError, TypeError, ValueError):
        pass
    abort(401,'Открой приложение заново через меню Telegram-бота.')


@app.before_request
def auth():
    if not request.path.startswith('/api/'):
        return
    if DEMO:
        if request.host.split(':')[0] not in ('localhost','127.0.0.1') or request.headers.get('X-ITAM')!='1' or request.headers.get('X-Forwarded-For'):
            abort(403)
        g.uid, name = 1,'Студент ИКН'
    else:
        g.uid, name = identity(request.headers.get('X-Telegram-Init-Data',''))
    g.admin = DEMO or str(g.uid) in ADMINS
    if request.path.startswith('/api/admin/') and not g.admin:
        abort(403)
    g.db = connect()
    g.db.execute('begin immediate')
    g.db.execute('insert into students(id,name) values(?,?) on conflict(id) do update set name=excluded.name',(g.uid,name))


@app.after_request
def finish(response):
    if 'db' in g:
        if response.status_code < 400:
            g.db.commit()
        response.headers['Cache-Control']='no-store'
    return response


@app.teardown_request
def close(error):
    if 'db' in g:
        g.db.close()


@app.errorhandler(HTTPException)
@app.errorhandler(ValueError)
def fail(error):
    return jsonify(error=getattr(error,'description',str(error))), getattr(error,'code',422)


@app.get('/')
def home():
    return app.send_static_file('index.html')


@app.get('/news-cover/<channel>/<int:key>')
def news_cover(channel,key):
    try:
        posts = json.loads(news.CACHE.read_text('utf-8'))['posts']
        url = next(p['photo'] for p in posts if p['id']==key and p.get('channel','itatmisis')==channel)
        data = news.image_data(url)
    except (OSError, ValueError, StopIteration):
        abort(404)
    return send_file(io.BytesIO(data),mimetype='image/jpeg',max_age=86400)


@app.get('/api/state')
def state():
    me = dict(g.db.execute('select * from students where id=?',(g.uid,)).fetchone())
    groups = [r[0] for r in g.db.execute('select name from groupset order by name')]
    group = g.db.execute('select lessons from groupset where name=?',(me['grp'],)).fetchone()
    lessons = json.loads(me['custom'] or (group[0] if group else '[]'))
    me['custom'] = bool(me['custom'])
    me['calendar'] = json.loads(me['calendar'])
    items = [dict(r) for r in g.db.execute("""select id,kind,title,body,place,start,capacity,updated,change,contact,photo is not null as photo,
        (select count(*) from members where item=items.id) as taken,
        exists(select 1 from members where item=items.id and id=?) as joined from items order by updated desc,id desc""",(g.uid,))]
    for item in items:
        key = item['id']
        timetable = g.db.execute('select lessons from courses where item=?',(key,)).fetchone()
        item['lessons'] = json.loads(timetable[0]) if timetable else []
        term = g.db.execute('select format,club,ends,repeat,finish from terms where item=?',(key,)).fetchone()
        if term:
            item.update(dict(term))
            if term['repeat']!='csv':
                start=datetime.fromisoformat(item['start'])
                days='Пн Вт Ср Чт Пт Сб Вс'.split()
                if term['repeat']=='weekly':
                    days=[days[start.weekday()]]
                item['lessons']=[['обе',d,item['start'][11:],term['finish'],item['title'],item['place']] for d in days]
        item['visits'] = [v[0] for v in g.db.execute('select day from visits where item=? and id=?',(key,g.uid))]
        item['materials'] = [dict(f) for f in g.db.execute("""select id,title,opens,filename from files where item=? and
          (? or (? and opens<=?)) order by opens""",(key,g.admin,item['joined'],now().isoformat()))]
        if g.admin:
            item['people'] = [dict(p) for p in g.db.execute("""select s.id,s.name,(select group_concat(day) from visits where item=m.item and id=s.id) as days
                from members m join students s on s.id=m.id where m.item=?""",(key,))]
    return jsonify(me=me,groups=groups,items=items,lessons=lessons,admin=g.admin,demo=DEMO,today=now().date().isoformat())


@app.post('/api/schedule')
def schedule():
    group = request.form.get('group')
    if group:
        if not g.db.execute('select 1 from groupset where name=?',(group,)).fetchone():
            abort(404,'Группа не найдена')
        g.db.execute('update students set grp=?,custom=null where id=?',(group,g.uid))
    else:
        data = request.files['file'].read(100001)
        if len(data)>100000:
            abort(422,'CSV до 100 КБ')
        lessons = json.dumps(parse_csv(data.decode('utf-8-sig')))
        if request.form.get('item'):
            key = int(request.form['item'])
            if not g.admin or get_item(key)['kind'] != 'Курс':
                abort(403)
            g.db.execute('insert or replace into courses values(?,?)',(key,lessons))
            g.db.execute("update terms set repeat='csv' where item=?",(key,))
            g.db.execute("update items set updated=?,change='Обновлено расписание курса' where id=?",(now().isoformat(),key))
        elif request.form.get('name','').strip():
            if not g.admin:
                abort(403)
            g.db.execute('insert or replace into groupset values(?,?)',(request.form['name'].strip(),lessons))
        else:
            g.db.execute('update students set custom=? where id=?',(lessons,g.uid))
    return jsonify(ok=True)


@app.post('/api/calendar')
def calendar():
    entries = []
    if 'file' in request.files:
        try:
            data = request.files['file'].read(1000001)
            if len(data)>1000000:
                raise ValueError
            for event in Calendar.from_ical(data).walk('VEVENT'):
                dt = event.decoded('DTSTART')
                if isinstance(dt,datetime) and dt.tzinfo:
                    dt = dt.astimezone(MSK)
                entries.append([dt.isoformat()[:16],str(event['SUMMARY'])])
            if not entries:
                raise ValueError
        except Exception:
            abort(422,'Нужен календарь .ics с событиями до 1 МБ')
    g.db.execute('update students set calendar=? where id=?',(json.dumps(entries),g.uid))
    return jsonify(ok=True)


def get_item(key):
    item = g.db.execute('select * from items where id=?',(key,)).fetchone()
    if not item:
        abort(404,'Событие не найдено')
    return item


@app.post('/api/admin/item')
def save_item():
    f = request.form
    key = int(f.get('id') or 0)
    old = get_item(key) if key else None
    kind = f['kind']
    start = f.get('start','')
    contact = f.get('contact','').strip().lstrip('@')
    if kind not in ('Курс','Встреча','Хакатон','Ментор','Клуб'):
        abort(422)
    if old and kind != old['kind']:
        abort(422)
    if contact and not re.fullmatch('[A-Za-z0-9_]{5,32}',contact):
        abort(422,'Проверь имя пользователя Telegram')
    if kind=='Клуб':
        start = ''
        contact=contact.lower()
        if old and old['contact'] in news.CLUBS and contact!=old['contact']:
            abort(422,'Канал подключённого клуба менять нельзя')
        if contact and g.db.execute("select 1 from items where kind='Клуб' and contact=? and id!=?", (contact,key)).fetchone():
            abort(409,'Этот клуб уже есть в каталоге')
    elif kind=='Ментор':
        if not contact:
            abort(422,'Укажи контакт ментора')
        start = ''
    elif datetime.fromisoformat(start).strftime('%Y-%m-%dT%H:%M') != start:
        abort(422,'Проверь дату')
    values = [f[x].strip() for x in ('title','body','place')]
    if not all(values):
        abort(422,'Заполни все поля')
    capacity = int(f.get('capacity') or 30)
    if kind!='Клуб' and capacity < max(1,g.db.execute('select count(*) from members where item=?',(key,)).fetchone()[0]):
        abort(409,'Вместимость меньше числа участников')
    photo = old['photo'] if old else None
    if request.files.get('photo'):
        try:
            image = Image.open(request.files['photo'])
            image.thumbnail((480,480))
            buf = io.BytesIO()
            image.convert('RGB').save(buf,'JPEG')
            photo = buf.getvalue()
        except Exception:
            abort(422,'Проверь изображение')
    change = ''
    if old and (start,values[2]) != (old['start'],old['place']):
        change = f"Было {old['start'].replace('T',' ')} · {old['place']}"
        g.db.execute('delete from codes where item=?',(key,))
    cursor = g.db.execute("""insert into items(id,kind,title,body,place,start,capacity,updated,change,contact,photo)
        values(?,?,?,?,?,?,?,?,?,?,?) on conflict(id) do update set title=excluded.title,body=excluded.body,
        place=excluded.place,start=excluded.start,capacity=excluded.capacity,updated=excluded.updated,
        change=excluded.change,contact=excluded.contact,photo=excluded.photo""",
        (key or None,kind,*values,start,capacity,now().isoformat(),change,contact,photo))
    if kind=='Курс':
        key = key or cursor.lastrowid
        mode=f.get('format','')
        club=int(f.get('club') or 0) or None
        ends=f.get('ends','')
        repeat=f.get('repeat','weekly')
        finish=f.get('finish','')
        if mode not in ('Семестровый','Интенсив') or repeat not in ('weekly','daily','csv'):
            abort(422,'Выбери формат и расписание курса')
        if mode=='Семестровый' and not club:
            abort(422,'Выбери клуб для семестрового курса')
        if club and get_item(club)['kind']!='Клуб':
            abort(422,'Выбери клуб из списка')
        if not ends or date.fromisoformat(ends).isoformat()!=ends or ends<start[:10]:
            abort(422,'Дата окончания должна быть не раньше первого занятия')
        if repeat=='csv':
            if not g.db.execute('select 1 from courses where item=?',(key,)).fetchone():
                abort(422,'Сначала загрузи CSV в карточке курса')
        elif not re.fullmatch(r'([01]\d|2[0-3]):[0-5]\d',finish) or finish<=start[11:]:
            abort(422,'Укажи время окончания занятия после его начала')
        previous=g.db.execute('select ends,repeat,finish from terms where item=?',(key,)).fetchone()
        if old and not change and (not previous or tuple(previous)!=(ends,repeat,finish)):
            g.db.execute("update items set change='Изменились сроки или расписание курса' where id=?",(key,))
        g.db.execute('insert or replace into terms values(?,?,?,?,?,?)',(key,mode,club,ends,repeat,finish))
        g.db.execute('delete from codes where item=?',(key,))
    return jsonify(ok=True)


@app.get('/api/photo/<int:key>')
def photo(key):
    return send_file(io.BytesIO(get_item(key)['photo']),mimetype='image/jpeg')


@app.post('/api/admin/material/<int:key>')
def material(key):
    get_item(key)
    f = request.files['file']
    if Path(f.filename).suffix.lower() not in ('.pdf','.pptx','.docx','.txt','.zip'):
        abort(422,'Поддерживаются PDF, PPTX, DOCX, TXT и ZIP')
    opens = datetime.fromisoformat(request.form['opens']).strftime('%Y-%m-%dT%H:%M')
    g.db.execute('insert into files(item,title,opens,filename,data) values(?,?,?,?,?)',
                 (key,request.form['title'],opens,Path(f.filename).name,f.read()))
    return jsonify(ok=True)


@app.get('/api/file/<int:key>')
def download(key):
    f = g.db.execute("""select * from files where id=? and (? or (opens<=? and
        exists(select 1 from members m where m.item=files.item and m.id=?)))""",(key,g.admin,now().isoformat(),g.uid)).fetchone()
    if not f:
        abort(403)
    return send_file(io.BytesIO(f['data']),download_name=f['filename'],as_attachment=True,mimetype='application/octet-stream')


@app.post('/api/join/<int:key>')
def join(key):
    item = get_item(key)
    if item['kind']=='Ментор':
        abort(422)
    if request.form.get('cancel'):
        g.db.execute('delete from members where item=? and id=?',(key,g.uid))
    else:
        if item['kind']=='Курс' and g.db.execute('select 1 from terms where item=? and ends<?',(key,now().date().isoformat())).fetchone():
            abort(409,'Курс уже завершён')
        if item['kind'] in ('Встреча','Хакатон') and item['start'][:10]<now().date().isoformat():
            abort(409,'Событие завершилось')
        if item['kind']!='Клуб' and g.db.execute('select count(*) from members where item=?',(key,)).fetchone()[0]>=item['capacity']:
            abort(409,'Места закончились')
        try:
            g.db.execute('insert into members values(?,?)',(key,g.uid))
        except sqlite3.IntegrityError:
            abort(409,'Ты уже в списке')
    return jsonify(ok=True)


@app.post('/api/admin/qr/<int:key>')
def issue(key):
    item = get_item(key)
    day = now().date().isoformat()
    if item['kind']=='Курс':
        term=g.db.execute('select ends from terms where item=?',(key,)).fetchone()
        if term and not item['start'][:10]<=day<=term['ends']:
            abort(409,'QR доступен только в период курса')
    if item['kind']=='Ментор' or (item['kind']!='Курс' and item['start'][:10]!=day):
        abort(409,'Открой QR в день занятия')
    code = 'itam-'+secrets.token_urlsafe(24)
    g.db.execute('insert or replace into codes values(?,?,?,?)',(key,code,int(time.time())+300,day))
    buf = io.BytesIO()
    qrcode.make(code).save(buf,format='PNG')
    buf.seek(0)
    return send_file(buf,mimetype='image/png')


def attend(db, uid, code):
    row = db.execute('select * from codes where code=?',(code,)).fetchone()
    if not row or row['expires']<=time.time() or row['day']!=now().date().isoformat():
        raise ValueError('QR недействителен или устарел. Попроси новый у организатора.')
    if not db.execute('select 1 from members where item=? and id=?',(row['item'],uid)).fetchone():
        raise ValueError('Сначала запишись на занятие.')
    try:
        db.execute('insert into visits values(?,?,?)',(row['item'],uid,row['day']))
    except sqlite3.IntegrityError:
        raise ValueError('Сегодня ты уже отмечен.')


def decode(data):
    try:
        img = Image.open(io.BytesIO(data))
        result = zxingcpp.read_barcode(img.convert('RGB'),formats=zxingcpp.BarcodeFormat.QRCode)
        if result:
            return result.text
    except Exception:
        pass
    raise ValueError('Не удалось прочитать QR. Сделай фото ближе.')


@app.post('/api/check')
def check():
    code = decode(request.files['file'].read()) if request.files.get('file') else request.form.get('code','')
    attend(g.db,g.uid,code)
    return jsonify(ok=True)


if __name__=='__main__':
    from waitress import serve
    if not DEMO and not TOKEN:
        raise SystemExit('Нужен BOT_TOKEN в .env')
    setup()
    news.start()
    serve(app,host='127.0.0.1',port=53128 if DEMO else 8080)
