"""Gerçek bir bağlantı ve sahte bir görev yürütücüyle bütün yolu dener."""

import asyncio
import base64
import io
import itertools
import json

from harness import PIN, REFUSAL, scenario
from kasva_control.missions import list_sites, Site
from kasva_gateway import server
from kasva_interfaces.msg import MissionStatus
from PIL import Image
import pytest
from tornado.httpclient import AsyncHTTPClient, HTTPClientError, HTTPRequest
from tornado.websocket import websocket_connect


def test_everything_arrives_after_login(sites):
    async def test(robot):
        device = await robot.device()
        await device.until(lambda latest: latest['status']['site'])
        assert device.latest['sites'] == {
            'type': 'sites', 'sites': ['depo'], 'robot_site': 'depo'}
        assert device.latest['map']['width'] == 200
        assert [p['name'] for p in device.latest['site']['points']] == ['A', 'B']
        assert device.latest['site']['missions'][0]['name'] == 'Taşı'
        assert device.latest['robot']['pose'] is None
        assert device.latest['status']['site'] == 'depo'
    scenario(sites, test)


def test_nothing_is_told_or_done_without_the_pin(sites):
    async def test(robot):
        device = await robot.device(login=False)
        assert (await device.ask('start', mission='Taşı', time=0))['ok'] is False
        assert (await device.ask('login'))['ok'] is False
        for _ in range(server.MAX_FAILURES):
            reply = await device.ask('login', pin='999999')
            assert reply['message']['code'] == 'error.wrong_pin'
        # Yeniden bağlanmak denemeleri sıfırlamaz, doğru PIN de beklemek zorundadır
        other = await robot.device(login=False)
        assert (await other.ask('login', pin=PIN))['message']['code'] == 'error.too_many_pins'
        assert set(device.latest) == set(other.latest) == {'reply'}
        assert robot.runner.calls == []
    scenario(sites, test)


def test_edit_reaches_every_device_and_the_disk(sites):
    async def test(robot):
        first, second = await robot.device(), await robot.device()
        reply = await first.ask('add_point', x=2, y=1, yaw=0)
        assert reply['result'] == 'Nokta 1'
        # Düzenleyen cihaz yanıtı aldığında yeni hali de almıştır
        assert first.latest['site']['points'][-1]['name'] == 'Nokta 1'
        await second.until(lambda latest: len(latest['site']['points']) == 3)
        assert 'Nokta 1' in Site(sites, 'depo').points
    scenario(sites, test)


def test_pose_path_and_status_are_followed(sites):
    async def test(robot):
        device = await robot.device()
        robot.runner.move(1.5)
        await device.until(lambda latest: latest['robot']['pose'])
        assert device.latest['robot']['pose'] == {'x': 1.5, 'y': 0.0, 'yaw': 0.0}

        robot.runner.report(state=MissionStatus.RUNNING, mission='Taşı', step=0, round=1)
        await device.until(lambda latest: latest['status']['state'] == 'running')
        robot.runner.plan((0.0, 0.0), (1.0, 0.0), (2.0, 0.0))
        await device.until(lambda latest: latest['path']['points'])
        assert device.latest['path']['points'] == [[0.0, 0.0], [2.0, 0.0]]

        # Yükle durunca rota silinir, "Yük al" ile başlayan görev artık başlatılamaz
        robot.runner.report(state=MissionStatus.STOPPED, loaded=True, mission='Taşı')
        await device.until(lambda latest: not latest['path']['points'])
        await device.until(lambda latest: not latest['site']['missions'][0]['ready'])
    scenario(sites, test)


def test_missions_are_played(sites):
    async def test(robot):
        device = await robot.device()
        assert (await device.play('start', mission='Taşı'))['ok']
        assert (await device.ask('stop'))['ok']
        assert (await device.play('resume'))['message']['code'] == 'error.nothing_to_resume'
        robot.runner.report(state=MissionStatus.STOPPED, mission='Taşı', resume_step=1)
        await device.until(lambda latest: latest['status']['resume_step'] == 1)
        assert (await device.play('resume'))['ok']
        robot.runner.accept = False
        assert (await device.play('start', mission='Taşı'))['message'] == REFUSAL
        assert (await device.play('start', mission='Taşı', step=-1))['ok'] is False
        assert robot.runner.calls == [
            ('start', 'depo', 'Taşı', 0), ('stop',), ('start', 'depo', 'Taşı', 1),
            ('start', 'depo', 'Taşı', 0)]
    scenario(sites, test)


