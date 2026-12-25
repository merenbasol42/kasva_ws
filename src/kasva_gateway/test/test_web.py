"""
Arayüzü gerçek bir tarayıcıda fareyle, parmakla ve klavyeyle kullanır.

Playwright kurulu değilse atlanır:

    .venv/bin/python -m pytest src/kasva_gateway/test/test_web.py    (kurulumu README.md içinde)
"""

import ast
import asyncio
from contextlib import asynccontextmanager
from pathlib import Path
import re

from harness import PIN, scenario, WEB
import kasva_control
from kasva_control.messages import message
from kasva_control.missions import list_sites, Mission, Site, Step
import kasva_gateway
from kasva_interfaces.msg import MissionStatus
import pytest

try:
    from playwright.async_api import async_playwright, expect
except ImportError:
    async_playwright = None

# importorskip değil: ROS'un pytest eklentisi onunla klasördeki bütün testleri atlıyor
pytestmark = pytest.mark.skipif(async_playwright is None, reason='Playwright kurulu değil')

DESKTOP = {'locale': 'tr-TR', 'viewport': {'width': 1280, 'height': 800}}
PHONE = {'locale': 'tr-TR', 'viewport': {'width': 375, 'height': 667},
         'has_touch': True, 'is_mobile': True}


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


async def hold(page, at):
    """Fareyi ölçüm başlayana kadar basılı tutar."""
    await page.mouse.move(*at)
    await page.mouse.down()
    await expect(page.locator('.measure text')).to_have_text('0,00 m')


async def swipe(page, start, end, wait=0):
    """Tek parmakla sürükler; wait verilirse önce o kadar saniye basılı tutar."""
    session = await page.context.new_cdp_session(page)
    for kind, at in (('touchStart', start), ('touchMove', [(a + b) / 2 for a, b in zip(start, end)]),
                     ('touchMove', end), ('touchEnd', None)):
        points = [{'x': at[0], 'y': at[1]}] if at else []
        await session.send('Input.dispatchTouchEvent', {'type': kind, 'touchPoints': points})
        if kind == 'touchStart':
            await asyncio.sleep(wait)
    # Chrome kaydırmanın hemen ardından gelen dokunuşu tıklama saymaz
    await asyncio.sleep(0.4)


async def clipped_labels(page):
    """Yazısı sığmayıp kesilen düğmeler; yalnızca simgesi görünenler sayılmaz."""
    return await page.evaluate(
        "[...document.querySelectorAll('.button > span')].filter(e => e.clientWidth > 1 && "
        'e.scrollWidth > e.clientWidth + 1).map(e => e.textContent)')


