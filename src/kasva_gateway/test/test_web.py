"""
Arayüzü gerçek bir tarayıcıda fareyle, parmakla ve klavyeyle kullanır.

Playwright kurulu değilse atlanır:

    .venv/bin/python -m pytest src/kasva_gateway/test/test_web.py    (kurulumu README.md içinde)
"""

import asyncio
from contextlib import asynccontextmanager
import re

from harness import PIN, scenario
from kasva_control.missions import list_sites, Mission, Site, Step
from kasva_interfaces.msg import MissionStatus
import pytest

try:
    from playwright.async_api import async_playwright, expect
except ImportError:
    async_playwright = None

# importorskip değil: ROS'un pytest eklentisi onunla klasördeki bütün testleri atlıyor
pytestmark = pytest.mark.skipif(async_playwright is None, reason='Playwright kurulu değil')

DESKTOP = {'viewport': {'width': 1280, 'height': 800}}
PHONE = {'viewport': {'width': 375, 'height': 667}, 'has_touch': True, 'is_mobile': True}


@asynccontextmanager
async def opened(robot, options=DESKTOP, login=True):
    """Sayfayı açar; sayfada hata olursa testi düşürür."""
    async with async_playwright() as tools:
        browser = await tools.chromium.launch()
        page = await (await browser.new_context(**options)).new_page()
        page.set_default_timeout(5000)
        errors = []
        page.on('pageerror', lambda error: errors.append(str(error)))
        await page.goto(f'http://127.0.0.1:{robot.port}/')
        if login:
            await page.get_by_label('Robotun PIN').fill(PIN)
            await page.keyboard.press('Enter')
            await expect(page.locator('.connection')).to_have_text('Bağlı')
            await expect(page.locator('.point')).to_have_count(2)
        yield page
        await browser.close()
        assert errors == []


def button(page, name):
    return page.get_by_role('button', name=name, exact=True)


async def middle(locator):
    box = await locator.bounding_box()
    return box['x'] + box['width'] / 2, box['y'] + box['height'] / 2


async def drag(page, start, end):
    await page.mouse.move(*start)
    await page.mouse.down()
    await page.mouse.move(*end, steps=5)
    await page.mouse.up()


async def swipe(page, start, end):
    """Tek parmakla sürükler."""
    session = await page.context.new_cdp_session(page)
    for kind, at in (('touchStart', start), ('touchMove', [(a + b) / 2 for a, b in zip(start, end)]),
                     ('touchMove', end), ('touchEnd', None)):
        points = [{'x': at[0], 'y': at[1]}] if at else []
        await session.send('Input.dispatchTouchEvent', {'type': kind, 'touchPoints': points})


async def saved(page):
    """Son düzenleme robota yazılana kadar bekler."""
    await page.evaluate("import('./store.js').then(store => store.link.send('open_site', "
                        '{ site: store.state.site.site }))')


def test_wrong_pin_is_asked_again_and_right_one_is_remembered(sites):
    async def test(robot):
        async with opened(robot, login=False) as page:
            pin = page.get_by_label('Robotun PIN')
            await pin.fill('000000')
            await button(page, 'Bağlan').click()
            await expect(page.get_by_role('alert')).to_have_text('PIN yanlış')
            await pin.fill(PIN)
            await button(page, 'Bağlan').click()
            await expect(page.locator('.point')).to_have_count(2)
            await page.reload()
            await expect(page.locator('.point')).to_have_count(2)
    scenario(sites, test)


def test_mission_is_built_and_saved(sites):
    async def test(robot):
        async with opened(robot) as page:
            await button(page, 'Yeni görev').click()
            await expect(page.get_by_label('Görevin adı')).to_have_value('Görev 1')
            await button(page, 'Nokta: A').click()
            await button(page, '+ Yük al').click()      # seçili nokta kendiliğinden gelir
            await button(page, '+ Bekle').click()
            await button(page, '+ Yük bırak').click()
            await page.get_by_label('Süre, saniye').fill('2,5')
            await page.get_by_label('3. adımın noktası').select_option('B')
            await page.get_by_label('Bitince baştan başla').check()
            await page.get_by_label('Görevin adı').fill('Deneme')
            await page.keyboard.press('Enter')
            await expect(page.locator('.mission.open')).to_contain_text('Deneme')
            assert Site(sites, 'depo').load_mission('Deneme') == Mission(
                [Step('pick', 'A'), Step('wait', seconds=2.5), Step('drop', 'B')], True)
            await expect(page.locator('.step .warn').first).to_contain_text('zaten alınıyor')

            await button(page, 'Yukarı taşı').nth(2).click()
            await button(page, 'Adımı sil').first.click()
            await saved(page)
            assert [s.action for s in Site(sites, 'depo').load_mission('Deneme').steps] == [
                'drop', 'wait']
            # Yük almadan bırakıyor
            await expect(page.locator('.mission.open .bad')).to_contain_text('yük yok')
            await expect(button(page, 'Başlat: Deneme')).to_be_disabled()

            await button(page, 'Sil').last.click()
            await button(page, 'Görevi sil').click()
            await expect(page.locator('.mission')).to_have_count(1)
            assert Site(sites, 'depo').mission_names() == ['Taşı']
    scenario(sites, test)