def test_stop_is_never_overtaken_by_an_earlier_start(sites):
    async def test(robot):
        device = await robot.device()
        for _ in range(10):     # WiFi takılınca ikisi birlikte gelebilir
            device.write('start', mission='Taşı', time=device.latest['robot']['time'])
            assert (await device.ask('stop'))['ok']
        assert [call[0] for call in robot.runner.calls] == ['start', 'stop'] * 10
    scenario(sites, test)


def test_silent_robot_is_reported(sites, monkeypatch):
    async def test(robot):
        device = await robot.device()
        monkeypatch.setattr('kasva_gateway.ros_link.REPLY_TIMEOUT', 0.2)
        robot.link.executor_.remove_node(robot.runner)
        await asyncio.sleep(0.1)    # süren bekleyiş düğümün servislerini hâlâ dinliyor
        assert (await device.ask('stop'))['message']['code'] == 'error.no_reply'
        robot.runner.destroy_node()
        await device.until(lambda latest: not latest['status']['connected'])
        assert (await device.ask('stop'))['message']['code'] == 'error.runner_offline'
    scenario(sites, test)


def test_late_command_does_not_move_the_robot(sites, monkeypatch):
    async def test(robot):
        device = await robot.device()
        monkeypatch.setattr(server, 'MAX_AGE', 0.3)
        seen = device.latest['robot']['time']
        await asyncio.sleep(0.4)
        for op, fields in (('start', {'mission': 'Taşı'}), ('resume', {})):
            reply = await device.ask(op, time=seen, **fields)
            assert reply['message']['code'] == 'error.too_late'
            assert (await device.ask(op, **fields))['ok'] is False
        assert robot.runner.calls == []
        assert (await device.ask('stop'))['ok']     # durdurmak için geç değildir
    scenario(sites, test)


async def repeat(action, device, condition):
    """Abonelik kurulana kadar yayını yineler."""
    async def publish():
        while True:
            action()
            await asyncio.sleep(0.05)
    task = asyncio.get_running_loop().create_task(publish())
    try:
        await device.until(condition)
    finally:
        task.cancel()


def test_sensors_are_sent_only_to_devices_that_watch(sites):
    async def test(robot):
        runner = robot.runner
        first, second = await robot.device(), await robot.device()
        assert runner.scan_pub.get_subscription_count() == 0
        assert (await first.ask('watch', sensors=['scan', 'camera']))['ok']

        def publish():
            runner.move(1.5)
            runner.see(2.0, 1.0, float('inf'))
            runner.film((200, 30, 30))
        await repeat(publish, first, lambda latest: 'scan' in latest and 'camera' in latest)
        assert first.latest['scan']['points'] == [[3.5, 0.0], [1.5, 1.0]]   # haritada
        picture = Image.open(io.BytesIO(base64.b64decode(first.latest['camera']['jpeg'])))
        assert picture.size == (32, 24)
        assert picture.getpixel((5, 5)) == pytest.approx((200, 30, 30), abs=6)

        await second.ask('stop')
        assert not {'scan', 'camera'} & set(second.latest)
        for sensors in ('scan', ['ses'], [['scan']], None):
            assert (await first.ask('watch', sensors=sensors))['ok'] is False
        first.connection.close()        # bakan kalmayınca robot da dinlemeyi bırakır
        async with asyncio.timeout(5):
            while runner.scan_pub.get_subscription_count() or \
                    runner.camera_pub.get_subscription_count():
                await asyncio.sleep(0.02)
    scenario(sites, test)


def test_robot_is_driven_and_lifted_by_hand(sites, monkeypatch):
    async def test(robot):
        runner, device = robot.runner, await robot.device()
        assert (await device.play('drive', speed=0.3, turn=-0.5))['ok']
        assert (await device.play('lift', up=True))['ok']
        assert (await device.play('lift', up='evet'))['ok'] is False
        assert (await device.play('drive', speed='hızlı', turn=0))['ok'] is False
        runner.accept = False
        assert (await device.play('lift', up=False))['message'] == REFUSAL
        assert runner.calls == [('lift', True), ('lift', False)]

        runner.report(state=MissionStatus.RUNNING, mission='Taşı', step=0)
        await device.until(lambda latest: latest['status']['state'] == 'running')
        reply = await device.play('drive', speed=0.3, turn=0)
        assert reply['message']['code'] == 'error.driving_during_mission'
        runner.report(state=MissionStatus.STOPPED)
        await device.until(lambda latest: latest['status']['state'] == 'stopped')

        monkeypatch.setattr(server, 'MAX_DRIVE_AGE', 0.1)
        seen = device.latest['robot']['time']
        await asyncio.sleep(0.2)
        reply = await device.ask('drive', speed=0.3, turn=0, time=seen)
        assert reply['message']['code'] == 'error.too_late'
        assert (await device.ask('drive', speed=0, turn=0))['ok']   # durmak için geç değildir
        await asyncio.sleep(0.2)
        assert runner.driven == [(0.3, -0.5), (0.0, 0.0)]
    scenario(sites, test)


