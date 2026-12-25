"""Cihazların bağlandığı WebSocket sunucusu. İletiler PROTOCOL.md içinde anlatılır."""

import asyncio
import base64
import hmac
import itertools
import json
import time
from urllib.parse import unquote

from kasva_control.messages import message
from kasva_control.missions import Site, SiteError
from kasva_interfaces.msg import MissionStatus
from tornado.httputil import parse_body_arguments
from tornado.web import Application, RequestHandler, StaticFileHandler, stream_request_body
from tornado.websocket import WebSocketClosedError, WebSocketHandler

from .library import number, text
from .site_map import ScanMap

PROTOCOL = 2
LOGIN_TIMEOUT = 60.0    # s, PIN girmeyen bağlantı kapatılır
MAX_FAILURES = 5        # bir adresten dakikada en çok bu kadar yanlış PIN
HEARTBEAT = 1.0         # s, konum değişmese de bu aralıkla gönderilir
MAP_PERIOD = 1.0        # s, taranan harita bundan sık gönderilmez
MAX_AGE = 3.0           # s, robotu bundan eski bilgiyle hareket ettiren komut reddedilir
MAX_DRIVE_AGE = 1.5     # s, elle sürüşte; HEARTBEAT'ten uzun olmalı
SENSORS = {'scan', 'camera'}    # yalnızca isteyen cihaza gönderilenler
STATES = {
    MissionStatus.IDLE: 'idle', MissionStatus.RUNNING: 'running',
    MissionStatus.SUCCEEDED: 'succeeded', MissionStatus.FAILED: 'failed',
    MissionStatus.STOPPED: 'stopped'}
NO_STATUS = {'connected': False, 'state': 'idle', 'site': '', 'mission': '', 'step': -1,
             'resume_step': -1, 'round': 0, 'loaded': False, 'scanning': False,
             'previous_site': '', 'message': None}


def encode(kind, data):
    return json.dumps({'type': kind, **data}, ensure_ascii=False)


def reason(error):
    """Hatanın kullanıcıya gösterilecek iletisi."""
    if isinstance(error, SiteError):
        return error.message
    return message('error.system', error=str(error))