def test_quick_edits_do_not_lose_each_other(sites):
    async def test(robot):
        async with opened(robot) as page:
            await page.evaluate(
                "for (let i = 0; i < 20; i++) [...document.querySelectorAll('.add button')]"
                ".find(b => b.textContent === '+ Bekle').click()")
            await saved(page)
            assert len(Site(sites, 'depo').load_mission('Taşı').steps) == 22
    scenario(sites, test)


def test_points_are_edited_with_the_mouse(sites):
    async def test(robot):
        def points():
            return Site(sites, 'depo').points

        async with opened(robot) as page:
            a, b = button(page, 'Nokta: A'), button(page, 'Nokta: B')
            ax, ay = await middle(a.locator('.shape'))
            bx, _ = await middle(b.locator('.shape'))
            metre = (ax - bx) / 4       # A (4, 0), B (0, 0) noktasındadır

            await drag(page, (ax, ay), (ax + 2, ay + 2))    # el titremesi
            await saved(page)
            assert points()['A'].x == 4.0
            await drag(page, (ax, ay), (ax + metre, ay - 2 * metre))
            await saved(page)
            assert (points()['A'].x, points()['A'].y) == pytest.approx((5.0, 2.0), abs=0.05)

            x, y = await middle(a.locator('.shape rect'))
            await drag(page, await middle(a.locator('.turn')), (x, y - 100))
            await saved(page)
            assert points()['A'].yaw == pytest.approx(1.571, abs=0.03)

            await button(page, 'Nokta ekle').click()
            await drag(page, (ax, ay), (ax - 80, ay))       # sola bakan yeni nokta
            await expect(page.get_by_label('Noktanın adı')).to_have_value('Nokta 1')
            assert points()['Nokta 1'].x == pytest.approx(4.0, abs=0.05)
            assert abs(points()['Nokta 1'].yaw) == pytest.approx(3.142, abs=0.01)

            await page.get_by_label('x, metre').fill('-0,5')
            # Yazılanı bırakıp başka noktaya basmak doğru noktayı kaydeder
            await b.click()
            await expect(page.get_by_label('Noktanın adı')).to_have_value('B')
            await saved(page)
            assert (points()['Nokta 1'].x, points()['B'].x) == (-0.5, 0.0)

            await page.get_by_label('Noktanın adı').fill('A')      # alınmış ad
            await page.keyboard.press('Enter')
            await expect(page.get_by_role('alert')).to_contain_text('zaten var')
            await expect(page.get_by_label('Noktanın adı')).to_have_value('B')
    scenario(sites, test)


def test_typing_survives_news_from_the_robot(sites):
    async def test(robot):
        async with opened(robot) as page:
            other = await robot.device()
            name = page.get_by_label('Görevin adı')
            await name.fill('Yarım kal')
            await other.ask('add_point', x=1, y=1, yaw=0)
            robot.runner.move(2.0)
            await expect(page.locator('.point')).to_have_count(3)
            await expect(name).to_have_value('Yarım kal')
            await expect(name).to_be_focused()
    scenario(sites, test)


def test_mission_is_played_and_followed(sites):
    async def test(robot):
        runner = robot.runner
        async with opened(robot) as page:
            await expect(page.locator('.robot')).to_have_count(0)
            runner.move(1.0)
            await expect(page.locator('.robot')).to_have_count(1)
            await button(page, 'Başlat: Taşı').click()
            runner.report(state=MissionStatus.RUNNING, mission='Taşı', step=1, round=1,
                          loaded=True, message='B: gidiliyor')
            await expect(page.locator('.step.current')).to_contain_text('Yük bırak')
            await expect(page.get_by_label('Görevin adı')).to_be_disabled()
            runner.plan((0.0, 0.0), (1.0, 0.0), (2.0, 0.0))
            await expect(page.locator('.path')).to_have_count(1)
            await button(page, 'Durdur').click()
            runner.report(state=MissionStatus.STOPPED, mission='Taşı', resume_step=1, loaded=True)
            await button(page, 'Devam et: 2. adım').click()
            await expect(page.locator('.path')).to_have_count(0)
            await saved(page)
            assert runner.calls == [
                ('start', 'depo', 'Taşı', 0), ('stop',), ('start', 'depo', 'Taşı', 1)]
            runner.accept = False
            await button(page, 'Devam et: 2. adım').click()
            await expect(page.get_by_role('alert')).to_have_text('Önce durdurun')
    scenario(sites, test)