SMALL = [[0, 0, 100]] * 2
GROWN = [[-1, 0, 0, 100]] * 3


def test_scan_grows_and_is_saved_as_a_site(sites, monkeypatch):
    async def test(robot):
        runner, device = robot.runner, await robot.device()
        monkeypatch.setattr(server, 'MAP_PERIOD', 0.2)
        reply = await device.ask('save_scan', name='Oda')
        assert reply['message']['code'] == 'error.not_scanning'
        runner.map(*SMALL)      # depodayken /map deponun haritasıdır, taranan harita değil
        await asyncio.sleep(0.2)

        # Tarama çalışırken başlar; cihaz deposunda kalır, isterse taranan haritaya geçer
        runner.scan()
        await device.until(lambda latest: latest['status']['scanning'])
        assert device.latest['sites']['robot_site'] == ''
        reply = await device.ask('save_scan', name='Oda')
        assert reply['message']['code'] == 'error.no_scan_map'
        del device.latest['map']
        assert (await device.ask('open_site', site=''))['ok']
        assert 'map' not in device.latest       # henüz yok

        runner.map(*SMALL)
        await device.until(lambda latest: 'map' in latest)
        view = dict(device.latest['map'])
        image = Image.open(io.BytesIO(base64.b64decode(view.pop('png'))))
        assert list(image.getdata()) == [254, 254, 0] * 2
        assert view == {'type': 'map', 'site': '', 'width': 3, 'height': 2,
                        'resolution': 0.05, 'x': -1.0, 'y': -2.0}

        # Sonradan bağlanan o anki haritayı alır. Başka depoya bakana taranan harita gitmez
        late, other = await robot.device(login=False), await robot.device(login=False)
        for each in (late, other):
            assert (await each.ask('login', pin=PIN))['ok']
            await each.until(lambda latest: 'map' in latest)
            assert each.latest['map']['width'] == 3
        assert (await other.ask('open_site', site='depo'))['ok']
        runner.map(*GROWN, x=-1.05)
        await device.until(lambda latest: latest['map']['width'] == 4)
        await late.until(lambda latest: latest['map']['width'] == 4)
        await other.ask('stop')
        assert other.latest['map']['width'] == 200

        for name, code in (('depo', 'site_exists'), ('', 'name_empty'), ('a/b', 'name_invalid')):
            reply = await device.ask('save_scan', name=name)
            assert reply['message']['code'] == f'error.{code}'
        # Kaydedince robot yeni depoya geçer
        assert (await device.ask('save_scan', name=' Oda '))['result'] == 'Oda'
        assert runner.calls == [('stop',), ('scan', False, 'Oda')]
        await other.until(lambda latest: latest['sites'] == {
            'type': 'sites', 'sites': ['Oda', 'depo'], 'robot_site': 'Oda'})
        assert Site(sites, 'Oda').simulation == {'world': 'obstacles'}
        await other.until(lambda latest: not latest['status']['scanning'])
        assert (await device.ask('open_site', site=''))['ok']
        assert (device.latest['map']['site'], device.latest['map']['width']) == ('Oda', 4)
        assert device.latest['site']['site'] == 'Oda'
    scenario(sites, test)


def test_scan_is_started_and_cancelled_from_a_device(sites):
    async def test(robot):
        runner, device = robot.runner, await robot.device()
        assert device.latest['status']['previous_site'] == ''
        runner.accept = False
        assert (await device.ask('start_scan'))['message'] == REFUSAL
        assert device.latest['status']['scanning'] is False
        runner.accept = True
        assert (await device.ask('start_scan'))['ok']
        await device.until(lambda latest: latest['status']['scanning'])
        assert device.latest['status']['previous_site'] == 'depo'
        assert (await device.ask('cancel_scan'))['ok']
        await device.until(lambda latest: not latest['status']['scanning'])
        assert device.latest['sites'] == {
            'type': 'sites', 'sites': ['depo'], 'robot_site': 'depo'}
        assert runner.calls == [('scan', True, ''), ('scan', True, ''), ('scan', False, '')]
    scenario(sites, test)


