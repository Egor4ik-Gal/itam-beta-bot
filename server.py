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
import threading
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import parse_qsl, urlencode, urlsplit
from urllib.request import build_opener, HTTPRedirectHandler

import qrcode
import zxingcpp
import news
from flask import Flask, abort, g, jsonify, request, send_file
from cryptography.fernet import Fernet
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
    CREATE TABLE IF NOT EXISTS moodle_limits(
        student INTEGER PRIMARY KEY REFERENCES students, retry_at INTEGER NOT NULL);
    CREATE TABLE IF NOT EXISTS moodle_feeds(
        student INTEGER PRIMARY KEY REFERENCES students, secret BLOB NOT NULL,
        events TEXT NOT NULL, synced TEXT NOT NULL, next_check INTEGER NOT NULL, failed INTEGER DEFAULT 0);
    CREATE TABLE IF NOT EXISTS groupset(name TEXT PRIMARY KEY,lessons TEXT);
    CREATE TABLE IF NOT EXISTS courses(item INTEGER PRIMARY KEY REFERENCES items,lessons TEXT);
    CREATE TABLE IF NOT EXISTS terms(item INTEGER PRIMARY KEY REFERENCES items,format TEXT,club INTEGER REFERENCES items,ends TEXT,repeat TEXT,finish TEXT);
    CREATE TABLE IF NOT EXISTS items(id INTEGER PRIMARY KEY,kind TEXT,title TEXT,body TEXT,place TEXT,start TEXT,capacity INTEGER,updated TEXT,change TEXT DEFAULT '',contact TEXT,photo BLOB,reward_text TEXT DEFAULT '',reward_type TEXT DEFAULT 'medal');
    CREATE TABLE IF NOT EXISTS members(item INTEGER REFERENCES items,id INTEGER REFERENCES students,PRIMARY KEY(item,id));
    CREATE TABLE IF NOT EXISTS files(id INTEGER PRIMARY KEY,item INTEGER REFERENCES items,title TEXT,opens TEXT,filename TEXT,data BLOB);
    CREATE TABLE IF NOT EXISTS codes(item INTEGER PRIMARY KEY REFERENCES items,code TEXT UNIQUE,expires INTEGER,day TEXT);
    CREATE TABLE IF NOT EXISTS visits(item INTEGER REFERENCES items,id INTEGER REFERENCES students,day TEXT,PRIMARY KEY(item,id,day));
    CREATE TABLE IF NOT EXISTS profiles(id INTEGER PRIMARY KEY REFERENCES students,about TEXT DEFAULT '',interests TEXT DEFAULT '',contact TEXT DEFAULT '',public INTEGER DEFAULT 0,settings TEXT DEFAULT '{}',xp INTEGER DEFAULT 0);
    CREATE TABLE IF NOT EXISTS achievements(id INTEGER PRIMARY KEY,student INTEGER REFERENCES students,item INTEGER REFERENCES items,anonymous INTEGER DEFAULT 0,kind TEXT,title TEXT,description TEXT,status TEXT DEFAULT 'pending',filename TEXT,data BLOB,created TEXT,reviewed TEXT);
    CREATE TABLE IF NOT EXISTS rewards(student INTEGER REFERENCES students,reward TEXT,PRIMARY KEY(student,reward));
    CREATE TABLE IF NOT EXISTS feedback(id INTEGER PRIMARY KEY,student INTEGER REFERENCES students,item INTEGER REFERENCES items,anonymous INTEGER DEFAULT 0,kind TEXT,message TEXT,created TEXT);
    CREATE TABLE IF NOT EXISTS disputes(id INTEGER PRIMARY KEY,student INTEGER REFERENCES students,item INTEGER REFERENCES items,day TEXT,reason TEXT,status TEXT DEFAULT 'pending',created TEXT,reviewed TEXT);
    """)
    migrations = {
        'students': {'deadlines': "TEXT DEFAULT '[]'"},
        'items': {'reward_text': "TEXT DEFAULT ''", 'reward_type': "TEXT DEFAULT 'medal'"},
        'profiles': {'contact': "TEXT DEFAULT ''"},
        'achievements': {'item': 'INTEGER REFERENCES items', 'anonymous': 'INTEGER DEFAULT 0'},
        'feedback': {'item': 'INTEGER REFERENCES items', 'anonymous': 'INTEGER DEFAULT 0'},
    }
    for table, columns in migrations.items():
        existing = {row[1] for row in db.execute(f'pragma table_info({table})')}
        for column, definition in columns.items():
            if column not in existing:
                db.execute(f'alter table {table} add column {column} {definition}')
    if DEMO and not db.execute('select 1 from items').fetchone():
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
        seed_demo(db)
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
    for title in ('ACM MISIS', 'GameDev MISIS'):
        db.execute("""insert into items(kind,title,body,place,start,capacity,updated,contact)
            select 'Клуб',?,'Студенческое сообщество: проекты, практика и командная работа.','Студенческий клуб','',0,?,''
            where not exists(select 1 from items where kind='Клуб' and title=?)""",
            (title,now().isoformat(),title))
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
        for uid, name, group, about, interests in [
            (101,'Лера','ИКН-01 · демо','Собираю интерфейсы и ищу команду на хакатон.','Frontend, React, дизайн'),
            (102,'Тимур','ИНМ-01 · демо','Люблю алгоритмы и помогаю готовиться к контестам.','C++, алгоритмы, олимпиады'),
            (103,'Ника','ЭУП-01 · демо','Исследую данные и продуктовые гипотезы.','SQL, аналитика, продукт')]:
            db.execute('insert or ignore into students(id,name,grp) values(?,?,?)',(uid,name,group))
            db.execute('insert or ignore into profiles(id,about,interests,contact,public) values(?,?,?,"lera_demo",1)',(uid,about,interests))
    sync_approved_rewards(db)
    db.close()


def seed_demo(db):
    template = (ROOT / 'itam-mini-app/schedule.csv').read_text('utf-8-sig')
    schedules = {
        'ИКН-01 · демо': """верхняя;Пн;09:00;10:35;Математический анализ;Б-201