class Gateway:
    """Bağlı cihazlara robotun durumunu dağıtır, komutlarını uygular."""

    def __init__(self, library, link, pin, site='', web=None):
        self.library = library
        self.link = link
        self.pin = pin
        # Arayüz sayfalarının klasörü. --symlink-install dosyaları kısayol yapar, Tornado ise
        # klasörün dışını gösteren kısayolu sunmaz; asılları nerede duruyorsa orası sunulur
        self.web = web and (web / 'index.html').resolve().parent
        self.site = site            # robotun bulunduğu depo; harita taranırken boş
        self.clients = set()        # PIN'i doğru giren cihazlar
        self.failures = {}          # adres -> yanlış PIN zamanları
        self.status = dict(NO_STATUS)
        self.path = []
        self.pose = None
        self.pose_time = 0.0
        self.scan_map = None        # taranan haritanın son hali
        self.scan_map_sent = None   # cihazlara son gönderilen hali
        self.scan_map_time = 0.0
        # Başlat ve durdur iki ayrı servistir; geliş sıraları korunsun
        self.robot_lock = asyncio.Lock()

    def application(self):
        # Ölü bağlantılar ping ile ayıklanır
        pages = [(r'/(.*)', Page, {'path': str(self.web), 'default_filename': 'index.html'})]
        return Application(
            [('/ws', Client, {'gateway': self}), ('/sites', Upload, {'gateway': self}),
             *(pages if self.web else [])],
            websocket_ping_interval=10, websocket_max_message_size=256 * 1024)

    # Robottan gelenler

    def on_status(self, msg):
        before = self.starts_loaded()
        self.status = {
            'connected': True, 'state': STATES.get(msg.state, 'idle'), 'site': msg.site,
            'mission': msg.mission, 'step': msg.step, 'resume_step': msg.resume_step,
            'round': msg.round, 'loaded': msg.loaded, 'scanning': msg.scanning,
            'previous_site': msg.previous_site,
            'message': json.loads(msg.message) if msg.message else None}
        if not msg.scanning:
            self.scan_map = self.scan_map_sent = None
        site = '' if msg.scanning else msg.site or self.site
        if site != self.site:
            self.site = site
            self.broadcast_sites()
        self.broadcast('status', self.status)
        if self.status['state'] != 'running':
            self.set_path([])
        if before != self.starts_loaded():
            self.refresh()

    def on_path(self, msg):
        if self.status['state'] == 'running':
            self.set_path([[round(p.pose.position.x, 2), round(p.pose.position.y, 2)]
                           for p in msg.poses[::3] + msg.poses[-1:]])

    def on_map(self, grid):
        # Depodayken /map deponun kendi haritasıdır. SLAM ise her saniye yeniden yayınlar
        if self.status['scanning'] and grid.data:
            self.scan_map = ScanMap(grid)

    def on_scan(self, points):
        self.broadcast('scan', {'points': points})

    def on_camera(self, picture):
        self.broadcast('camera', {'jpeg': base64.b64encode(picture).decode('ascii')})

    def set_path(self, path):
        if path != self.path:
            self.path = path
            self.broadcast('path', {'points': path})

    def poll(self):
        """Saniyede birkaç kez çağrılır: konum ve görev yürütücünün varlığı."""
        connected = self.link.connected()
        if connected != self.status['connected']:
            before = self.starts_loaded()
            self.status = {**(self.status if connected else NO_STATUS), 'connected': connected,
                           'scanning': self.status['scanning'],
                           'previous_site': self.status['previous_site']}
            self.broadcast('status', self.status)
            if not connected:
                self.set_path([])
            if before != self.starts_loaded():
                self.refresh()
        pose = self.link.robot_pose()
        pose = pose and [round(value, 3) for value in pose]
        now = time.monotonic()
        if pose != self.pose or now - self.pose_time >= HEARTBEAT:
            self.pose, self.pose_time = pose, now
            self.broadcast('robot', self.robot_view())
        if self.scan_map is not self.scan_map_sent and now - self.scan_map_time >= MAP_PERIOD:
            changed = not self.scan_map.same_as(self.scan_map_sent)
            self.scan_map_sent = self.scan_map
            if changed:
                self.scan_map_time = now
                message = self.scan_map_message()
                for client in self.clients:
                    if not client.site:
                        client.send('map', message)

    def robot_view(self):
        return {'pose': self.pose and dict(zip(('x', 'y', 'yaw'), self.pose)),
                'time': round(time.monotonic(), 2)}

    def starts_loaded(self):
        """Şimdi başlatılacak görev yükle mi başlar; çalışırken yük o görevindir."""
        return self.status['loaded'] and self.status['state'] != 'running'

    # Cihazlara gidenler

    def broadcast(self, kind, data):
        message = encode(kind, data)
        for client in self.clients:
            if kind not in SENSORS or kind in client.watching:
                client.send(kind, message)

    def update_sensors(self):
        """Robotta, bağlı cihazlardan en az birinin baktığı algılayıcıları açık tutar."""
        self.link.watch(set().union(*(client.watching for client in self.clients)))

    def leave(self, client):
        self.clients.discard(client)
        if client.watching:
            self.update_sensors()

    def refresh(self, site=None):
        """Depoyu, onu açmış cihazlara yeniden gönderir. site verilmezse her depo için."""
        for name in {c.site for c in self.clients if c.site and site in (None, c.site)}:
            try:
                kind, data = 'site', self.library.view(name, self.starts_loaded())
            except (SiteError, OSError) as error:
                kind, data = 'notice', {'message': reason(error)}
            message = encode(kind, data)
            for client in self.clients:
                if client.site == name:
                    client.send(kind, message)

    # Cihazlardan gelenler

    def check_pin(self, address, pin):
        now = time.monotonic()
        recent = [t for t in self.failures.get(address, []) if now - t < 60]
        if len(recent) >= MAX_FAILURES:
            raise SiteError('error.too_many_pins')
        if not hmac.compare_digest(pin.encode(errors='replace'), self.pin.encode()):
            self.failures[address] = [*recent, now]
            raise SiteError('error.wrong_pin')
        self.failures.pop(address, None)

    def welcome(self, client):
        """Yeni cihaza her şeyi gönderir ve robotun bulunduğu depoyu açar."""
        self.clients.add(client)
        client.send('sites', self.sites_message())
        client.send('status', encode('status', self.status))
        client.send('robot', encode('robot', self.robot_view()))
        client.send('path', encode('path', {'points': self.path}))
        try:
            self.open_site(client)
        except (SiteError, OSError) as error:
            client.send('notice', encode('notice', {'message': reason(error)}))

    def sites_message(self):
        return encode('sites', {'sites': self.library.sites(), 'robot_site': self.site})

    def scan_map_message(self):
        return encode('map', {'site': '', **self.scan_map.as_dict()})

    def broadcast_sites(self):
        for client in self.clients:
            client.send('sites', self.sites_message())

    def create_site(self, *arguments):
        name = self.library.create_site(*arguments)
        self.broadcast_sites()
        return name

    def save_scan(self, name):
        """Taranan haritayı yeni depo yapar."""
        if not self.status['connected']:
            raise SiteError('error.runner_offline')     # depoya geçirecek olan o
        if not self.status['scanning']:
            raise SiteError('error.not_scanning')
        if self.scan_map is None:
            raise SiteError('error.no_scan_map')
        # Sonraki açılışta sahne aynı kurulsun: raflar taranırken yerindeydi
        simulation = {'world': self.link.world} if self.link.world else {}
        previous = self.status['previous_site']
        if previous and (racks := Site(self.library.root, previous).simulation.get('racks')):
            simulation['racks'] = racks
        return self.create_site(name, *self.scan_map.files(), simulation)

    def open_site(self, client, name=''):
        """Ad verilmezse robotun bulunduğu yeri açar: taranan haritayı ya da depoyu."""
        if not name:
            if self.status['scanning']:
                client.site = ''
                if self.scan_map:
                    client.send('map', self.scan_map_message())
                return
            sites = self.library.sites()
            name = self.site if self.site in sites else next(iter(sites), '')
            if not name:
                return
        site_map = encode('map', self.library.map_view(name))
        view = encode('site', self.library.view(name, self.starts_loaded()))
        client.site = name
        client.send('map', site_map)
        client.send('site', view)

    @staticmethod
    def check_age(command, limit):
        """
        Robotu hareket ettirecek komut taze mi.

        Takılan bağlantı düzelince eski komutlar topluca gelebilir; kullanıcı çoktan
        vazgeçmişken robot yola çıkmasın. Cihaz, robottan aldığı son zamanı geri yollar.
        """
        if not 0 <= time.monotonic() - number(command, 'time') + 0.01 <= limit:
            raise SiteError('error.too_late')

    def check_manual(self):
        if not self.status['connected']:
            raise SiteError('error.runner_offline')
        if self.status['state'] == 'running':
            raise SiteError('error.exploring' if self.status['scanning']
                            else 'error.driving_during_mission')

    async def run(self, client, command):
        """Komutu uygular, sonucunu verir. Kullanıcıya gösterilecek hata SiteError'dır."""
        op = command.get('op')
        if op == 'open_site':
            self.open_site(client, text(command, 'site'))
        elif op == 'watch':
            sensors = command.get('sensors')
            if not isinstance(sensors, list) or any(s not in list(SENSORS) for s in sensors):
                raise SiteError('error.sensors_invalid')
            client.watching = set(sensors)
            self.update_sensors()
        elif op == 'start_scan':
            async with self.robot_lock:
                await self.link.set_scanning(True)
        elif op == 'explore':
            self.check_age(command, MAX_AGE)
            async with self.robot_lock:
                await self.link.explore()
        elif op == 'save_scan':
            async with self.robot_lock:
                name = self.save_scan(text(command, 'name'))
                await self.link.set_scanning(False, name)
            return name
        elif op == 'cancel_scan':
            async with self.robot_lock:
                await self.link.set_scanning(False)
        elif op == 'drive':
            speed, turn = number(command, 'speed'), number(command, 'turn')
            if speed or turn:       # durdurmak için hiçbir zaman geç değildir
                self.check_age(command, MAX_DRIVE_AGE)
                self.check_manual()
            self.link.drive(speed, turn)
        elif op == 'lift':
            up = command.get('up')
            if type(up) is not bool:
                raise SiteError('error.up_invalid')
            self.check_age(command, MAX_AGE)
            async with self.robot_lock:
                await self.link.lift(up)
        elif op == 'stop':
            async with self.robot_lock:
                await self.link.stop()
        elif op == 'start':
            step = command.get('step', 0)
            if type(step) is not int or not 0 <= step < 2 ** 31:
                raise SiteError('error.start_step_invalid')
            self.check_age(command, MAX_AGE)
            mission, site = text(command, 'mission'), client.site
            async with self.robot_lock:
                await self.link.start(site, mission, step)
        elif op == 'resume':
            self.check_age(command, MAX_AGE)
            async with self.robot_lock:
                if self.status['resume_step'] < 0:
                    raise SiteError('error.nothing_to_resume')
                await self.link.start(
                    self.status['site'], self.status['mission'], self.status['resume_step'])
        elif isinstance(op, str) and op in self.library.edits:
            if not client.site:
                raise SiteError('error.no_site_open')
            result = self.library.edit(client.site, command)
            self.refresh(client.site)
            return result
        else:
            raise SiteError('error.unknown_command', op=str(op))
        return None