async def saved(page):
    """Son düzenleme robota yazılana kadar bekler."""
    await page.evaluate("import('./js/core/store.js').then(store => store.link.send('open_site', "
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


def test_point_is_placed_by_measuring(sites):
    async def test(robot):
        def points():
            return Site(sites, 'depo').points

        async with opened(robot) as page:
            a, b = button(page, 'Nokta: A'), button(page, 'Nokta: B')
            ax, ay = await middle(a.locator('.shape'))
            bx, _ = await middle(b.locator('.shape'))
            metre = (ax - bx) / 4       # A (4, 0), B (0, 0) noktasındadır
            label, name = page.locator('.measure text'), page.get_by_label('Noktanın adı')

            await a.click()             # yönü yeni noktaya geçecek
            await page.get_by_label('yön, derece').fill('90')
            await page.keyboard.press('Enter')
            await saved(page)

            # Merkezinden kaçık basılsa da A'dan ölçülür, 5 cm'nin katına yuvarlanır
            await hold(page, (ax + 6, ay + 6))
            await page.mouse.move(ax + 6 - 1.51 * metre, ay + 6, steps=5)
            await expect(label).to_have_text('1,50 m ∠ 180°')
            await expect(page.locator('.tip')).to_have_count(0)     # telefonda etiketi kapatırdı
            await page.mouse.up()
            await expect(name).to_have_value('Nokta 1')
            await expect(label).to_have_count(0)
            await expect(page.locator('.turn.fresh')).to_have_count(1)
            new = points()['Nokta 1']
            assert (new.x, new.y, new.yaw) == pytest.approx((2.5, 0.0, 1.571), abs=0.001)
            assert points()['A'].x == 4.0

            # Boş yerden: basılan yere nokta konmaz, yön 0 olur
            await hold(page, (ax, ay - 1.5 * metre))
            await page.mouse.move(ax - metre, ay - 2.5 * metre, steps=5)
            await expect(label).to_have_text('1,40 m ∠ 135°')
            await page.mouse.up()
            await expect(name).to_have_value('Nokta 2')
            new = points()['Nokta 2']
            assert (new.x, new.y, new.yaw) == pytest.approx((3.0, 2.5, 0.0), abs=0.05)

            async def nothing_is_placed():
                await expect(label).to_have_count(0)
                await saved(page)
                assert len(points()) == 4

            await hold(page, (ax, ay))
            await page.mouse.move(ax - metre, ay, steps=5)
            await expect(label).to_have_text('1,00 m ∠ 180°')
            await page.mouse.move(ax, ay + metre, steps=5)      # A'nın yönü 90° iken de çizginin açısı
            await expect(label).to_have_text('1,00 m ∠ -90°')
            await page.mouse.move(ax + metre, ay, steps=5)
            await expect(label).to_have_text('1,00 m ∠ 0°')
            await page.mouse.move(ax, ay, steps=5)      # başlangıca dönmek vazgeçirir
            await expect(label).to_have_text('0,00 m')
            await page.mouse.up()
            await nothing_is_placed()

            await hold(page, (ax, ay))
            await page.mouse.move(ax - metre, ay, steps=5)
            await page.keyboard.press('Escape')
            await page.mouse.up()
            await nothing_is_placed()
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
                          loaded=True, code='runner.going', values={'point': 'B'})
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
            await expect(page.get_by_role('alert')).to_have_text(
                'Asansör hareket ediyor, durunca yeniden deneyin')
    scenario(sites, test)