def test_robot_explores_from_a_device(sites, monkeypatch):
    async def test(robot):
        runner, device = robot.runner, await robot.device()
        runner.accept = False
        assert (await device.play('explore'))['message'] == REFUSAL
        runner.accept = True
        assert (await device.play('explore'))['ok']
        runner.scan(code='runner.exploring', state=MissionStatus.RUNNING)
        await device.until(lambda latest: latest['status']['scanning'])
        assert device.latest['status']['state'] == 'running'
        # Gittiği yol görünür, elle sürülemez
        runner.plan((0.0, 0.0), (1.0, 0.0))
        await device.until(lambda latest: latest['path']['points'] == [[0, 0], [1, 0]])
        reply = await device.play('drive', speed=0.3, turn=0)
        assert reply['message']['code'] == 'error.exploring'
        # Bağlantının kopması durdurmaz; yeniden bağlanan durdurabilir
        device.connection.close()
        device = await robot.device(login=False)
        assert (await device.ask('login', pin=PIN))['ok']
        await device.until(lambda latest: latest.get('status', {}).get('connected'))
        assert device.latest['status']['state'] == 'running'
        assert (await device.ask('stop'))['ok']
        assert runner.calls == [('explore',), ('explore',), ('stop',)]

        monkeypatch.setattr(server, 'MAX_AGE', 0.1)
        await device.until(lambda latest: 'robot' in latest)
        seen = device.latest['robot']['time']
        await asyncio.sleep(0.2)
        reply = await device.ask('explore', time=seen)
        assert reply['message']['code'] == 'error.too_late'
    scenario(sites, test)


def test_scanned_site_remembers_the_racks_of_the_previous_one(sites):
    async def test(robot):
        depo = Site(sites, 'depo')
        depo.data['simulation'] = {'world': 'warehouse', 'racks': [[9.3, 2.6, 0.0]]}
        depo.save_points()
        device = await robot.device()
        assert (await device.ask('start_scan'))['ok']
        await device.until(lambda latest: latest['status']['scanning'])
        robot.runner.map(*SMALL)
        while not (await device.ask('save_scan', name='Oda'))['ok']:
            await asyncio.sleep(0.02)       # harita henüz ulaşmadı
        # Dünya, robotun o an içinde olduğudur; deponun dosyasındaki değil
        assert Site(sites, 'Oda').simulation == {
            'world': 'obstacles', 'racks': [[9.3, 2.6, 0.0]]}
    scenario(sites, test)


def test_scanned_map_is_sent_only_when_it_changes(sites, monkeypatch):
    async def test(robot):
        runner = robot.runner
        monkeypatch.setattr(server, 'MAP_PERIOD', 0.3)
        device = await robot.device()
        runner.scan()
        await device.until(lambda latest: latest['status']['scanning'])
        await device.ask('open_site', site='')

        async def maps(rows, seconds):
            """SLAM'den sürekli harita gelirken cihaza kaç harita gider."""
            count, end = 0, asyncio.get_running_loop().time() + seconds
            while asyncio.get_running_loop().time() < end:
                runner.map(*next(rows))
                await asyncio.sleep(0.02)
                # Bekleyen iletileri tüketmek için hemen yanıtlanan bir komut
                number = device.write('watch', sensors=[])
                while (data := await device.read()).get('id') != number:
                    count += data['type'] == 'map'
            return count
        assert await maps(itertools.repeat(SMALL), 1.0) == 1
        assert 2 <= await maps(([[0] * n] for n in itertools.count(1)), 1.2) <= 5
    scenario(sites, test)


def test_scan_survives_a_silent_runner(sites):
    async def test(robot):
        device = await robot.device()
        robot.runner.scan()
        await device.until(lambda latest: latest['status']['scanning'])
        robot.link.executor_.remove_node(robot.runner)
        robot.runner.destroy_node()
        await device.until(lambda latest: not latest['status']['connected'])
        assert device.latest['status']['scanning'] is True
        reply = await device.ask('save_scan', name='Oda')
        assert reply['message']['code'] == 'error.runner_offline'
        assert list_sites(sites) == ['depo']
    scenario(sites, test)


