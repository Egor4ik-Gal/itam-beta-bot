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