нижняя;Пн;10:50;12:25;Линейная алгебра;Г-112
обе;Пн;12:40;14:15;Алгоритмы и структуры данных;Л-302
обе;Вт;10:50;12:25;Базы данных;Б-310
обе;Ср;14:30;16:05;Программирование;Л-301
обе;Чт;09:00;10:35;Дискретная математика;Г-208
обе;Пт;12:40;14:15;Компьютерные сети;Л-202""",
        'ИНМ-01 · демо': """обе;Пн;14:30;16:05;Физика материалов;Г-312
обе;Вт;09:00;10:35;Инженерная графика;Б-205
верхняя;Вт;10:50;12:25;Лабораторная по химии;Л-110
нижняя;Вт;12:40;14:15;Кристаллография;Г-104
обе;Ср;10:50;12:25;Теоретическая механика;Б-201
обе;Чт;16:20;17:55;Материаловедение;Л-215
обе;Пт;09:00;10:35;Метрология;Г-310"""
    }
    for n, (group, rows) in enumerate(schedules.items(), 1):
        old = json.dumps(parse_csv(template.replace('Б-204', f'Б-20{n}')))
        lessons = json.dumps(parse_csv(template.splitlines()[0]+'\n'+rows))
        db.execute("""insert into groupset values(?,?) on conflict(name)
            do update set lessons=excluded.lessons where groupset.lessons=?""", (group, lessons, old))
    db.execute("insert or ignore into students(id,name) values(104,'Мария Волкова')")
    db.execute("""insert or ignore into profiles(id,about,interests,public)
        values(104,'Преподаватель программирования. Веду практикумы и запускаю курсы ITAM.','Python, C++, алгоритмы',1)""")
    for kind, title, body, place, offset, hour in [
        ('Встреча','Разбор портфолио','Принеси макет в Figma. Вместе улучшим один экран.','Коворкинг Г',0,'19:00'),
        ('Встреча','Python и пицца','За вечер соберём бота для студенческого чата. Нужен ноутбук.','Б-204',1,'18:30'),
        ('Хакатон','Campus Jam','Соберите команду из 2–4 человек и придумайте сервис для кампуса.','Точка кипения',3,'11:00'),
        ('Встреча','Вечер настолок','Знакомимся с клубами за партиями в настольные игры.','Холл Б',5,'17:00')
    ]:
        start = (now().date()+timedelta(days=offset)).isoformat()+'T'+hour
        db.execute("""insert into items(kind,title,body,place,start,capacity,updated)
            select ?,?,?,?,?,25,? where not exists
            (select 1 from items where kind=? and title=? and start>=?)""",
            (kind,title,body,place,start,now().isoformat(),kind,title,now().date().isoformat()))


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
        g.admin = request.headers.get('X-Demo-Role') == 'teacher'
        g.uid, name = (104,'Мария Волкова') if g.admin else (1,'Студент МИСИС')
    else:
        g.uid, name = identity(request.headers.get('X-Telegram-Init-Data',''))
        g.admin = str(g.uid) in ADMINS
    if request.path.startswith('/api/admin/') and not g.admin:
        abort(403)
    g.db = connect()
    g.db.execute('begin immediate')
    g.db.execute('insert into students(id,name) values(?,?) on conflict(id) do update set name=excluded.name',(g.uid,name))
    if DEMO and not g.admin:
        g.db.execute("update students set grp='ИКН-01 · демо' where id=1 and custom is null and (grp is null or grp not in (select name from groupset))")
    g.db.execute('insert or ignore into profiles(id) values(?)',(g.uid,))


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
    feed = g.db.execute('select events,synced,failed from moodle_feeds where student=?',(g.uid,)).fetchone()
    limit = g.db.execute('select retry_at from moodle_limits where student=?',(g.uid,)).fetchone()
    me['refreshWait'] = max(0,limit[0]-int(time.time())) if limit else 0
    me['feed'] = dict(events=json.loads(feed['events']),synced=feed['synced'],failed=bool(feed['failed'])) if feed else None
    me['deadlines'] = json.loads(me['deadlines'])
    me['calendar'] = json.loads(me['calendar'])
    items = [dict(r) for r in g.db.execute("""select id,kind,title,body,place,start,capacity,updated,change,contact,reward_text,reward_type,photo is not null as photo,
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
    profile = dict(g.db.execute('select about,interests,contact,public,settings,xp from profiles where id=?',(g.uid,)).fetchone())
    profile['settings'] = clean_settings(profile['settings'])
    profile['public'] = bool(profile['public'])
    me.update(profile)
    me['level'] = me['xp'] // 100 + 1
    achievements = [dict(r) for r in g.db.execute("""select a.id,a.student,a.item,s.name,a.kind,a.title,a.description,a.status,a.filename,a.created
        from achievements a join students s on s.id=a.student where a.student=? or ? order by a.id desc""",(g.uid,g.admin))]
    disputes = [dict(r) for r in g.db.execute("""select d.id,d.student,s.name,i.title,d.day,d.reason,d.status,d.created
        from disputes d join students s on s.id=d.student join items i on i.id=d.item where d.student=? or ? order by d.id desc""",(g.uid,g.admin))]
    people = [dict(r) for r in g.db.execute("""select s.id,s.name,s.grp,p.about,p.interests,p.contact,p.xp
        from profiles p join students s on s.id=p.id where p.public=1 order by s.name""")]
    rewards = [r[0] for r in g.db.execute('select reward from rewards where student=?',(g.uid,))]
    feedback = [dict(r) for r in g.db.execute("""select f.id,case when f.anonymous=1 then 'Анонимный участник' else s.name end as name,i.title as item_title,f.kind,f.message,f.created from feedback f join students s on s.id=f.student left join items i on i.id=f.item order by f.id desc""")] if g.admin else []
    return jsonify(me=me,groups=groups,items=items,lessons=lessons,admin=g.admin,demo=DEMO,today=now().date().isoformat(),
                   achievements=achievements,disputes=disputes,people=people,rewards=rewards,feedback=feedback)