class Client(WebSocketHandler):
    """
    Bağlı bir cihaz.

    Gönderilecekler türüne göre tutulur: bağlantı yavaşsa eski konumlar birikmez,
    yalnızca en yenisi gider.
    """

    def initialize(self, gateway):
        self.gateway = gateway
        self.site = ''          # cihazda açık olan depo
        self.watching = set()   # cihazın baktığı algılayıcılar
        self.outbox = {}        # tür -> en yeni ileti
        self.waiting = asyncio.Event()
        self.reply_ids = itertools.count()
        self.tasks = set()

    def open(self):
        self.set_nodelay(True)
        self.login_timer = asyncio.get_running_loop().call_later(LOGIN_TIMEOUT, self.close)
        self.launch(self.write_outbox())

    def on_close(self):
        self.login_timer.cancel()
        self.gateway.leave(self)
        self.waiting.set()

    def launch(self, coroutine):
        task = asyncio.get_running_loop().create_task(coroutine)
        self.tasks.add(task)
        task.add_done_callback(self.tasks.discard)

    def send(self, key, message):
        self.outbox[key] = message
        self.waiting.set()

    async def write_outbox(self):
        try:
            while self.ws_connection is not None:
                await self.waiting.wait()
                self.waiting.clear()
                while self.outbox:
                    await self.write_message(self.outbox.pop(next(iter(self.outbox))))
        except WebSocketClosedError:
            pass

    def on_message(self, received):
        try:
            command = json.loads(received)
        except (ValueError, RecursionError):
            command = None
        if not isinstance(command, dict):
            self.reply(None, error=message('error.not_json'))
        elif self in self.gateway.clients:
            # Beklemeden sıradaki iletiye geç: durdur, başlat'ın yanıtını beklemesin
            self.launch(self.run(command))
        else:
            self.login(command)

    def login(self, command):
        try:
            if command.get('op') != 'login':
                raise SiteError('error.pin_required')
            self.gateway.check_pin(self.request.remote_ip, text(command, 'pin'))
        except SiteError as error:
            self.reply(command.get('id'), error=error.message)
            return
        self.login_timer.cancel()
        self.reply(command.get('id'), {'protocol': PROTOCOL})
        self.gateway.welcome(self)

    async def run(self, command):
        try:
            result = await self.gateway.run(self, command)
        except (SiteError, OSError) as error:
            self.reply(command.get('id'), error=reason(error))
        else:
            self.reply(command.get('id'), result)

    def reply(self, request_id, result=None, error=None):
        data = {'id': request_id, 'ok': error is None}
        data.update({'result': result} if error is None else {'message': error})
        self.send(('reply', next(self.reply_ids)), encode('reply', data))


