import os
import tempfile
import threading
from pathlib import Path

from playwright.sync_api import sync_playwright
from werkzeug.serving import make_server

os.environ['ITAM_DEMO'] = '1'
import server

tmp = tempfile.TemporaryDirectory()
server.DB = Path(tmp.name) / 'test.sqlite'
server.setup()
web = make_server('127.0.0.1', 0, server.app)
threading.Thread(target=web.serve_forever, daemon=True).start()

with sync_playwright() as pw:
    browser = pw.chromium.launch(channel='msedge')
    page = browser.new_page(viewport={'width': 390, 'height': 844})
    page.set_default_timeout(5000)
    errors = []
    page.on('pageerror', lambda error: errors.append(str(error)))
    page.goto(f'http://127.0.0.1:{web.server_port}')

    def click(action):
        page.locator(f'[data-do="{action}"]').first.click()

    page.locator('a[href="#opportunities"]').click()
    page.locator('.subnav a[href="#people"]').click()
    page.locator('#results').get_by_text('Лера', exact=True).wait_for()
    page.locator('[data-do^="person:"]').first.click()
    page.locator('dialog .body').wait_for()
    page.keyboard.press('Escape')

    page.locator('.subnav a[href="#mentors"]').click()
    click('mentor-match')
    page.fill('[name="query"]', 'Хочу изучить Python backend')
    click('mentor-search')
    page.locator('#mentor-results').get_by_text('Алекс', exact=True).wait_for()
    page.keyboard.press('Escape')

    page.locator('a[href="#profile"]').click()
    click('questionnaire')
    page.fill('[name="about"]', 'Студент МИСИС, ищу команду')
    page.fill('[name="interests"]', 'Python, хакатоны')
    page.locator('form[data-api="profile"] button').click()
    page.wait_for_selector('dialog', state='hidden')
    page.locator('#public-profile').check()
    page.wait_for_timeout(300)

    page.locator('[data-feedback="bug"]').click()
    page.fill('#message', 'Тестовое сообщение об ошибке')
    page.locator('#feedback [type="submit"]').click()
    page.wait_for_timeout(300)

    click('dispute')
    page.select_option('[name="item"]', '3')
    page.fill('[name="reason"]', 'Отметка не появилась после сканирования')
    page.locator('form[data-api="disputes"] button').click()
    page.wait_for_selector('dialog', state='hidden')

    click('achievement')
    page.fill('[name="title"]', 'Победа в ITAM Hack')
    page.fill('[name="description"]', 'Первое место в студенческом кейсе')
    page.locator('input[type="file"]').set_input_files({
        'name': 'diploma.pdf', 'mimeType': 'application/pdf', 'buffer': b'PDF proof'
    })
    page.locator('form[data-api="achievements"] button').click()
    page.wait_for_selector('dialog', state='hidden')

    click('customize')
    assert page.locator('[name="wallpaper"] option[value="champion"]').is_disabled()
    page.select_option('[name="theme"]', 'light')
    page.fill('[name="accent"]', '#725bd0')
    page.locator('form[data-api="profile"] button').click()
    page.wait_for_selector('dialog', state='hidden')
    assert page.evaluate('document.documentElement.dataset.theme') == 'light'

    click('demo-role')
    click('admin')
    page.locator('dialog').get_by_text('Тестовое сообщение об ошибке').wait_for()
    click('review-dispute:1')
    page.wait_for_selector('dialog', state='hidden')
    click('admin')
    click('review-achievement:1')
    page.wait_for_selector('dialog', state='hidden')
    page.locator('dialog').wait_for(state='hidden')
    click('demo-role')
    page.get_by_text('100 XP', exact=True).wait_for()

    click('customize')
    assert not page.locator('[name="wallpaper"] option[value="champion"]').is_disabled()
    page.select_option('[name="wallpaper"]', 'champion')
    page.select_option('[name="banner"]', 'hackathon-gold')
    page.locator('form[data-api="profile"] button').click()
    page.wait_for_selector('dialog', state='hidden')
    page.locator('.profile-banner.hackathon-gold').wait_for()
    assert page.evaluate('document.documentElement.dataset.wallpaper') == 'champion'

    for width in (320, 390, 680):
        page.set_viewport_size({'width': width, 'height': 844})
        assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
    assert not errors, errors
    browser.close()

web.shutdown()
print('FEATURES UI OK')