DEFAULT_SETTINGS = {'navOrder':['today','events','opportunities','profile'],'hidden':[],'theme':'dark','font':'standard',
                    'accent':'#A398FF','wallpaper':'grid','banner':'default','medal':''}


def clean_settings(raw):
    try:
        value = json.loads(raw) if isinstance(raw,str) else raw
        if not isinstance(value,dict):
            raise ValueError
        result = dict(DEFAULT_SETTINGS)
        order = value.get('navOrder',[])
        result['navOrder'] = [x for x in order if x in DEFAULT_SETTINGS['navOrder']]
        result['navOrder'] += [x for x in DEFAULT_SETTINGS['navOrder'] if x not in result['navOrder']]
        result['hidden'] = [x for x in value.get('hidden',[]) if x in ('today','events','opportunities','mentors','people','Курс','Хакатон','Встреча')]
        if len([x for x in result['navOrder'] if x not in result['hidden']]) < 1:
            result['hidden'] = []
        if value.get('theme') in ('dark','light'):
            result['theme'] = value['theme']
        if value.get('font') in ('standard','pixel'):
            result['font'] = value['font']
        if re.fullmatch(r'#[0-9A-Fa-f]{6}',str(value.get('accent',''))):
            result['accent'] = value['accent'].upper()
        earned = lambda name: bool(re.fullmatch(r'achievement:[1-9]\d*',str(value.get(name,''))))
        if value.get('wallpaper') in ('grid','plain','dots','champion') or earned('wallpaper'):
            result['wallpaper'] = value['wallpaper']
        if value.get('banner') in ('default','hackathon-gold') or earned('banner'):
            result['banner'] = value['banner']
        if value.get('medal') == '' or earned('medal'):
            result['medal'] = value['medal']
        return result
    except (TypeError,ValueError,json.JSONDecodeError):
        return dict(DEFAULT_SETTINGS)


