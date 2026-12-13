"""Read the public Telegram preview. Never import executable markup from posts."""
import json
import logging
import os
import re
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache
from datetime import datetime, timedelta, timezone
from html.parser import HTMLParser
from pathlib import Path
from urllib.request import urlopen

CACHE = Path(__file__).parent / 'itam-mini-app' / 'news.json'
CLUBS = {
    'aiknowledgeclub': ('AI Knowledge', 'Машинное обучение, нейросети и разборы технологий ИИ.'),
    'hack_misis': ('Hack Club MISIS', 'Хакатоны, команды и встречи участников.'),
    'robolabmisis': ('Robolab MISIS', 'Робототехника, инженерные проекты и соревнования.'),
    'misisctf': ('MISIS CTF', 'Соревнования CTF и сообщество по информационной безопасности.'),
    'designatmisisnow': ('Design at MISIS', 'Дизайн, встречи и проекты сообщества дизайнеров МИСИС.'),
}
CHANNELS = ('itatmisis', *CLUBS)
MSK = timezone(timedelta(hours=3))
DAY = 24 * 60 * 60


class ChannelParser(HTMLParser):
    def __init__(self, channel):
        super().__init__()
        self.channel = channel
        self.posts = []
        self.post = None
        self.in_text = False

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        classes = (attrs.get('class') or '').split()
        key = attrs.get('data-post') or ''
        if re.fullmatch(re.escape(self.channel)+r'/[0-9]+', key):
            self.post = dict(id=int(key.split('/')[1]), channel=self.channel, text='', photo='', date='')
            self.posts.append(self.post)
            self.in_text = False
        if not self.post:
            return
        if 'tgme_widget_message_photo_wrap' in classes and not self.post['photo']:
            photo = re.search(r"https://cdn[0-9]+\.telesco\.pe/file/[\w.=-]+", attrs.get('style',''))
            if photo:
                self.post['photo'] = photo.group()
        if tag == 'time' and attrs.get('datetime'):
            self.post['date'] = datetime.fromisoformat(attrs['datetime']).astimezone(MSK).isoformat()[:16]
        if 'tgme_widget_message_text' in classes:
            self.in_text = True
        if self.in_text and tag == 'br':
            self.post['text'] += '\n'

    def handle_endtag(self, tag):
        if tag == 'div':
            self.in_text = False

    def handle_data(self, data):
        if self.in_text:
            self.post['text'] += data


def parse(html, channel='itatmisis'):
    parser = ChannelParser(channel)
    parser.feed(html)
    posts = {}
    for post in parser.posts:
        body = post['text'].strip()
        if not body or not post['date']:
            continue
        post['text'] = body
        title = next((line.strip() for line in body.splitlines() if re.search(r'\w',line)), 'ITAM')
        post['title'] = title if len(title)<=110 else title[:110].rsplit(' ',1)[0]+'…'
        tags = re.findall(r'(?<!\w)#(\w{2,36})',body)
        for label,pattern in [('Хакатоны','хакатон|hackathon'),('Курсы',r'\bкурс[ауеыовмх]*\b'),
                              ('Карьера','стажиров|ваканси|карьер'),('Менторы','ментор'),
                              ('Встречи','встреч|митап|лекци|воркшоп'),('Соревнования','турнир|соревнован|олимпиад'),
                              ('Регистрация','регистр')]:
            if re.search(pattern,body,re.I):
                tags.append(label)
        post['tags'] = list(dict.fromkeys(tags))[:4] or ['ITAM']
        posts[post['id']] = post
    return sorted(posts.values(),key=lambda p:p['id'],reverse=True)


def fingerprint(post):
    clean = re.sub(r'https?://\S+|[@#]\w+', ' ', post['text'].casefold())
    words = re.findall(r'\w+',clean)
    return words, set(zip(words,words[1:],words[2:],words[3:]))


def combine(posts):
    groups = []
    for p in sorted(posts,key=lambda p:p['date'],reverse=True):
        words, phrases = fingerprint(p)
        for original, previous, shingles in groups:
            if p['channel'] == original['channel']:
                continue
            same = words == previous and len(words)>=4
            if not same and min(len(phrases),len(shingles))>=16:
                overlap = len(phrases & shingles)
                digits = lambda text: [w for w in text if w.isdigit()]
                same = (overlap >= .85*min(len(phrases),len(shingles))
                        and overlap >= .65*max(len(phrases),len(shingles))
                        and digits(words)==digits(previous))
            if same:
                original['sources'].append(dict(channel=p['channel'],id=p['id']))
                if not original['photo']:
                    original['photo']=p['photo']
                break
        else:
            groups.append((dict(p,sources=[dict(channel=p['channel'],id=p['id'])]),words,phrases))
    return [group[0] for group in groups]


def fetch_channel(channel):
    try:
        with urlopen('https://t.me/s/'+channel,timeout=12) as response:
            return parse(response.read(2000000).decode('utf-8'),channel)
    except Exception as exc:
        logging.warning('Нет обновлений @%s (%s)',channel,type(exc).__name__)
        return []


def refresh(only=None):
    try:
        previous = json.loads(CACHE.read_text('utf-8'))['posts']
    except (FileNotFoundError, ValueError, KeyError):
        previous = []
    posts = []
    requested = [c for c in CHANNELS if only is None or c in only]
    with ThreadPoolExecutor(max_workers=5) as pool:
        fetched = dict(zip(requested,pool.map(fetch_channel,requested)))
        for channel in CHANNELS:
            entries = fetched.get(channel,[])
            if not entries:
                for old in previous:
                    for source in old.get('sources',[dict(channel='itatmisis',id=old['id'])]):
                        if source['channel']==channel:
                            entries.append(dict(old,**source))
            posts.extend(entries)
    if not posts:
        raise ValueError('Нет доступных публикаций')
    with tempfile.NamedTemporaryFile('w',encoding='utf-8',dir=CACHE.parent,delete=False) as file:
        json.dump(dict(posts=combine(posts),updated=datetime.now(MSK).isoformat()[:16]),file,ensure_ascii=False)
    try:
        os.replace(file.name,CACHE)
    finally:
        Path(file.name).unlink(missing_ok=True)
    return len(posts)


def next_delay():
    try:
        return min(DAY, max(0, CACHE.stat().st_mtime + DAY - time.time()))
    except FileNotFoundError:
        return 0


@lru_cache(maxsize=16)
def image_data(url):
    if not re.fullmatch(r'https://cdn[0-9]+\.telesco\.pe/file/[\w.=-]+', url):
        raise ValueError
    with urlopen(url, timeout=8) as response:
        data = response.read(3_000_001)
        if len(data)>3_000_000 or not data.startswith(b'\xff\xd8\xff'):
            raise ValueError
        return data


def start():
    def poll():
        time.sleep(next_delay())
        while True:
            try:
                refresh()
            except Exception as exc:
                logging.warning('Лента ITAM недоступна (%s), сохранена предыдущая версия', type(exc).__name__)
            time.sleep(DAY)
    threading.Thread(target=poll,daemon=True).start()


if __name__=='__main__':
    print(refresh())
