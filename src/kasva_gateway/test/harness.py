"""Testlerin ortak düzeneği: gerçek gateway, sahte görev yürütücü."""

import asyncio
import io
import json
import math
import os
from pathlib import Path as File

os.environ['ROS_DOMAIN_ID'] = '96'    # açık bir simülasyona bağlanmasın

from geometry_msgs.msg import PoseStamped, TransformStamped, Twist  # noqa: E402
from kasva_control.messages import message, to_json  # noqa: E402
from kasva_gateway import server  # noqa: E402
from kasva_gateway.library import Library  # noqa: E402
from kasva_gateway.ros_link import RosLink  # noqa: E402
from kasva_interfaces.msg import MissionStatus  # noqa: E402
from kasva_interfaces.srv import SetScanning, StartMission  # noqa: E402
from nav_msgs.msg import OccupancyGrid, Path  # noqa: E402
from PIL import Image  # noqa: E402
import rclpy  # noqa: E402
from rclpy.node import Node  # noqa: E402
from rclpy.qos import DurabilityPolicy, QoSProfile  # noqa: E402
from sensor_msgs.msg import CompressedImage, LaserScan  # noqa: E402
from std_srvs.srv import SetBool, Trigger  # noqa: E402
from tf2_ros import TransformBroadcaster  # noqa: E402
from tornado.httpserver import HTTPServer  # noqa: E402
from tornado.ioloop import PeriodicCallback  # noqa: E402
from tornado.testing import bind_unused_port  # noqa: E402
from tornado.websocket import websocket_connect  # noqa: E402

PIN = '012345'
REFUSAL = message('error.lift_moving')
WEB = File(__file__).resolve().parents[1] / 'web'


class FakeRunner(Node):
    """mission_runner'ın dışarıdan görünen yüzü."""

    def __init__(self):
        super().__init__('mission_runner')
        self.calls = []
        self.accept = True
        self.create_service(StartMission, 'mission/start', self.on_start)
        self.create_service(Trigger, 'mission/stop', self.on_stop)
        latched = QoSProfile(depth=1, durability=DurabilityPolicy.TRANSIENT_LOCAL)
        self.status_pub = self.create_publisher(MissionStatus, 'mission/status', latched)
        self.map_pub = self.create_publisher(OccupancyGrid, 'map', latched)
        self.path_pub = self.create_publisher(Path, 'plan', 1)
        self.driven = []        # elle sürüş komutları: (hız, dönüş)
        self.create_subscription(
            Twist, 'manual/cmd_vel',
            lambda msg: self.driven.append((msg.linear.x, msg.angular.z)), 10)
        self.create_service(SetBool, 'manual/lift', self.on_lift)
        self.create_service(SetScanning, 'mission/scan', self.on_set_scanning)
        self.create_service(Trigger, 'mission/explore', self.on_explore)
        self.scan_pub = self.create_publisher(LaserScan, 'scan', 1)
        self.camera_pub = self.create_publisher(
            CompressedImage, 'camera/image_raw/compressed', 1)
        self.tf = TransformBroadcaster(self)
        self.report()

    def on_start(self, request, response):
        self.calls.append(('start', request.site, request.mission, request.start_step))
        response.success = self.accept
        response.message = '' if self.accept else to_json(REFUSAL)
        return response

    def on_stop(self, _, response):
        self.calls.append(('stop',))
        response.success = True
        return response

    def on_lift(self, request, response):
        self.calls.append(('lift', request.data))
        response.success = self.accept
        response.message = '' if self.accept else to_json(REFUSAL)
        return response

    def on_set_scanning(self, request, response):
        """Geçişi hemen bitirir: taramaya, verilen depoya ya da öncekine."""
        self.calls.append(('scan', request.scan, request.site))
        response.success = self.accept
        if not self.accept:
            response.message = to_json(REFUSAL)
        elif request.scan:
            self.scan(previous='depo')
        else:
            self.report(site=request.site or 'depo')
        return response

    def on_explore(self, _, response):
        self.calls.append(('explore',))
        response.success = self.accept
        response.message = '' if self.accept else to_json(REFUSAL)
        return response

    def see(self, *ranges):
        """Robotun önünden soluna doğru, 90 derece arayla uzaklıklar."""
        scan = LaserScan(angle_min=0.0, angle_increment=math.pi / 2,
                         range_min=0.1, range_max=10.0, ranges=ranges)
        scan.header.frame_id = 'base_footprint'
        self.scan_pub.publish(scan)

    def film(self, color):
        data = io.BytesIO()
        Image.new('RGB', (32, 24), color).save(data, 'JPEG')
        self.camera_pub.publish(CompressedImage(format='jpeg', data=data.getvalue()))

    def report(self, code='runner.idle', values=None, **fields):
        fields['message'] = to_json(message(code, **(values or {})))
        self.status_pub.publish(MissionStatus(
            **{'site': 'depo', 'step': -1, 'resume_step': -1, **fields}))

    def scan(self, previous='', code='runner.scanning', **fields):
        """Harita taramaya geçer: robot hiçbir depoda değildir."""
        self.report(code, site='', scanning=True, previous_site=previous, **fields)

    def map(self, *rows, x=-1.0, y=-2.0):
        """SLAM'in haritası. İlk satır en küçük y'dir; -1 bilinmiyor, 0 boş, 100 dolu."""
        grid = OccupancyGrid(data=[cell for row in rows for cell in row])
        grid.info.resolution = 0.05
        grid.info.height, grid.info.width = len(rows), len(rows[0])
        grid.info.origin.position.x, grid.info.origin.position.y = x, y
        self.map_pub.publish(grid)

    def move(self, x):
        tf = TransformStamped()
        tf.header.frame_id, tf.child_frame_id = 'map', 'base_footprint'
        tf.header.stamp = self.get_clock().now().to_msg()
        tf.transform.translation.x = x
        tf.transform.rotation.w = 1.0
        self.tf.sendTransform(tf)

    def plan(self, *points):
        path = Path()
        for x, y in points:
            pose = PoseStamped()
            pose.pose.position.x, pose.pose.position.y = x, y
            path.poses.append(pose)
        self.path_pub.publish(path)