def test_lost_connection_is_shown_and_restored(sites):
    async def test(robot):
        async with opened(robot) as page:
            await button(page, 'Yakınlaştır').click()
            before = await middle(button(page, 'Nokta: A'))
            # Sessiz kopma: bağlantı açık görünür ama ileti gelmez
            await page.evaluate("import('./js/core/store.js').then(store => {"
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


def room(size):
    """Duvarla çevrili kare oda, SLAM'in haritası olarak."""
    wall = [100] * size
    return [wall, *([[100, *[0] * (size - 2), 100]] * (size - 2)), wall]


async def scanning(robot, page, size=60):
    """Taramayı başlatır ve ilk harita ekrana gelene kadar bekler."""
    robot.runner.scan()
    await expect(page.locator('.now')).to_contain_text('Harita taranıyor')
    await expect(page.locator('.map image')).to_have_count(0)
    robot.runner.map(*room(size))
    await expect(page.locator('.map image')).to_be_visible()


def test_map_grows_on_the_screen_while_scanning(sites):
    async def test(robot):
        async with opened(robot) as page, filming(robot):
            # Sayfa açıkken başlar: herkes robotla birlikte taranan haritaya geçer
            await scanning(robot, page)
            site, image = page.get_by_label('Depo', exact=True), page.locator('.map image')
            await expect(site).to_have_value('')
            await expect(site.locator('option:checked')).to_have_text('Harita taranıyor')
            await expect(page.locator('.point')).to_have_count(0)
            await expect(page.locator('.map .robot')).to_be_visible()
            await expect(page.locator('.map .scan')).to_have_count(1)
            await expect(page.locator('.guide')).to_be_visible()
            for name in ('Nokta ekle', 'Robotun yerini ekle', 'Yeni görev'):
                await expect(button(page, name)).to_have_count(0)
            await expect(page.get_by_role('button', name=re.compile('^Başlat'))).to_have_count(0)

            async def width():
                return (await image.bounding_box())['width']

            async def grow(size):
                """Harita büyür; kapladığı yeni genişliği (piksel) verir."""
                before = await image.get_attribute('href')
                robot.runner.map(*room(size))
                await expect(image).not_to_have_attribute('href', before)
                return await width()
            # Dokunulmadıysa ekrana sığmayı sürdürür
            fitted = await width()
            assert await grow(120) == pytest.approx(fitted, rel=0.05)

            # Yakınlaştırıldıysa ölçek ve robotun ekrandaki yeri değişmez, harita dışa büyür
            await button(page, 'Yakınlaştır').click()
            await drag(page, (400, 400), (460, 430))
            zoomed, robot_at = await width(), await middle(page.locator('.map .robot'))
            assert await grow(180) == pytest.approx(zoomed * 1.5, rel=0.01)
            assert await middle(page.locator('.map .robot')) == pytest.approx(robot_at, abs=1)

            # Yeniden bağlanan sayfa o anki haritayı alır
            await page.reload()
            await expect(image).to_be_visible()
            await expect(page.locator('.guide')).to_be_visible()
    scenario(sites, test)


def test_scan_is_started_and_saved_as_a_site(sites):
    async def test(robot):
        async with opened(robot) as page, filming(robot):
            runner = robot.runner
            await button(page, 'Yeni depo').click()
            await button(page, 'Yeni harita tara').click()
            await expect(page.locator('dialog')).to_contain_text('rafları önce kaldırın')
            await button(page, 'Vazgeç').click()
            await expect(page.locator('dialog')).to_have_count(0)
            assert runner.calls == []

            # Robot kabul etmezse nedeni pencerede görünür
            await button(page, 'Teleoperasyon').click()
            await button(page, 'Yeni harita tara').click()
            runner.accept = False
            await button(page, 'Taramaya başla').click()
            await expect(page.locator('dialog').get_by_role('alert')).to_contain_text('Asansör')
            runner.accept = True
            await button(page, 'Taramaya başla').click()
            await expect(page.locator('dialog')).to_have_count(0)
            await expect(page.locator('.now')).to_contain_text('Harita taranıyor')
            await expect(page.get_by_role('alert')).to_have_count(0)
            await expect(button(page, 'Yeni harita tara')).to_have_count(0)
            await expect(button(page, 'İleri')).to_be_enabled()
            runner.map(*room(60))
            await expect(page.locator('.mini image')).to_be_visible()
            await expect(page.locator('.mini .robot')).to_be_visible()

            # Diğer depolar tarama sürerken düzenlenir ama oynatılamaz
            await button(page, 'Görevler').click()
            site = page.get_by_label('Depo', exact=True)
            await site.select_option('depo')
            await expect(page.locator('.point')).to_have_count(2)
            await expect(page.locator('.now')).to_contain_text('yeni bir harita tarıyor')
            await expect(button(page, 'Başlat: Taşı')).to_be_disabled()
            await site.select_option('Harita taranıyor')
            await expect(page.locator('.guide')).to_be_visible()

            await button(page, 'Haritayı kaydet').click()
            name = page.get_by_label('Deponun adı')
            await name.fill('depo')
            await page.keyboard.press('Enter')
            await expect(page.get_by_role('alert')).to_contain_text('zaten var')
            await name.fill('Arka oda')
            await button(page, 'Depoyu oluştur').click()
            # Robotla birlikte yeni depoya geçilir
            await expect(page.locator('dialog')).to_have_count(0)
            await expect(site).to_have_value('Arka oda')
            await expect(page.locator('.guide')).to_have_count(0)
            await expect(button(page, 'Yeni görev')).to_be_enabled()
            await expect(button(page, 'Robotun yerini ekle')).to_be_enabled()
            assert list_sites(sites) == ['Arka oda', 'depo']
            assert runner.calls[1:] == [('scan', True, ''), ('scan', False, 'Arka oda')]
    scenario(sites, test)


def test_robot_scans_by_itself(sites):
    async def test(robot):
        async with opened(robot) as page, filming(robot):
            runner = robot.runner

            def explore(code, state):
                runner.scan('depo', code, state=state)
            await scanning(robot, page)
            await expect(page.locator('.panel')).to_contain_text('13 cm')
            runner.accept = False
            await button(page, 'Otomatik tara').click()
            await expect(page.get_by_role('alert')).to_contain_text('Asansör')
            runner.accept = True
            await button(page, 'Otomatik tara').click()
            await until(lambda: runner.calls == [('explore',)] * 2)
            explore('runner.exploring', MissionStatus.RUNNING)
            await expect(page.locator('.now')).to_contain_text('kendisi geziyor')
            for name in ('Otomatik tara', 'Haritayı kaydet', 'Vazgeç'):
                await expect(button(page, name)).to_have_count(0)
            await expect(page.locator('.guide')).to_have_count(0)
            await button(page, 'Durdur').click()
            await until(lambda: runner.calls[-1] == ('stop',))

            # Teleoperasyon sayfasında da aynısı; kendisi gezerken elle sürülmez
            await button(page, 'Teleoperasyon').click()
            await expect(button(page, 'İleri')).to_be_disabled()
            await expect(button(page, 'Haritayı kaydet')).to_have_count(0)
            await button(page, 'Taramayı durdur').click()
            await until(lambda: runner.calls[-2:] == [('stop',)] * 2)
            explore('runner.explore_stopped', MissionStatus.STOPPED)
            await expect(button(page, 'İleri')).to_be_enabled()
            await button(page, 'Otomatik tara').click()
            await until(lambda: runner.calls[-1] == ('explore',))
            explore('runner.exploring', MissionStatus.RUNNING)
            await expect(button(page, 'İleri')).to_be_disabled()
            explore('runner.explored', MissionStatus.SUCCEEDED)
            await expect(page.locator('.now')).to_contain_text('haritayı kaydedebilirsiniz')
            await expect(button(page, 'Haritayı kaydet')).to_be_enabled()
            await button(page, 'Görevler').click()
            await expect(button(page, 'Haritayı kaydet')).to_have_class(re.compile('primary'))
    scenario(sites, test)


def test_scan_is_cancelled(sites):
    async def test(robot):
        async with opened(robot) as page, filming(robot):
            await scanning(robot, page)     # taramayla açıldı: dönülecek depo yok
            await expect(button(page, 'Haritayı kaydet')).to_be_enabled()
            await expect(button(page, 'Vazgeç')).to_have_count(0)

            robot.runner.scan(previous='depo')
            await button(page, 'Vazgeç').click()
            await expect(page.locator('dialog')).to_contain_text('“depo”')
            await button(page, 'Taramayı sürdür').click()
            assert robot.runner.calls == []
            await button(page, 'Vazgeç').click()
            await button(page, 'Haritayı sil').click()
            await expect(page.get_by_label('Depo', exact=True)).to_have_value('depo')
            await expect(page.locator('.point')).to_have_count(2)
            await expect(page.locator('dialog')).to_have_count(0)
            assert robot.runner.calls == [('scan', False, '')]

            # Taramayı başka bir cihaz bitirirse açık pencere de kapanır
            robot.runner.scan(previous='depo')
            await button(page, 'Haritayı kaydet').click()
            robot.runner.report()
            await expect(page.locator('dialog')).to_have_count(0)
            await expect(page.locator('.point')).to_have_count(2)
    scenario(sites, test)


@pytest.mark.parametrize('width, height', [(360, 640), (375, 667), (667, 375)])
def test_scanning_fits_a_phone(sites, width, height):
    async def test(robot):
        options = {**PHONE, 'viewport': {'width': width, 'height': height}}
        async with opened(robot, options) as page, filming(robot):
            await page.get_by_role('tab', name='Teleoperasyon').tap()
            await button(page, 'Yeni harita tara').tap()
            await expect(button(page, 'Taramaya başla')).to_be_in_viewport(ratio=1)
            await button(page, 'Vazgeç').tap()
            await scanning(robot, page)
            robot.runner.scan(previous='depo')
            await page.get_by_role('tab', name='Görevler').tap()
            await expect(page.locator('.guide')).to_be_visible()
            for language, explore, save, cancel in (
                    ('tr', 'Otomatik tara', 'Haritayı kaydet', 'Vazgeç'),
                    ('en', 'Auto scan', 'Save map', 'Cancel')):
                await page.locator('.language').select_option(language)
                for tab in (0, 1, 2):
                    await page.get_by_role('tab').nth(tab).tap()
                    await expect(button(page, explore)).to_be_in_viewport(ratio=1)
                    await expect(button(page, save)).to_be_in_viewport(ratio=1)
                    await expect(button(page, cancel)).to_be_in_viewport(ratio=1)
                    assert await clipped_labels(page) == []
                # Düğmeler küçük haritanın üstüne binmesin
                tools = await page.locator('.stage-tools').bounding_box()
                mini = await page.locator('.mini').bounding_box()
                assert (tools['x'] + tools['width'] <= mini['x']
                        or tools['y'] >= mini['y'] + mini['height'])
            await button(page, 'Save map').tap()
            await expect(button(page, 'Create warehouse')).to_be_in_viewport(ratio=1)
    scenario(sites, test)


def test_phone_is_used_with_a_finger(sites):
    async def test(robot):
        async with opened(robot, PHONE) as page:
            async def nothing_is_cut():
                assert await page.evaluate(
                    "[...document.querySelectorAll('.app *')].filter(e => !e.closest('svg') && "
                    'e.offsetParent && e.getBoundingClientRect().right > innerWidth + 1)'
                    '.map(e => e.className)') == []
                assert await clipped_labels(page) == []

            # Araç çubuğu tek satırdır, Sığdır haritanın kenarındadır
            tops = [(await tool.bounding_box())['y']
                    for tool in await page.locator('.tools > .button').all()]
            assert len(tops) == 2 and tops[0] == tops[1]
            fit = await button(page, 'Sığdır').bounding_box()
            assert fit['x'] + fit['width'] == pytest.approx(PHONE['viewport']['width'] - 8)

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

            # Basılı tutup sürüklemek noktayı taşımaz, ölçerek yenisini koyar
            before = Site(sites, 'depo').points['A']
            at = await middle(a.locator('.shape rect'))
            await swipe(page, at, (at[0], at[1] - 60), wait=0.8)
            await expect(page.get_by_label('Noktanın adı')).to_have_value('Nokta 1')
            points = Site(sites, 'depo').points
            assert points['A'] == before
            assert points['Nokta 1'].x == pytest.approx(before.x, abs=0.01)
            assert points['Nokta 1'].y > before.y + 0.5
            await nothing_is_cut()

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


def test_robot_is_driven_with_the_joypad(sites):
    async def test(robot):
        driven = robot.runner.driven
        async with opened(robot) as page, filming(robot):
            await button(page, 'Teleoperasyon').click()
            await button(page, 'Joypad’e geç').click()
            await expect(button(page, 'İleri')).to_have_count(0)
            stick, knob = page.locator('.joypad'), page.locator('.knob')
            x, y = await middle(stick)
            await page.mouse.move(x, y)
            await page.mouse.down()
            await page.mouse.move(x + 3, y - 25)        # yarım itilmiş, eli biraz kaymış
            await until(lambda: driven and driven[-1][0] > 0)
            assert 0.05 < driven[-1][0] < 0.25 and driven[-1][1] == 0
            await page.mouse.move(x, y - 300)           # dışına taşsa da en çok seçili hız
            await until(lambda: driven[-1] == pytest.approx((0.3, 0.0)))
            await page.mouse.move(x + 200, y)
            await until(lambda: driven[-1] == pytest.approx((0.0, -0.7)))
            await page.mouse.move(x - 100, y + 100)
            await until(lambda: driven[-1][0] < 0 < driven[-1][1])
            await page.mouse.up()
            await until(lambda: driven[-1] == (0.0, 0.0))
            await expect(knob).to_have_attribute('style', 'left: 50%; top: 50%')

            # Görev başlayınca kesilir; basılı kalan parmak sonra da yürütmez
            await page.mouse.move(x, y - 60)
            await page.mouse.down()
            await until(lambda: driven[-1][0] > 0)
            robot.runner.report(state=MissionStatus.RUNNING, mission='Taşı', step=0)
            await until(lambda: driven[-1] == (0.0, 0.0))
            robot.runner.report(state=MissionStatus.STOPPED, mission='Taşı')
            await expect(stick).to_have_attribute('aria-disabled', 'false')
            await page.mouse.move(x, y - 40)
            await asyncio.sleep(0.3)
            assert driven[-1] == (0.0, 0.0)
            await page.mouse.up()

            await page.keyboard.down('w')               # klavye joypad açıkken de çalışır
            await until(lambda: driven[-1] == (0.3, 0.0))
            await page.keyboard.up('w')
            await page.reload()                         # seçim hatırlanır
            await button(page, 'Teleoperasyon').click()
            await expect(stick).to_be_visible()
            await button(page, 'Düğmelere geç').click()
            await expect(button(page, 'İleri')).to_be_visible()
    scenario(sites, test)


@pytest.mark.parametrize('width, height', [(360, 640), (375, 667), (667, 375), (844, 390)])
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
            assert await clipped_labels(page) == []
            await page.get_by_label('Dil').select_option('en')
            await expect(button(page, 'Medium')).to_be_visible()
            assert await clipped_labels(page) == []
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

            await button(page, 'Switch to joypad').tap()
            stick = await page.locator('.joypad').bounding_box()
            kind = await button(page, 'Switch to buttons').bounding_box()
            await expect(page.locator('.joypad')).to_be_in_viewport(ratio=1)
            # Geçiş düğmesi yuvarlağın dışındadır
            assert (stick['x'] + stick['width'] / 2 - kind['x'] - kind['width']) ** 2 + (
                stick['y'] + stick['height'] / 2 - kind['y'] - kind['height']) ** 2 > (
                stick['width'] / 2) ** 2
            assert (await page.locator('.stage').bounding_box())['height'] > 150
            x, y = await middle(page.locator('.joypad'))
            await touch('touchStart', [{'x': x, 'y': y}])
            await touch('touchMove', [{'x': x, 'y': y - 60}])
            await until(lambda: robot.runner.driven[-1] == pytest.approx((0.3, 0.0)))
            await touch('touchEnd', [])
            await until(lambda: robot.runner.driven[-1] == (0.0, 0.0))
    scenario(sites, test)


def test_language_is_chosen_and_remembered(sites):
    async def test(robot):
        async with opened(robot) as page:
            await page.get_by_label('Dil').select_option('en')
            await expect(page.locator('.connection')).to_have_text('Connected')
            await expect(page.locator('html')).to_have_attribute('lang', 'en')
            await page.reload()
            await expect(button(page, 'Start: Taşı')).to_be_visible()

            # Yeni adlar da o dilde; ondalık ayırıcı noktadır
            await button(page, 'New mission').click()
            await expect(page.get_by_label('Mission name')).to_have_value('Mission 1')
            await button(page, 'Point: A').click()
            await expect(page.get_by_label('x, metres')).to_have_value('4.00')

            # Robotun iletileri, içindeki adlara dokunulmadan bu dilde yazılır
            robot.runner.report(state=MissionStatus.FAILED, mission='Taşı', resume_step=0,
                                code='runner.failed',
                                values={'reason': message('fault.rack_not_found')})
            await expect(page.locator('.now b')).to_have_text(
                'Mission stopped: the rack is not in its place')
            robot.runner.report(state=MissionStatus.RUNNING, mission='Taşı', step=0,
                                code='runner.going', values={'point': 'Nokta'})
            await expect(page.locator('.now b')).to_have_text('Nokta: driving there')

            await page.get_by_label('Language').select_option('tr')
            await expect(page.locator('.now b')).to_have_text('Nokta: gidiliyor')
    scenario(sites, test)


def test_first_language_is_the_device_language(sites):
    async def test(robot):
        async with opened(robot, {**DESKTOP, 'locale': 'de-DE'}, login=False) as page:
            await expect(page.get_by_label('Robot PIN')).to_be_visible()
            await page.get_by_label('Language').select_option('tr')
            await expect(page.get_by_label('Robotun PIN')).to_be_visible()
    scenario(sites, test)


CODE = re.compile(r'[a-z]+\.(?!(?:html|js|yaml)$)[a-z_]+')      # dosya adları kod değildir


def robot_messages():
    """Python kodunun gönderdiği iletiler: (kod, değerlerinin adları)."""
    folders = [Path(package.__file__).parent for package in (kasva_control, kasva_gateway)]
    for file in (file for folder in folders for file in folder.glob('*.py')):
        for call in ast.walk(ast.parse(file.read_text(encoding='utf-8'))):
            if not isinstance(call, ast.Call):
                continue
            values = {k.arg for k in call.keywords} - {'blocking'}
            for part in (part for argument in call.args for part in (
                    (argument.body, argument.orelse) if isinstance(argument, ast.IfExp)
                    else (argument,))):
                if isinstance(part, ast.Constant) and CODE.fullmatch(str(part.value)):
                    yield part.value, values


def test_every_language_has_every_text(sites):
    async def test(robot):
        async with opened(robot, login=False) as page:
            languages = {file.stem: await page.evaluate(
                "name => import(`./lang/${name}.js`).then(file => file.default)", file.stem)
                for file in WEB.glob('lang/*.js')}
            offered = await page.evaluate(
                "import('./js/core/i18n.js').then(({ LANGUAGES }) => Object.keys(LANGUAGES))")
        assert set(languages) == set(offered) == {'tr', 'en'}

        def blanks(text):
            return set(re.findall(r'\{(\w+)\}', text))
        turkish = {code: blanks(text) for code, text in languages['tr'].items()}
        for texts in languages.values():
            assert {code: blanks(text) for code, text in texts.items()} == turkish
            assert all(texts.values())

        # Kullanılan her kodun metni vardır, kullanılmayan metin kalmamıştır
        sent = list(robot_messages())
        source = ''.join(file.read_text(encoding='utf-8') for file in WEB.glob('js/**/*.js'))
        used = {code for code in re.findall(r"'([a-z_.]+)'", source) if CODE.fullmatch(code)}
        assert used | {code for code, _ in sent} == set(turkish)
        assert [(code, values) for code, values in sent if values != turkish[code]] == []
    scenario(sites, test)


def test_dark_mode_is_chosen_and_remembered(sites):
    async def test(robot):
        async with opened(robot) as page:
            root, image = page.locator('html'), page.locator('.map image')
            await expect(root).to_have_attribute('data-theme', 'light')
            day = await image.get_attribute('href')
            await page.emulate_media(color_scheme='dark')       # seçilene kadar cihaz izlenir
            await expect(root).to_have_attribute('data-theme', 'dark')
            await expect(image).not_to_have_attribute('href', day)
            await button(page, 'Açık moda geç').click()
            await expect(root).to_have_attribute('data-theme', 'light')
            await expect(image).to_have_attribute('href', day)
            await page.reload()
            await expect(root).to_have_attribute('data-theme', 'light')
            await button(page, 'Koyu moda geç').click()
            await page.emulate_media(color_scheme='light')      # seçim cihazdan önce gelir
            await page.reload()
            await expect(root).to_have_attribute('data-theme', 'dark')
            assert await page.evaluate('getComputedStyle(document.body).backgroundColor') == (
                'rgb(24, 32, 40)')
    scenario(sites, test)