def achievement_reward_types(db, item_id):
    if not item_id:
        return ('medal','wallpaper','banner')
    row = db.execute("select reward_type from items where id=? and kind='Хакатон'",(item_id,)).fetchone()
    return (row[0],) if row else ()


def sync_approved_rewards(db):
    """Добавляет персональные награды победам, одобренным до их появления."""
    latest = {}
    rows = db.execute("""select a.id,a.student,a.item,i.reward_type from achievements a
        left join items i on i.id=a.item where a.kind='hackathon_win' and a.status='approved' order by a.id""").fetchall()
    for row in rows:
        key = row['id']
        types = (row['reward_type'],) if row['item'] else ('medal','wallpaper','banner')
        if 'medal' in types:
            latest[row['student']] = key
        rewards = ['badge:achievement','badge:hackathon-winner','wallpaper:champion','banner:hackathon-gold']
        rewards += [f'{kind}:achievement:{key}' for kind in types]
        for reward in rewards:
            db.execute('insert or ignore into rewards values(?,?)',(row['student'],reward))
    for student, key in latest.items():
        current = db.execute('select settings from profiles where id=?',(student,)).fetchone()
        if current:
            settings = clean_settings(current[0])
            if not settings['medal']:
                settings['medal'] = f'achievement:{key}'
                db.execute('update profiles set settings=? where id=?',(json.dumps(settings),student))


@app.post('/api/profile')
def save_profile():
    about = request.form.get('about','').strip()
    interests = request.form.get('interests','').strip()
    contact = request.form.get('contact','').strip().lstrip('@')
    if len(about)>1000 or len(interests)>500:
        abort(422,'Сократи описание до 1000 и интересы до 500 символов')
    if contact and not re.fullmatch(r'[A-Za-z0-9_]{5,32}',contact):
        abort(422,'Проверь имя пользователя Telegram')
    current = g.db.execute('select settings from profiles where id=?',(g.uid,)).fetchone()[0]
    if 'settings' in request.form:
        settings = clean_settings(request.form['settings'])
        owned = {r[0] for r in g.db.execute('select reward from rewards where student=?',(g.uid,))}
        basic = {'wallpaper':{'grid','plain','dots'},'banner':{'default'},'medal':{''}}
        for cosmetic in ('wallpaper','banner','medal'):
            choice = settings[cosmetic]
            if choice not in basic[cosmetic] and f'{cosmetic}:{choice}' not in owned:
                abort(403,'Это оформление ещё не открыто')
    else:
        settings = clean_settings(current)
    g.db.execute('update profiles set about=?,interests=?,contact=?,public=?,settings=? where id=?',
                 (about,interests,contact,int(request.form.get('public')=='1'),json.dumps(settings),g.uid))
    return jsonify(ok=True)