class Device:
    """Bağlanan telefon ya da bilgisayar."""

    def __init__(self, connection):
        self.connection = connection
        self.latest = {}    # tür -> son ileti
        self.count = 0

    async def read(self):
        data = await asyncio.wait_for(self.connection.read_message(), 5)
        if data is None:
            raise ConnectionError
        data = json.loads(data)
        self.latest[data['type']] = data
        return data

    async def until(self, condition):
        async with asyncio.timeout(5):
            while not condition(self.latest):
                await self.read()

    def write(self, op, **arguments):
        self.count += 1
        self.connection.write_message(json.dumps({'id': self.count, 'op': op, **arguments}))
        return self.count

    async def ask(self, op, **arguments):
        number = self.write(op, **arguments)
        while True:
            reply = await self.read()
            if reply['type'] == 'reply' and reply['id'] == number:
                return reply

    async def play(self, op, **arguments):
        """Robotu hareket ettiren komut; son duyulan zamanla."""
        return await self.ask(op, time=self.latest['robot']['time'], **arguments)

    async def login(self):
        assert (await self.ask('login', pin=PIN))['result'] == {'protocol': 2}
        await self.until(lambda latest: 'site' in latest)


class Robot:
    """Gateway, sahte görev yürütücü ve bağlantı açma."""

    def __init__(self, link, runner, port):
        self.link, self.runner, self.port = link, runner, port

    async def device(self, login=True):
        device = Device(await websocket_connect(f'ws://127.0.0.1:{self.port}/ws'))
        if login:
            await device.login()
            await device.until(lambda latest: latest['status']['connected'])
        return device


def installed(folder):
    """Sayfaları --symlink-install gibi kısayollarla kurar."""
    web = folder / 'web'
    web.mkdir()
    for file in WEB.iterdir():
        (web / file.name).symlink_to(file)
    return web


def scenario(sites, test):
    """Eşzamansız testi robotla birlikte çalıştırır."""
    async def run():
        rclpy.init(args=['--ros-args', '-p', f'sites_dir:={sites}', '-p', 'site:=depo',
                         '-p', 'world:=obstacles'])
        link, runner = RosLink(), FakeRunner()
        link.executor_.add_node(runner)
        gateway = server.Gateway(Library(link.sites_dir), link, PIN, link.site, installed(sites.parent))
        link.listen(gateway.on_status, gateway.on_path, gateway.on_map, gateway.on_scan,
                    gateway.on_camera)
        http = HTTPServer(gateway.application())
        socket, port = bind_unused_port()
        http.add_sockets([socket])
        timer = PeriodicCallback(gateway.poll, 20)
        timer.start()
        try:
            await asyncio.wait_for(test(Robot(link, runner, port)), 40)
        finally:
            timer.stop()
            http.stop()
            await http.close_all_connections()
            link.close()
            runner.destroy_node()
            rclpy.try_shutdown()
    asyncio.run(run())
