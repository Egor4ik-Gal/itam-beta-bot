"""Run the Telegram bot and its Mini App together on this computer."""
import json
import os
import re
import shutil
import subprocess
import threading
import time
from urllib.request import Request, urlopen

from waitress import create_server

import server as s
import news


def telegram(method, **fields):
    request = Request(f'https://api.telegram.org/bot{s.TOKEN}/{method}',
                      data=json.dumps(fields).encode(),headers={'Content-Type':'application/json'})
    with urlopen(request,timeout=40) as response:
        return json.load(response)['result']


def handle(message, url):
    if message.get('chat',{}).get('type')!='private':
        return
    uid = message['from']['id']
    if message.get('photo'):
        try:
            photo = telegram('getFile',file_id=message['photo'][-1]['file_id'])
            with urlopen(f"https://api.telegram.org/file/bot{s.TOKEN}/{photo['file_path']}",timeout=15) as response:
                code = s.decode(response.read(10*1024**2))
            db = s.connect()
            try:
                with db:
                    db.execute('begin immediate')
                    s.attend(db,uid,code)
            finally:
                db.close()
            text = 'Посещение отмечено ✓'
        except ValueError as err:
            text = str(err)
        except Exception:
            text = 'Не удалось обработать фото. Повтори или открой сканер в приложении.'
    else:
        text = f'Привет! Здесь расписание, курсы и события ITAM. Для отметки пришли фото QR с занятия. Твой Telegram ID — {uid}.'
    telegram('sendMessage',chat_id=uid,text=text,reply_markup={
        'inline_keyboard':[[{'text':'Открыть ITAM','web_app':{'url':url}}]]})


def run():
    if s.DEMO or not s.TOKEN or not s.TOKEN.split(':')[0].isdigit():
        raise SystemExit('Заполни BOT_TOKEN в .env. Демо нельзя публиковать.')
    s.setup()
    web = create_server(s.app,host='127.0.0.1',port=8080,max_request_body_size=17*1024**2)
    tunnel = None
    try:
        telegram('getMe')
        news.start()
        s.start_calendar_sync()
        threading.Thread(target=web.run,daemon=True).start()
        url = os.getenv('APP_URL','')
        if not url:
            exe = shutil.which('cloudflared') or s.ROOT/'.deps'/'cloudflared.exe'
            if not os.path.isfile(exe):
                raise SystemExit('Установи cloudflared или задай APP_URL в .env')
            tunnel = subprocess.Popen([exe,'tunnel','--url','http://127.0.0.1:8080'],
                stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,errors='replace')
            for line in tunnel.stdout:
                match = re.search(r'https://[a-z0-9-]+\.trycloudflare\.com',line)
                if match:
                    url = match.group()
                    break
            threading.Thread(target=lambda:list_drain(tunnel.stdout),daemon=True).start()
        if not url.startswith('https://'):
            raise SystemExit('Не удалось получить HTTPS-адрес')
        telegram('setChatMenuButton',menu_button={'type':'web_app','text':'ITAM','web_app':{'url':url}})
        print('Бот запущен. Открой /start в личном чате. Для остановки Ctrl+C.',flush=True)
        offset=0
        while True:
            if tunnel and tunnel.poll() is not None:
                raise SystemExit('Туннель остановился. Перезапусти бота.')
            try:
                for update in telegram('getUpdates',offset=offset,timeout=25,allowed_updates=['message']):
                    offset=update['update_id']+1
                    handle(update.get('message',{}),url)
            except Exception as err:
                print('Ошибка Telegram',type(err).__name__,getattr(err,'code',''),flush=True)
                time.sleep(4)
    except KeyboardInterrupt:
        pass
    except Exception as err:
        raise SystemExit(f'Проверь интернет и BOT_TOKEN. {type(err).__name__} {getattr(err,"code","")}') from None
    finally:
        if tunnel and tunnel.poll() is None:
            tunnel.terminate()
        web.close()


def list_drain(stream):
    for _ in stream:
        pass


if __name__=='__main__':
    run()