@app.post('/api/achievements')
def achievement():
    kind = request.form.get('kind','other')
    title = request.form.get('title','').strip()
    description = request.form.get('description','').strip()
    if kind not in ('hackathon_win','transfer','other') or not title or len(title)>200 or len(description)>2000:
        abort(422,'Проверь тип, название и описание достижения')
    upload = request.files.get('file')
    if not upload or not upload.filename:
        abort(422,'Приложи подтверждающий файл')
    if Path(upload.filename).suffix.lower() not in ('.pdf','.png','.jpg','.jpeg','.zip'):
        abort(422,'Поддерживаются PDF, PNG, JPG и ZIP')
    data = upload.read(5*1024**2+1)
    if len(data)>5*1024**2:
        abort(422,'Файл должен быть до 5 МБ')
    item_id = int(request.form.get('item') or 0) or None
    if item_id:
        item = get_item(item_id)
        if kind!='hackathon_win' or item['kind']!='Хакатон':
            abort(422,'Достижение можно связать только с хакатоном')
    key = g.db.execute('insert into achievements(student,item,kind,title,description,filename,data,created) values(?,?,?,?,?,?,?,?)',
        (g.uid,item_id,kind,title,description,Path(upload.filename).name,data,now().isoformat())).lastrowid
    return jsonify(ok=True,id=key)


@app.get('/api/achievement-file/<int:key>')
def achievement_file(key):
    row = g.db.execute('select * from achievements where id=? and (student=? or ?)',(key,g.uid,g.admin)).fetchone()
    if not row:
        abort(404)
    return send_file(io.BytesIO(row['data']),download_name=row['filename'],as_attachment=True,mimetype='application/octet-stream')


@app.get('/api/reward-image/<int:key>')
def reward_image(key):
    row = g.db.execute("""select a.filename,a.data,i.photo from achievements a left join items i on i.id=a.item
        where a.id=? and a.status='approved' and (a.student=? or ?)""",(key,g.uid,g.admin)).fetchone()
    if not row:
        abort(404)
    data = row['photo']
    if not data and Path(row['filename']).suffix.lower() in ('.png','.jpg','.jpeg'):
        data = row['data']
    if not data:
        abort(404)
    mimetype = 'image/png' if data.startswith(b'\x89PNG') else 'image/jpeg'
    return send_file(io.BytesIO(data),mimetype=mimetype)


@app.post('/api/admin/review-achievement/<int:key>')
def review_achievement(key):
    status = request.form.get('status')
    if status not in ('approved','rejected'):
        abort(422)
    row = g.db.execute('select * from achievements where id=?',(key,)).fetchone()
    if not row or row['status']!='pending':
        abort(409,'Заявка уже рассмотрена')
    g.db.execute('update achievements set status=?,reviewed=? where id=?',(status,now().isoformat(),key))
    if status=='approved':
        winner = row['kind']=='hackathon_win'
        g.db.execute('update profiles set xp=xp+? where id=?',(100 if winner else 50,row['student']))
        rewards = ['badge:achievement']
        types = achievement_reward_types(g.db,row['item']) if winner else ()
        if winner:
            rewards += ['badge:hackathon-winner','wallpaper:champion','banner:hackathon-gold']
            rewards += [f'{kind}:achievement:{key}' for kind in types]
        for reward in rewards:
            g.db.execute('insert or ignore into rewards values(?,?)',(row['student'],reward))
        if winner and 'medal' in types:
            current = g.db.execute('select settings from profiles where id=?',(row['student'],)).fetchone()[0]
            settings = clean_settings(current)
            if not settings['medal']:
                settings['medal'] = f'achievement:{key}'
                g.db.execute('update profiles set settings=? where id=?',(json.dumps(settings),row['student']))
    return jsonify(ok=True)


@app.post('/api/feedback')
def feedback():
    kind = request.form.get('kind')
    message = request.form.get('message','').strip()
    item_id = int(request.form.get('item') or 0) or None
    anonymous = int(request.form.get('anonymous') == '1')
    if kind not in ('idea','bug','question') or not 3<=len(message)<=4000:
        abort(422,'Напиши сообщение от 3 до 4000 символов')
    g.db.execute('insert into feedback(student,item,anonymous,kind,message,created) values(?,?,?,?,?,?)',(g.uid,item_id,anonymous,kind,message,now().isoformat()))
    return jsonify(ok=True)