@stream_request_body
class Upload(RequestHandler):
    """
    Yeni depo: name, map (.yaml) ve image alanlı form.

    Harita büyük olabilir. WebSocket'ten gelse arkasındaki durdur komutunu bekletirdi.
    """

    def initialize(self, gateway):
        self.gateway = gateway
        self.body = bytearray()

    def prepare(self):
        try:
            self.gateway.check_pin(
                self.request.remote_ip, unquote(self.request.headers.get('X-Pin', '')))
        except SiteError as error:
            self.refuse(403, error.message)

    def data_received(self, chunk):
        self.body += chunk

    def post(self):
        fields, files = {}, {}
        parse_body_arguments(
            self.request.headers.get('Content-Type', ''), bytes(self.body), fields, files)
        try:
            name = fields['name'][0].decode()
            map_file, image = files['map'][0], files['image'][0]
        except (KeyError, UnicodeDecodeError):
            self.refuse(400, message('error.upload_incomplete'))
            return
        try:
            self.write({'result': self.gateway.create_site(
                name, map_file['body'], image['body'], image['filename'])})
        except (SiteError, OSError) as error:
            self.refuse(400, reason(error))

    def refuse(self, status, content):
        self.set_status(status)
        self.finish({'message': content})


class Page(StaticFileHandler):
    """Arayüz sayfaları."""

    def set_extra_headers(self, _):
        # Robot güncellenince cihazda eski sürüm kalmasın
        self.set_header('Cache-Control', 'no-cache')