def test_lost_connection_is_shown_and_restored(sites):
    async def test(robot):
        async with opened(robot) as page:
            await button(page, 'Yakınlaştır').click()
            before = await middle(button(page, 'Nokta: A'))
            # Sessiz kopma: bağlantı açık görünür ama ileti gelmez
            await page.evaluate("import('./store.js').then(store => {"
                                'store.link.socket.onmessage = null })')
            await expect(page.locator('.connection')).to_have_text('Bağlantı yok')
            await expect(page.locator('.now')).to_contain_text('Çalışan görev robotta sürer')
            await expect(button(page, 'Başlat: Taşı')).to_be_disabled()
            await expect(page.locator('.connection')).to_have_text('Bağlı')
            assert await middle(button(page, 'Nokta: A')) == pytest.approx(before, abs=1)
    scenario(sites, test)


def test_new_site_is_created_and_opened(sites):
    async def test(robot):
        async with opened(robot) as page:
            await button(page, 'Yeni depo').click()
            await page.get_by_label('Deponun adı').fill('İkinci')
            files = page.get_by_label('Harita dosyaları')
            await files.set_input_files(sites / 'depo' / 'harita.yaml')
            await button(page, 'Depoyu oluştur').click()
            await expect(page.get_by_role('alert')).to_contain_text('iki dosyasını')
            await files.set_input_files([sites / 'depo' / 'harita.yaml',
                                         sites / 'depo' / 'harita.pgm'])
            await button(page, 'Depoyu oluştur').click()
            await expect(page.get_by_label('Depo', exact=True)).to_have_value('İkinci')
            await expect(page.locator('dialog')).to_have_count(0)
            assert list_sites(sites) == ['depo', 'İkinci']
            # Robot öteki depoda: düzenlenir ama oynatılamaz
            await expect(page.locator('.now')).to_contain_text('“depo” deposunda')
            await page.reload()     # robotun bulunduğu depo açılır
            await expect(page.get_by_label('Depo', exact=True)).to_have_value('depo')
    scenario(sites, test)


def test_phone_is_used_with_a_finger(sites):
    async def test(robot):
        async with opened(robot, PHONE) as page:
            async def nothing_is_cut():
                assert await page.evaluate(
                    "[...document.querySelectorAll('.app *')].filter(e => !e.closest('svg') && "
                    'e.offsetParent && e.getBoundingClientRect().right > innerWidth + 1)'
                    '.map(e => e.className)') == []

            a = button(page, 'Nokta: A')
            start = await middle(a.locator('.shape'))
            end = (start[0] - 60, start[1] - 40)
            await swipe(page, start, end)       # seçili değil: harita kayar
            await expect(page.locator('.card')).to_have_count(0)
            assert await middle(a.locator('.shape')) == pytest.approx(end, abs=2)
            await a.tap()
            await expect(page.get_by_label('Noktanın adı')).to_have_value('A')
            await nothing_is_cut()
            # Seçilen nokta kartın altında kalmaz
            card = await page.locator('.card').bounding_box()
            at = await middle(a.locator('.shape rect'))
            assert at[1] < card['y']
            await swipe(page, at, (at[0], at[1] - 50))
            await saved(page)
            assert Site(sites, 'depo').points['A'].y > 0.5

            await page.get_by_role('tab', name='Görevler').tap()
            await button(page, '+ Git').tap()
            robot.runner.report(state=MissionStatus.STOPPED, mission='Taşı', resume_step=1)
            await expect(page.get_by_role('button', name=re.compile('Devam et'))).to_be_visible()
            await nothing_is_cut()
            robot.runner.report(state=MissionStatus.RUNNING, mission='Taşı', step=0)
            for tab in ('Harita', 'Görevler'):      # durdur her sekmede el altındadır
                await page.get_by_role('tab', name=tab).tap()
                await expect(button(page, 'Durdur')).to_be_in_viewport()
    scenario(sites, test)


@asynccontextmanager
async def filming(robot):
    """Robotun algılayıcıları sürekli yayındadır."""
    async def publish():
        while True:
            robot.runner.move(1.0)
            robot.runner.see(2.0, 1.0)
            robot.runner.film((40, 90, 160))
            await asyncio.sleep(0.05)
    task = asyncio.get_running_loop().create_task(publish())
    try:
        yield
    finally:
        task.cancel()


async def until(condition):
    async with asyncio.timeout(5):
        while not condition():
            await asyncio.sleep(0.02)