@app.post('/api/disputes')
def dispute():
    key = int(request.form.get('item') or 0)
    get_item(key)
    day = request.form.get('day','')
    reason = request.form.get('reason','').strip()
    try:
        day = date.fromisoformat(day).isoformat()
    except ValueError:
        abort(422,'Укажи корректную дату посещения')
    if not 5<=len(reason)<=2000:
        abort(422,'Опиши проблему подробнее: от 5 до 2000 символов')
    key = g.db.execute('insert into disputes(student,item,day,reason,created) values(?,?,?,?,?)',
                       (g.uid,key,day,reason,now().isoformat())).lastrowid
    return jsonify(ok=True,id=key)


@app.post('/api/admin/review-dispute/<int:key>')
def review_dispute(key):
    status = request.form.get('status')
    if status not in ('approved','rejected'):
        abort(422)
    row = g.db.execute('select * from disputes where id=?',(key,)).fetchone()
    if not row or row['status']!='pending':
        abort(409,'Обращение уже рассмотрено')
    g.db.execute('update disputes set status=?,reviewed=? where id=?',(status,now().isoformat(),key))
    if status=='approved':
        g.db.execute('insert or ignore into visits values(?,?,?)',(row['item'],row['student'],row['day']))
    return jsonify(ok=True)


@app.post('/api/mentor-match')
def mentor_match():
    query = request.form.get('query','').strip().lower()
    if not 3<=len(query)<=1000:
        abort(422,'Опиши запрос хотя бы в трёх символах')
    stop = {'или','для','как','что','это','мне','мой','моя','свой','хочу','нужен','нужна','помочь','разобраться','подобрать'}
    words = {w for w in re.findall(r'[a-zA-Zа-яА-ЯёЁ+#]{3,}',query) if w not in stop}
    scored = []
    for row in g.db.execute("select id,title,body,place from items where kind='Ментор'"):
        text = ' '.join((row['title'],row['body'],row['place'])).lower()
        hits = sorted(w for w in words if w in text)
        if hits:
            scored.append((len(hits),dict(row),hits))
    scored.sort(key=lambda x:(-x[0],x[1]['title']))
    return jsonify(matches=[{**item,'reason':'Совпадение: '+', '.join(hits)} for _,item,hits in scored[:3]])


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


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def moodle_deadlines(token):
    start = int(time.time())
    end = start + 90 * 86400
    data = urlencode(dict(wstoken=token, moodlewsrestformat='json',
        wsfunction='core_calendar_get_action_events_by_timesort',
        timesortfrom=start, timesortto=end, limitnum=200)).encode()
    try:
        with build_opener(NoRedirect()).open('https://newlms.misis.ru/webservice/rest/server.php',
                                             data=data, timeout=8) as response:
            result = json.loads(response.read(4000000))
        if result.get('exception') or result.get('warnings'):
            abort(422,'Moodle отклонил запрос. Проверь токен и разрешения веб-сервиса или загрузи .ics.')
        entries = []
        for event in result['events']:
            if (event.get('modulename'),event.get('eventtype')) not in {('assign','due'),('quiz','close')}:
                continue
            ts = int(event['timesort'])
            if start <= ts <= end:
                course = (event.get('course') or {}).get('fullname')
                title = ' · '.join(filter(None,[course,event['name']]))
                entries.append([datetime.fromtimestamp(ts,MSK).isoformat()[:16],title])
        return sorted(entries)
    except (OSError, ValueError, TypeError, KeyError, AttributeError):
        abort(502,'Не удалось получить календарь Moodle. Попробуй позже или загрузи .ics.')


@app.post('/api/moodle')
def moodle():
    if request.form.get('clear') == '1':
        entries = []
    else:
        token = request.form.get('token','').strip()
        if not re.fullmatch('[a-zA-Z0-9]{32}', token):
            abort(422,'Нужен личный токен веб-сервиса Moodle из 32 символов.')
        g.db.commit()  # Release the SQLite write lock during the network request.
        entries = moodle_deadlines(token)
    g.db.execute('update students set deadlines=? where id=?',(json.dumps(entries),g.uid))
    return jsonify(ok=True,count=len(entries))


