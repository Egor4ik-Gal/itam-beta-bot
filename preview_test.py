import os
from unittest.mock import patch
import threading
import tempfile
from pathlib import Path
from playwright.sync_api import sync_playwright
from werkzeug.serving import make_server

os.environ['ITAM_DEMO']='1'
import server
tmp=tempfile.TemporaryDirectory()
server.DB=Path(tmp.name)/'test.sqlite'
server.setup()
web=make_server('127.0.0.1',0,server.app)
threading.Thread(target=web.serve_forever,daemon=True).start()
with sync_playwright() as pw:
    browser=pw.chromium.launch(channel="chrome")
    page=browser.new_page(viewport={'width':375,'height':812})
    page.route('https://telegram.org/**',lambda route:route.abort())
    page.on("pageerror",lambda e:print(e))
    page.set_default_timeout(3000)
    page.goto('http://127.0.0.1:'+str(web.server_port))
    def click(action):
        page.locator(f'[data-do="{action}"]').first.click()
    click("schedule")
    page.locator('select').select_option(index=1)
    page.locator('form[data-api="schedule"] button').first.click()
    page.wait_for_selector('dialog',state='hidden')
    page.wait_for_selector('#toast:empty',state='attached',timeout=5000)
    page.locator('a[href="#opportunities"]').click()
    page.wait_for_selector('.course-list')
    assert page.locator('.course-cover').count() >= 2
    page.locator('.subnav a[href="#mentors"]').click()
    page.wait_for_selector('.callout')
    page.locator('.subnav a[href="#people"]').click()
    page.wait_for_selector('.privacy-note')
    page.locator('.subnav a[href="#opportunities"]').click()
    page.wait_for_selector('.course-list')
    click('view:3')
    click('join:3')
    page.wait_for_selector('dialog',state='hidden')
    page.locator('a[href="#profile"]').click()
    click('demo-role')
    page.locator('[data-do="admin"]').wait_for()
    page.locator('a[href="#opportunities"]').click()
    click('view:3')
    click('qr:3')
    page.locator('.hero').screenshot(path=str(Path(tmp.name)/'qr.png'))
    page.keyboard.press('Escape')
    page.locator('a[href="#profile"]').click()
    click('demo-role')
    page.get_by_text("Войти как преподаватель").wait_for()
    page.click('#check-in')
    page.locator('input[type=file]').set_input_files(str(Path(tmp.name)/'qr.png'))
    page.click('form[data-api=check] button')
    page.wait_for_selector('dialog',state='hidden')
    page.locator('a[href="#profile"]').click()
    page.wait_for_selector('.profile-header')
    click('calendar')
    page.get_by_text("Каждый день в 06:00 МСК").wait_for()
    page.fill('input[name=url]', 'https://newlms.misis.ru/calendar/export_execute.php?userid=8&authtoken=test')
    with patch.object(server,'fetch_calendar',return_value=[[server.now().date().isoformat()+'T18:00','Лабораторная по физике']]):
        page.get_by_role('button',name='Подключить календарь').click()
        page.wait_for_selector('dialog',state='hidden')
    click('calendar')
    page.get_by_text("Лабораторная по физике",exact=False).wait_for()
    assert page.get_by_role('button',name='Обновить сейчас',exact=False).is_disabled()
    page.get_by_text('Изменить подключение').click()
    page.get_by_role('button',name='Отключить и удалить подписку').click()
    page.wait_for_selector('dialog',state='hidden')
    click('visits')
    page.wait_for_selector('text=✓')
    page.keyboard.press('Escape')
    click('demo-role')
    click('admin')
    click('edit')
    page.locator('select[name=kind]').select_option(label="Ментор")
    for k,v in dict(title='Иван',body='Помогу с проектом',place='Python',contact='demo_mentor').items():
        page.fill(f'[name={k}]',v)
    page.click('form[data-api] button')
    page.wait_for_selector('dialog',state='hidden')
    for mode in ('Интенсив','Семестровый'):
        click('admin')
        page.locator('dialog [data-do=launch]').click()
        page.select_option('[name=format]',label=mode)
        if mode=='Семестровый':
            page.select_option('[name=club]',index=1)
        for k,v in dict(title=mode,body='Программа',place='Б-111',start='2027-09-24T18:00',
                        ends='2027-12-24' if mode=='Семестровый' else '2027-09-26',finish='19:30').items():
            page.fill(f'[name={k}]',v)
        page.locator('input[name=photo]').set_input_files(str(Path(tmp.name)/'qr.png'))
        page.click('form[data-api] button')
        page.wait_for_selector('dialog',state='hidden')
        click('admin')
        page.locator('dialog .tile strong').filter(has_text=mode).first.wait_for()
        page.wait_for_function("document.querySelector('dialog .course-cover img')?.naturalWidth > 0")
        page.keyboard.press('Escape')
    page.locator('a[href="#today"]').first.click()
    page.wait_for_selector('.wave')
    for width in (320,375,430,680):
        page.set_viewport_size({'width':width,'height':800})
        assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
        x = page.locator('.wave').evaluate('el=>el.scrollLeft')
        page.wait_for_timeout(500)
        assert page.locator('.wave').evaluate('el=>el.scrollLeft') > x
    browser.close()
web.shutdown()
print("UI OK")