def test_lidar_is_shown_and_hidden(sites):
    async def test(robot):
        async with opened(robot) as page, filming(robot):
            scan, toggle = page.locator('.map .scan'), button(page, 'Lidar')
            await expect(scan).to_have_count(1)
            assert (await scan.get_attribute('d')).count('M') == 2
            await toggle.click()
            await expect(scan).to_have_count(0)
            await until(lambda: not robot.runner.scan_pub.get_subscription_count())
            await page.reload()         # seçim hatırlanır
            await expect(toggle).to_have_attribute('aria-pressed', 'false')
            await toggle.click()
            await expect(scan).to_have_count(1)
    scenario(sites, test)


def test_old_scan_disappears(sites):
    async def test(robot):
        async with opened(robot) as page:
            async with filming(robot):
                await expect(page.locator('.scan')).to_have_count(1)
            await expect(page.locator('.scan')).to_have_count(0)
    scenario(sites, test)


def test_robot_is_driven_from_the_teleop_page(sites):
    async def test(robot):
        runner = robot.runner

        def stopped():
            return runner.driven and runner.driven[-1] == (0.0, 0.0)

        async with opened(robot) as page, filming(robot):
            await button(page, 'Teleoperasyon').click()
            await expect(page.get_by_alt_text('Robotun kamerası')).to_be_visible()
            await expect(page.locator('.no-camera')).to_have_count(0)
            await expect(page.locator('.mini .robot')).to_be_visible()
            await expect(page.locator('.mini .scan')).to_have_count(1)

            await page.mouse.move(*await middle(button(page, 'İleri')))
            await page.mouse.down()
            await until(lambda: len(runner.driven) > 4)     # basılı tuttukça yinelenir
            assert set(runner.driven) == {(0.3, 0.0)}
            await page.mouse.move(5, 400)       # düğmeden kayan parmak da bırakılınca durdurur
            await page.mouse.up()
            await until(stopped)
            count = len(runner.driven)
            await asyncio.sleep(0.3)
            assert len(runner.driven) == count

            await button(page, 'Yavaş').click()
            await page.keyboard.down('w')
            await page.keyboard.down('ArrowLeft')
            await until(lambda: runner.driven[-1] == (0.15, 0.4))
            await page.keyboard.up('w')
            await until(lambda: runner.driven[-1] == (0.0, 0.4))
            await page.evaluate("window.dispatchEvent(new Event('blur'))")
            await until(stopped)
            await page.keyboard.up('ArrowLeft')

            await button(page, 'Yükü kaldır').click()
            await button(page, 'Yükü indir').click()
            await until(lambda: runner.calls == [('lift', True), ('lift', False)])

            # Basılıyken görev başlarsa sürüş kesilir, görev buradan durdurulabilir
            await page.keyboard.down('ArrowUp')
            await until(lambda: not stopped())
            runner.report(state=MissionStatus.RUNNING, mission='Taşı', step=0)
            await until(stopped)
            await expect(button(page, 'İleri')).to_be_disabled()
            await expect(button(page, 'Yükü kaldır')).to_be_disabled()
            await button(page, 'Görevi durdur').click()
            await until(lambda: runner.calls[-1] == ('stop',))
            await page.keyboard.up('ArrowUp')

            await button(page, 'Görevler').click()
            await expect(page.locator('.point')).to_have_count(2)
            await until(lambda: not runner.camera_pub.get_subscription_count())
    scenario(sites, test)


@pytest.mark.parametrize('width, height', [(375, 667), (667, 375), (844, 390)])
def test_teleop_fits_a_phone_and_takes_two_fingers(sites, width, height):
    async def test(robot):
        options = {**PHONE, 'viewport': {'width': width, 'height': height}}
        async with opened(robot, options) as page, filming(robot):
            opener = (page.get_by_role('tab', name='Teleoperasyon') if width <= 800
                      else button(page, 'Teleoperasyon'))
            await opener.tap()
            await expect(page.get_by_alt_text('Robotun kamerası')).to_be_visible()
            boxes = {}
            for name in ('İleri', 'Sola dön', 'Geri', 'Sağa dön', 'Yükü kaldır', 'Yükü indir',
                         'Orta', 'Lidar'):
                await expect(button(page, name)).to_be_in_viewport(ratio=1)
                boxes[name] = await middle(button(page, name))
            assert min((await page.locator('.stage').bounding_box()).values()) >= 0
            assert (await page.locator('.stage').bounding_box())['height'] > 150

            session = await page.context.new_cdp_session(page)
            fingers = [{'x': x, 'y': y, 'id': i} for i, (x, y) in
                       enumerate((boxes['İleri'], boxes['Sağa dön']))]

            async def touch(kind, points):
                await session.send(
                    'Input.dispatchTouchEvent', {'type': kind, 'touchPoints': points})
            await touch('touchStart', fingers[:1])
            await touch('touchStart', fingers)
            await until(lambda: (0.3, -0.7) in robot.runner.driven)
            await touch('touchEnd', [])
            await until(lambda: robot.runner.driven[-1] == (0.0, 0.0))
    scenario(sites, test)