def parse_calendar(data):
    if len(data)>1000000:
        raise ValueError
    calendar = Calendar.from_ical(data)
    if calendar.name != 'VCALENDAR':
        raise ValueError
    entries = set()
    for event in calendar.walk('VEVENT'):
        if event.get('STATUS') == 'CANCELLED':
            continue
        dt = event.decoded('DTSTART')
        if isinstance(dt,datetime) and dt.tzinfo:
            dt = dt.astimezone(MSK)
        title = str(event['SUMMARY'])
        if 'CATEGORIES' in event:
            title = str(event['CATEGORIES'].cats[0])+' · '+title
        if 'DTEND' in event:
            end = event.decoded('DTEND')
            if isinstance(end,datetime) and end.tzinfo:
                end = end.astimezone(MSK)
            if isinstance(end,datetime) and end != dt:
                title += end.strftime(' · до %d.%m %H:%M')
        entries.add((dt.isoformat()[:16],title))
    return sorted(entries)


@app.post('/api/calendar')
def calendar():
    entries = []
    if 'file' in request.files:
        try:
            entries = parse_calendar(request.files['file'].read(1000001))
            if not entries:
                raise ValueError
        except Exception:
            abort(422,'Нужен календарь .ics с событиями до 1 МБ')
    g.db.execute('update students set calendar=? where id=?',(json.dumps(entries),g.uid))
    return jsonify(ok=True)


def feed_cipher():
    path = DB.with_suffix('.moodle.key')
    if not path.exists():
        try:
            with path.open('xb') as key:
                key.write(Fernet.generate_key())
        except FileExistsError:
            pass
    return Fernet(path.read_bytes())


def validate_feed(url):
    parts = urlsplit(url)
    params = dict(parse_qsl(parts.query))
    if (len(url)>4096 or parts.scheme!='https' or parts.netloc!='newlms.misis.ru'
            or parts.path!='/calendar/export_execute.php' or parts.fragment
            or not params.get('authtoken') or not (params.get('userid') or params.get('username'))):
        raise ValueError



def fetch_calendar(url):
    validate_feed(url)
    with build_opener(NoRedirect()).open(url,timeout=10) as response:
        return parse_calendar(response.read(1000001))


def next_calendar_sync():
    current = now().replace(tzinfo=MSK)
    morning = current.replace(hour=6,minute=0,second=0)
    if morning <= current:
        morning += timedelta(days=1)
    return int(morning.timestamp())


def refresh_feed(db, uid, secret):
    # The secret also identifies the subscription in case it changes during the request.
    try:
        url = feed_cipher().decrypt(secret).decode()
        entries = fetch_calendar(url)
    except Exception:
        # Network exceptions can contain the private URL. Never log or return them.
        db.execute('update moodle_feeds set failed=1,next_check=? where student=? and secret=?',
                   (next_calendar_sync(),uid,secret))
        return None
    changed = db.execute("""update moodle_feeds set events=?,synced=?,failed=0,next_check=?
                            where student=? and secret=?""",
                         (json.dumps(entries),now().isoformat(),next_calendar_sync(),uid,secret))
    return len(entries) if changed.rowcount else None


def sync_due_feeds():
    db = connect()
    try:
        for row in db.execute('select student,secret from moodle_feeds where next_check<=?',
                              (int(time.time()),)).fetchall():
            refresh_feed(db,row['student'],row['secret'])
    finally:
        db.close()


def start_calendar_sync():
    def worker():
        while True:
            try:
                sync_due_feeds()
            except sqlite3.Error:
                app.logger.warning('Не удалось обновить календари в базе данных')
            time.sleep(60-time.time()%60)
    threading.Thread(target=worker,daemon=True,name='moodle-calendar').start()


