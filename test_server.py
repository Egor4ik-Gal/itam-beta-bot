import hashlib
import hmac
import io
import json
import tempfile
import time
import unittest
from pathlib import Path
from urllib.parse import urlencode
from unittest.mock import patch

import server as s
import bot


class Tests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        config = patch.multiple(s,DB=Path(tmp.name)/'test.sqlite',TOKEN='test',ADMINS=['8'],DEMO=True)
        config.start()
        self.addCleanup(config.stop)
        s.setup()
        s.DEMO=False
        self.client=s.app.test_client()
        self.admin=self.headers(8)
        self.student=self.headers(5)

    def headers(self,uid,age=0):
        fields={'user':json.dumps({'id':uid,'first_name':'Tester'}),'auth_date':str(int(time.time()-age))}
        data='\n'.join(f'{k}={v}' for k,v in sorted(fields.items()))
        secret=hmac.digest(b'WebAppData',b'test','sha256')
        fields['hash']=hmac.new(secret,data.encode(),hashlib.sha256).hexdigest()
        return {'X-Telegram-Init-Data':urlencode(fields)}

    def state(self):
        return self.client.get('/api/state',headers=self.student).json

    def test_demo_profiles_and_schedule(self):
        with patch.object(s,'DEMO',True):
            s.setup()
            headers={'X-ITAM':'1'}
            student=self.client.get('/api/state',headers=headers).json
            self.assertFalse(student['admin'])
            self.assertTrue(student['lessons'])
            self.assertEqual(sum(i['title']=='Campus Jam' for i in student['items']),1)
            self.client.post('/api/schedule',headers=headers,data={'group':'ИНМ-01 · демо'})
            self.assertNotEqual(student['lessons'],self.client.get('/api/state',headers=headers).json['lessons'])
            headers['X-Demo-Role']='teacher'
            teacher=self.client.get('/api/state',headers=headers).json
            self.assertTrue(teacher['admin'])
            self.assertNotEqual(student['me']['id'],teacher['me']['id'])
        self.assertFalse(self.client.get('/api/state',headers={**self.student,**headers}).json['admin'])

    def test_moodle_import(self):
        token='a'*32
        ts=int(time.time())+3600
        events=[dict(modulename=mod,eventtype=kind,name=name,timesort=ts,course={'fullname':'Python'})
                for mod,kind,name in [('assign','due','Лаба'),('quiz','close','КР'),('quiz','open','Старт')]]
        with patch.object(s,'build_opener') as opener:
            response=opener.return_value.open.return_value.__enter__.return_value
            response.read.return_value=json.dumps({'events':events}).encode()
            result=self.client.post('/api/moodle',headers=self.student,data={'token':token})
            self.assertEqual(result.json['count'],2)
            entries=self.state()['me']['deadlines']
            self.assertEqual(entries[0],[s.datetime.fromtimestamp(ts,s.MSK).isoformat()[:16],'Python · КР'])
            self.assertNotIn(token,json.dumps(self.state()))
            self.assertFalse(self.client.get('/api/state',headers=self.admin).json['me']['deadlines'])
            response.read.return_value=b'{"exception":"invalidtoken"}'
            self.assertEqual(self.client.post('/api/moodle',headers=self.student,data={'token':token}).status_code,422)
            self.assertEqual(self.state()['me']['deadlines'],entries)

    def test_permissions(self):
        for headers in ({},self.headers(1,90000),{'X-Telegram-Init-Data':'hash=bad'}):
            self.assertEqual(self.client.get('/api/state',headers=headers).status_code,401)
        self.assertEqual(self.client.post('/api/admin/qr/3',headers=self.student).status_code,403)
        self.assertNotIn('people',self.state()['items'][0])

    def test_visits(self):
        qr=self.client.post('/api/admin/qr/3',headers=self.admin)
        code=s.decode(qr.data)
        def check():
            return self.client.post('/api/check',headers=self.student,data={'code':code}).status_code
        self.assertEqual(check(),422)
        for expected in (200,409):
            self.assertEqual(self.client.post('/api/join/3',headers=self.student).status_code,expected)
        self.assertEqual(check(),200)
        self.assertEqual(check(),422)
        self.client.post('/api/join/3',headers=self.student,data={'cancel':'1'})
        item=next(i for i in self.state()['items'] if i['id']==3)
        self.assertFalse(item['joined'])
        self.assertTrue(item['visits'])

    def test_schedule(self):
        original=Path('itam-mini-app/schedule.csv').read_bytes()
        def upload(data):
            return self.client.post('/api/schedule',headers=self.student,data={'file':(io.BytesIO(data),'a.csv')}).status_code
        self.assertEqual(upload(original),200)
        self.assertEqual(upload(original.replace(b'204',b'400')),200)
        self.assertEqual(upload(b'invalid'),422)
        self.assertEqual(self.state()['lessons'][0][-1],'Б-400')
        self.client.post('/api/schedule',headers=self.student,data={'group':self.state()['groups'][0]})
        self.assertFalse(self.state()['me']['custom'])

    def test_course_dates(self):
        data=dict(kind='Курс',format='Семестровый',start='2027-09-24T18:00',ends='2027-12-24',
                  repeat='weekly',finish='19:30',title='Тестовый курс',body='Практика',place='Г-111')
        def save():
            return self.client.post('/api/admin/item',headers=self.admin,data=data).status_code
        self.assertEqual(save(),422)
        data['club']=next(i['id'] for i in self.state()['items'] if i['kind']=='Клуб')
        self.assertEqual(save(),200)
        course=next(i for i in self.state()['items'] if i['title']==data['title'])
        self.assertEqual(len(course['lessons']),1)
        key=course['id']
        self.assertEqual(self.client.post(f'/api/join/{key}',headers=self.student).status_code,200)
        data.update(id=key,format='Интенсив',repeat='daily',ends='2027-09-23')
        self.assertEqual(save(),422)
        data['ends']='2027-09-26'
        self.assertEqual(save(),200)
        self.client.post(f'/api/admin/material/{key}',headers=self.admin,data={
            'file':(io.BytesIO(b'lecture'),'lesson.pdf'),'title':'Lesson','opens':'2027-09-24T18:00'})
        with patch.object(s,'now',return_value=s.datetime(2027,9,27,9)):
            course=next(i for i in self.state()['items'] if i['id']==key)
            self.assertEqual(len(course['materials']),1)
            self.assertEqual(self.client.post(f'/api/join/{key}',headers=self.headers(10)).status_code,409)
            self.assertEqual(self.client.post(f'/api/admin/qr/{key}',headers=self.admin).status_code,409)

    def test_material(self):
        for opens in ('2099-01-01T00:00','2000-01-01T00:00'):
            res=self.client.post('/api/admin/material/1',headers=self.admin,data={
                'file':(io.BytesIO(b'data'),'test.pdf'),'title':'Lesson','opens':opens})
            self.assertEqual(res.status_code,200)
        self.assertEqual(self.client.get('/api/file/2',headers=self.student).status_code,403)
        self.client.post('/api/join/1',headers=self.student)
        self.assertEqual(self.client.get('/api/file/1',headers=self.student).status_code,403)
        self.assertEqual(self.client.get('/api/file/2',headers=self.student).data,b'data')

    def test_calendar_schedule(self):
        for hour,minute,day in [(5,59,14),(6,0,15),(23,59,15)]:
            with patch.object(s,'now',return_value=s.datetime(2026,12,14,hour,minute)):
                self.assertEqual(s.datetime.fromtimestamp(s.next_calendar_sync(),s.MSK),
                                 s.datetime(2026,12,day,6,tzinfo=s.MSK))

    @patch.object(s,'build_opener')
    def test_subscription(self,opener):
        feed='https://newlms.misis.ru/calendar/export_execute.php?userid=9&authtoken=privatevalue'
        def post(action,url=feed):
            return self.client.post('/api/calendar/feed',headers=self.student,data=dict(action=action,url=url))
        for url in [feed.replace('https','http'),feed.replace('.ru','.ru.invalid'),feed.split('?')[0]]:
            self.assertEqual(post('connect',url).status_code,422)
        opener.assert_not_called()
        response=opener.return_value.open.return_value.__enter__.return_value
        ics=b'BEGIN:VCALENDAR\r\nVERSION:2.0\r\nBEGIN:VEVENT\r\nDTSTART:20261214T060000Z\r\nCATEGORIES:Math\r\nSUMMARY:Lab\r\nEND:VEVENT\r\nEND:VCALENDAR'
        response.read.return_value=ics
        self.assertEqual(post('connect').json['count'],1)
        self.assertEqual(self.state()['me']['feed']['events'],[['2026-12-14T09:00','Math · Lab']])
        self.assertNotIn('privatevalue',json.dumps(self.state()))
        self.assertNotIn(b'privatevalue',s.DB.read_bytes())
        self.assertIsNone(self.client.get('/api/state',headers=self.admin).json['me']['feed'])
        self.assertEqual(post('refresh').status_code,429)
        self.assertEqual(post('connect').status_code,429)
        s.sync_due_feeds()
        self.assertEqual(response.read.call_count,1)
        db=s.connect()
        self.addCleanup(db.close)
        db.execute('update moodle_feeds set next_check=0')
        response.read.return_value=ics.replace(b'T0600',b'T1100')
        s.sync_due_feeds()
        self.assertEqual(self.state()['me']['feed']['events'][0][0],'2026-12-14T14:00')
        db.execute('update moodle_limits set retry_at=0')
        response.read.return_value=b'<html>Login</html>'
        self.assertEqual(post('refresh').status_code,502)
        self.assertTrue(self.state()['me']['feed']['failed'])
        self.assertEqual(len(self.state()['me']['feed']['events']),1)
        self.assertEqual(post('refresh').status_code,429)
        db.execute('update moodle_limits set retry_at=0')
        response.read.return_value=ics
        self.assertEqual(post('refresh').json['count'],1)
        self.assertFalse(self.state()['me']['feed']['failed'])
        self.assertEqual(post('disconnect').status_code,200)
        self.assertIsNone(self.state()['me']['feed'])

    def test_ics(self):
        data=b'BEGIN:VCALENDAR\r\nVERSION:2.0\r\nBEGIN:VEVENT\r\nDTSTART:20261214T060000Z\r\nSUMMARY:Lab\r\nEND:VEVENT\r\nEND:VCALENDAR'
        self.client.post('/api/calendar',headers=self.student,data={'file':(io.BytesIO(data),'cal.ics')})
        self.assertEqual(self.state()['me']['calendar'],[['2026-12-14T09:00','Lab']])

    def test_bot_photo(self):
        qr=self.client.post('/api/admin/qr/3',headers=self.admin)
        self.client.post('/api/join/3',headers=self.student)
        with patch.object(bot,'telegram',return_value={'file_path':'example'}) as tg, patch.object(bot,'urlopen',return_value=io.BytesIO(qr.data)):
            bot.handle({'chat':{'type':'private'},'from':{'id':5},'photo':[{'file_id':'a'}]},'https://example.org')
            self.assertIn('✓',tg.call_args.kwargs['text'])

    def test_profile_privacy_and_settings(self):
        self.assertNotIn(5,[p['id'] for p in self.state()['people']])
        data={'about':'Backend','interests':'Python, SQL','public':'1'}
        self.assertEqual(self.client.post('/api/profile',headers=self.student,data=data).status_code,200)
        self.assertIn(5,[p['id'] for p in self.state()['people']])
        data.update(public='0',settings=json.dumps({'theme':'light','accent':'#112233','wallpaper':'champion'}))
        self.assertEqual(self.client.post('/api/profile',headers=self.student,data=data).status_code,403)
        data['settings']=json.dumps({'theme':'light','font':'pixel','accent':'#112233','wallpaper':'dots','navOrder':['profile','today'],'hidden':['Хакатон','profile']})
        self.assertEqual(self.client.post('/api/profile',headers=self.student,data=data).status_code,200)
        me=self.state()['me']
        self.assertEqual(me['settings']['theme'],'light')
        self.assertEqual(me['settings']['font'],'pixel')
        self.assertEqual(me['settings']['navOrder'],['profile','today','events','opportunities'])
        self.assertNotIn('profile',me['settings']['hidden'])
        self.assertIn('Хакатон',me['settings']['hidden'])
        self.assertFalse(me['public'])

    def test_achievements_rewards_and_file_access(self):
        response=self.client.post('/api/achievements',headers=self.student,data={
            'kind':'hackathon_win','title':'Первое место','description':'ITAM Hack','file':(io.BytesIO(b'proof'),'proof.pdf')})
        self.assertEqual(response.status_code,200)
        key=response.json['id']
        self.assertEqual(self.client.get(f'/api/achievement-file/{key}',headers=self.headers(10)).status_code,404)
        self.assertEqual(self.client.get(f'/api/achievement-file/{key}',headers=self.admin).data,b'proof')
        self.assertEqual(self.client.post(f'/api/admin/review-achievement/{key}',headers=self.student).status_code,403)
        self.assertEqual(self.client.post(f'/api/admin/review-achievement/{key}',headers=self.admin,data={'status':'approved'}).status_code,200)
        state=self.state()
        self.assertEqual(state['me']['xp'],100)
        self.assertEqual(state['me']['level'],2)
        self.assertIn('wallpaper:champion',state['rewards'])
        self.assertIn('banner:hackathon-gold',state['rewards'])
        self.assertEqual(self.client.post(f'/api/admin/review-achievement/{key}',headers=self.admin,data={'status':'approved'}).status_code,409)
        db=s.connect()
        db.execute("delete from rewards where student=? and reward like '%achievement:%'",(5,))
        settings=self.state()['me']['settings']
        settings['medal']=''
        db.execute('update profiles set settings=? where id=?',(json.dumps(settings),5))
        db.close()
        s.setup()
        restored=self.state()
        self.assertIn(f'medal:achievement:{key}',restored['rewards'])
        self.assertIn(f'wallpaper:achievement:{key}',restored['rewards'])
        self.assertIn(f'banner:achievement:{key}',restored['rewards'])
        self.assertEqual(restored['me']['settings']['medal'],f'achievement:{key}')

    def test_feedback_dispute_and_mentor_match(self):
        self.assertEqual(self.client.post('/api/feedback',headers=self.student,data={'kind':'idea','message':'Добавить фильтр'}).status_code,200)
        self.assertEqual(self.client.post('/api/disputes',headers=self.student,data={'item':3,'day':s.now().date().isoformat(),'reason':'QR был, отметки нет'}).status_code,200)
        admin_state=self.client.get('/api/state',headers=self.admin).json
        self.assertEqual(admin_state['feedback'][0]['message'],'Добавить фильтр')
        key=admin_state['disputes'][0]['id']
        self.assertEqual(self.client.post(f'/api/admin/review-dispute/{key}',headers=self.admin,data={'status':'approved'}).status_code,200)
        item=next(i for i in self.state()['items'] if i['id']==3)
        self.assertEqual(item['visits'],[s.now().date().isoformat()])
        matches=self.client.post('/api/mentor-match',headers=self.student,data={'query':'Хочу изучить Python backend'}).json['matches']
        self.assertTrue(matches)
        self.assertEqual(matches[0]['title'],'Алекс')
        self.assertIn('python',matches[0]['reason'].lower())

    def test_course_qr_only_on_lesson_day(self):
        start=s.datetime.fromisoformat(next(i for i in self.state()['items'] if i['id']==1)['start'])
        with patch.object(s,'now',return_value=start+s.timedelta(days=1)):
            self.assertEqual(self.client.post('/api/admin/qr/1',headers=self.admin).status_code,409)
        with patch.object(s,'now',return_value=start):
            self.assertEqual(self.client.post('/api/admin/qr/1',headers=self.admin).status_code,200)

    def test_achievement_photo_is_reward_fallback(self):
        image=io.BytesIO()
        s.Image.new('RGB',(8,8),(20,40,60)).save(image,'JPEG')
        image.seek(0)
        response=self.client.post('/api/achievements',headers=self.student,data={
            'kind':'hackathon_win','title':'Победа с фото','description':'Команда',
            'file':(image,'winner.jpg')})
        key=response.json['id']
        self.client.post(f'/api/admin/review-achievement/{key}',headers=self.admin,data={'status':'approved'})
        reward=self.client.get(f'/api/reward-image/{key}',headers=self.student)
        self.assertEqual(reward.status_code,200)
        self.assertEqual(reward.mimetype,'image/jpeg')
        self.assertEqual(self.client.get(f'/api/reward-image/{key}',headers=self.headers(10)).status_code,404)

    def test_custom_hackathon_rewards_and_privacy(self):
        image=io.BytesIO()
        s.Image.new('RGBA',(8,8),(163,152,255,128)).save(image,'PNG')
        image.seek(0)
        response=self.client.post('/api/admin/item',headers=self.admin,data={
            'id':2,'kind':'Хакатон','title':'ITAM Hack','body':'Финал','place':'Точка кипения',
            'start':(s.now()+s.timedelta(days=2)).strftime('%Y-%m-%dT18:00'),'capacity':30,
            'reward_text':'Победитель ITAM Hack','reward_type':'wallpaper','photo':(image,'reward.png')})
        self.assertEqual(response.status_code,200)
        response=self.client.post('/api/achievements',headers=self.student,data={
            'kind':'hackathon_win','item':2,'title':'Первое место','description':'Команда',
            'file':(io.BytesIO(b'proof'),'proof.pdf')})
        self.assertEqual(response.status_code,200)
        key=response.json['id']
        self.assertEqual(self.client.post(f'/api/admin/review-achievement/{key}',headers=self.admin,data={'status':'approved'}).status_code,200)
        state=self.state()
        self.assertIn(f'wallpaper:achievement:{key}',state['rewards'])
        self.assertNotIn(f'medal:achievement:{key}',state['rewards'])
        self.assertNotIn(f'banner:achievement:{key}',state['rewards'])
        self.assertEqual(state['me']['settings']['medal'],'')
        self.assertEqual(self.client.get(f'/api/reward-image/{key}',headers=self.student).status_code,200)
        self.assertTrue(self.client.get(f'/api/reward-image/{key}',headers=self.student).data.startswith(b'\x89PNG'))
        self.assertEqual(self.client.get(f'/api/reward-image/{key}',headers=self.headers(10)).status_code,404)
        settings=dict(state['me']['settings'],wallpaper=f'achievement:{key}')
        data={'about':'','interests':'','settings':json.dumps(settings)}
        self.assertEqual(self.client.post('/api/profile',headers=self.student,data=data).status_code,200)
        self.assertEqual(self.client.post('/api/profile',headers=self.headers(10),data=data).status_code,403)

    def test_organizer_selects_single_reward_type(self):
        for reward_type in ('medal','wallpaper','banner'):
            with self.subTest(reward_type=reward_type):
                response=self.client.post('/api/admin/item',headers=self.admin,data={
                    'id':2,'kind':'Хакатон','title':'ITAM Hack','body':'Финал','place':'Точка кипения',
                    'start':(s.now()+s.timedelta(days=2)).strftime('%Y-%m-%dT18:00'),'capacity':30,
                    'reward_type':reward_type})
                self.assertEqual(response.status_code,200)
                response=self.client.post('/api/achievements',headers=self.student,data={
                    'kind':'hackathon_win','item':2,'title':'Награда '+reward_type,'description':'Команда',
                    'file':(io.BytesIO(b'proof'),'proof.pdf')})
                key=response.json['id']
                self.client.post(f'/api/admin/review-achievement/{key}',headers=self.admin,data={'status':'approved'})
                rewards=self.state()['rewards']
                for kind in ('medal','wallpaper','banner'):
                    token=f'{kind}:achievement:{key}'
                    self.assertEqual(token in rewards,kind==reward_type)

    def test_anonymous_question_and_contact(self):
        self.client.post('/api/feedback',headers=self.student,data={
            'kind':'question','item':1,'anonymous':'1','message':'Нужен ли ноутбук?'})
        admin=self.client.get('/api/state',headers=self.admin).json
        self.assertEqual(admin['feedback'][0]['name'],'Анонимный участник')
        self.assertEqual(admin['feedback'][0]['item_title'],'Алгоритмы с нуля')
        response=self.client.post('/api/profile',headers=self.student,data={
            'about':'Backend','interests':'Python','contact':'@student_test','public':'1'})
        self.assertEqual(response.status_code,200)
        person=next(p for p in self.state()['people'] if p['id']==5)
        self.assertEqual(person['contact'],'student_test')