async def upload(robot, name, files, pin=PIN):
    """Tarayıcının göndereceği form."""
    parts = [('name', '', name.encode()), *files]
    body = b''.join(
        f'--sinir\r\nContent-Disposition: form-data; name="{key}"'.encode()
        + (f'; filename="{file}"'.encode() if file else b'') + b'\r\n\r\n' + data + b'\r\n'
        for key, file, data in parts) + b'--sinir--\r\n'
    response = await AsyncHTTPClient().fetch(
        f'http://127.0.0.1:{robot.port}/sites', method='POST', body=body, raise_error=False,
        headers={'X-Pin': pin, 'Content-Type': 'multipart/form-data; boundary=sinir'})
    return response.code, json.loads(response.body)


def test_new_site_is_uploaded(sites):
    async def test(robot):
        device = await robot.device()
        source = sites / 'depo'
        # Haritanın yazıldığı bilgisayardaki yol robotta yoktur
        info = ('map', 'oda.yaml', b'image: /home/biri/oda.pgm\nresolution: 0.05\n'
                                   b'origin: [-1.0, -4.0, 0]\n')
        image = ('image', 'oda.PGM', (source / 'harita.pgm').read_bytes())
        for name, files, pin, code in (
                ('Yeni', [info, image], '999', 403), ('Yeni', [info], PIN, 400),
                ('Yeni', [info, ('image', 'oda.pgm', b'bozuk')], PIN, 400),
                ('Yeni', [info, ('image', 'oda.txt', image[2])], PIN, 400),
                ('Yeni', [('map', 'oda.yaml', b'{'), image], PIN, 400),
                ('Yeni', [('map', 'oda.yaml', info[2].replace(b'0.05', b'0')), image], PIN, 400),
                ('../Yeni', [info, image], PIN, 400), ('depo', [info, image], PIN, 400)):
            answer = await upload(robot, name, files, pin)
            assert answer[0] == code and answer[1]['message']['code']
        assert list_sites(sites) == ['depo']

        assert await upload(robot, 'Yeni', [info, image]) == (200, {'result': 'Yeni'})
        await device.until(lambda latest: latest['sites']['sites'] == ['Yeni', 'depo'])
        assert (await device.ask('open_site', site='Yeni'))['ok']
        assert device.latest['map']['width'] == 200
    scenario(sites, test)


def test_pages_are_served_but_nothing_else(sites):
    async def test(robot):
        async def get(path):
            return await AsyncHTTPClient().fetch(
                f'http://127.0.0.1:{robot.port}{path}', raise_error=False)
        page = await get('/')
        assert page.code == 200 and b'js/app.js' in page.body
        assert page.headers['Cache-Control'] == 'no-cache'
        for path in ('/../setup.py', '/%2e%2e/setup.py', '/%2e%2e/package.xml', '/yok'):
            assert (await get(path)).code in (403, 404)
    scenario(sites, test)


def test_garbage_does_not_break_the_connection(sites):
    async def test(robot):
        device = await robot.device()
        del device.latest['reply']      # girişin yanıtı
        for garbage in ('{', '[]', '[' * 100000, b'\xff\x00', '{"op": ["x"]}', '{"op": "sil"}'):
            device.connection.write_message(garbage, binary=isinstance(garbage, bytes))
            await device.until(lambda latest: 'reply' in latest)
            assert device.latest.pop('reply')['ok'] is False
        assert (await device.ask('open_site', site='../depo'))['ok'] is False
        assert (await device.ask('open_site', site='depo'))['ok'] is True
    scenario(sites, test)


def test_old_poses_do_not_pile_up_on_a_slow_link():
    class SlowClient(server.Client):
        def __init__(self):     # bağlantısız
            self.initialize(gateway=None)

    async def run():
        client = SlowClient()
        for x in range(100):
            client.send('robot', x)
            client.reply(x)
        assert client.outbox['robot'] == 99
        assert len(client.outbox) == 101    # yanıtların hepsi durur
    asyncio.run(run())


@pytest.mark.parametrize('origin, code', [('http://baska.site', 403), (None, 101)])
def test_other_web_pages_cannot_connect(sites, origin, code):
    async def test(robot):
        request = HTTPRequest(f'ws://127.0.0.1:{robot.port}/ws',
                              headers={'Origin': origin} if origin else {})
        try:
            await websocket_connect(request)
            assert code == 101
        except HTTPClientError as error:
            assert error.code == code
    scenario(sites, test)