@app.post('/api/calendar/feed')
def calendar_feed():
    action = request.form.get('action')
    if action=='disconnect':
        g.db.execute('delete from moodle_feeds where student=?',(g.uid,))
        return jsonify(ok=True)
    if action=='refresh':
        feed = g.db.execute('select secret from moodle_feeds where student=?',(g.uid,)).fetchone()
        if not feed:
            abort(404,'Подключи календарь заново.')
    elif action=='connect':
        url = request.form.get('url','').strip()
        try:
            validate_feed(url)
        except ValueError:
            abort(422,'Вставь персональный URL экспорта календаря с newlms.misis.ru.')
    else:
        abort(422,'Выбери действие с календарём.')

    # Reserve before network I/O, under the request's BEGIN IMMEDIATE lock.
    stamp = int(time.time())
    limit = g.db.execute('select retry_at from moodle_limits where student=?',(g.uid,)).fetchone()
    if limit and limit[0]>stamp:
        wait = limit[0]-stamp
        return jsonify(error=f'Повторить можно через {wait} сек.'),429,{'Retry-After':str(wait)}
    g.db.execute('insert or replace into moodle_limits values(?,?)',(g.uid,stamp+300))
    g.db.commit()
    if action=='refresh':
        count = refresh_feed(g.db,g.uid,feed['secret'])
        if count is None:
            abort(502,'Обновление не удалось. Сохранили прошлые события. Проверь ссылку в Moodle.')
    else:
        try:
            events = fetch_calendar(url)
        except Exception:
            abort(422,'Не удалось прочитать календарь до 1 МБ. Проверь ссылку и доступность Moodle.')
        secret = feed_cipher().encrypt(url.encode())
        g.db.execute("""insert or replace into moodle_feeds(student,secret,events,synced,next_check)
                        values(?,?,?,?,?)""",(g.uid,secret,json.dumps(events),now().isoformat(),next_calendar_sync()))
        count = len(events)
    return jsonify(ok=True,count=count)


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
    reward_text = f.get('reward_text','').strip() if kind=='Хакатон' else ''
    reward_type = f.get('reward_type','medal') if kind=='Хакатон' else 'medal'
    if len(reward_text)>200:
        abort(422,'Подпись награды должна быть до 200 символов')
    if reward_type not in ('medal','wallpaper','banner'):
        abort(422,'Выбери один тип награды: медаль, обои или баннер')
    photo = old['photo'] if old else None
    if request.files.get('photo'):
        try:
            image = Image.open(request.files['photo'])
            image.thumbnail((1920,1920))
            buf = io.BytesIO()
            if image.mode in ('RGBA','LA') or 'transparency' in image.info:
                image.convert('RGBA').save(buf,'PNG')
            else:
                image.convert('RGB').save(buf,'JPEG')
            photo = buf.getvalue()
        except Exception:
            abort(422,'Проверь изображение')
    change = ''
    if old and (start,values[2]) != (old['start'],old['place']):
        change = f"Было {old['start'].replace('T',' ')} · {old['place']}"
        g.db.execute('delete from codes where item=?',(key,))
    cursor = g.db.execute("""insert into items(id,kind,title,body,place,start,capacity,updated,change,contact,photo,reward_text,reward_type)
        values(?,?,?,?,?,?,?,?,?,?,?,?,?) on conflict(id) do update set title=excluded.title,body=excluded.body,
        place=excluded.place,start=excluded.start,capacity=excluded.capacity,updated=excluded.updated,
        change=excluded.change,contact=excluded.contact,photo=excluded.photo,reward_text=excluded.reward_text,reward_type=excluded.reward_type""",
        (key or None,kind,*values,start,capacity,now().isoformat(),change,contact,photo,reward_text,reward_type))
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
    data = get_item(key)['photo']
    if not data:
        abort(404)
    return send_file(io.BytesIO(data),mimetype='image/png' if data.startswith(b'\x89PNG') else 'image/jpeg')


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
        term=g.db.execute('select ends,repeat from terms where item=?',(key,)).fetchone()
        if term and not item['start'][:10]<=day<=term['ends']:
            abort(409,'QR доступен только в период курса')
        if term:
            current = date.fromisoformat(day)
            if term['repeat']=='weekly':
                lesson_day = current.weekday()==datetime.fromisoformat(item['start']).weekday()
            elif term['repeat']=='csv':
                timetable = g.db.execute('select lessons from courses where item=?',(key,)).fetchone()
                lessons = json.loads(timetable[0]) if timetable else []
                week = 'нижняя' if ((current-date(2026,8,31)).days//7)%2 else 'верхняя'
                weekday = 'Пн Вт Ср Чт Пт Сб Вс'.split()[current.weekday()]
                lesson_day = any(row[0] in (week,'обе') and row[1]==weekday for row in lessons)
            else:
                lesson_day = True
            if not lesson_day:
                abort(409,'Сегодня нет занятия по расписанию курса')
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
    start_calendar_sync()
    serve(app,host='127.0.0.1',port=53128 if DEMO else 8080)