class MigrationTests(unittest.TestCase):
    def test_old_database_gets_new_columns(self):
        with tempfile.TemporaryDirectory() as folder, patch.multiple(s,DB=Path(folder)/'old.sqlite',DEMO=False):
            db=s.connect()
            db.executescript("""
                create table items(id integer primary key,kind text,title text,body text,place text,start text,capacity integer,updated text,change text default '',contact text,photo blob);
                create table profiles(id integer primary key,about text default '',interests text default '',public integer default 0,settings text default '{}',xp integer default 0);
                create table achievements(id integer primary key,student integer,kind text,title text,description text,status text default 'pending',filename text,data blob,created text,reviewed text);
                create table feedback(id integer primary key,student integer,kind text,message text,created text);
            """)
            db.close()
            s.setup()
            db=s.connect()
            for table,columns in {'items':{'reward_text','reward_type'},'profiles':{'contact'},'achievements':{'item','anonymous'},'feedback':{'item','anonymous'}}.items():
                self.assertTrue(columns.issubset({row[1] for row in db.execute(f'pragma table_info({table})')}))
            db.close()


class NewsTests(unittest.TestCase):
    def test_refresh_delay_survives_restart(self):
        import news
        with tempfile.TemporaryDirectory() as folder, patch.object(news,'CACHE',Path(folder)/'news.json'):
            self.assertEqual(news.next_delay(),0)
            news.CACHE.touch()
            stamp = news.CACHE.stat().st_mtime
            for elapsed in (0,900,3600,86400,90000):
                with patch.object(news.time,'time',return_value=stamp+elapsed):
                    self.assertEqual(news.next_delay(),max(0,86400-elapsed))

    def test_public_post(self):
        import news
        data = """<div data-post="itatmisis/55">
        <a class="tgme_widget_message_photo_wrap" style="background-image:url('https://cdn4.telesco.pe/file/a.jpg')"></a>
        <div class="tgme_widget_message_text"><b>Хакатон</b><br>Набор #ITAM</div>
        <time datetime="2026-12-13T10:00:00+00:00"></time></div>"""
        post, = news.parse(data)
        self.assertEqual(post['text'],'Хакатон\nНабор #ITAM')
        self.assertEqual(post['date'],'2026-12-13T13:00')
        self.assertEqual(post['tags'],['ITAM','Хакатоны'])
        self.assertTrue(post['photo'].endswith('/a.jpg'))

    def test_crossposts(self):
        import news
        def post(channel,body):
            return dict(channel=channel,id=1,date='2026-12-13',photo='',text=body)
        text='Открываем регистрацию на хакатон 25 декабря. Собирайте команду и подавайте заявку на соревнование до конца недели. Будут интересные задачи и доклады.'
        cards=news.combine([post('itatmisis',text+' #ITAM'),post('aiknowledgeclub',text+'\n@aiknowledgeclub'),
                            post('hack_misis',text.replace('25','27'))])
        self.assertEqual(len(cards),2)
        self.assertEqual(len(cards[0]['sources']),2)
