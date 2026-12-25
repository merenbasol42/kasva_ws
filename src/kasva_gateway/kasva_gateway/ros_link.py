"""Gateway'in ROS bağlantısı: robotun yeri, rota, görev durumu, harita, sensörler ve komutlar."""

import asyncio
import json
import math
import threading
import time

from geometry_msgs.msg import Twist
from kasva_control.heading_planner import scan_to_points, transform
from kasva_control.missions import SiteError
from kasva_interfaces.msg import MissionStatus
from kasva_interfaces.srv import SetScanning, StartMission
from nav_msgs.msg import OccupancyGrid, Path
from rclpy.executors import SingleThreadedExecutor
from rclpy.node import Node
from rclpy.qos import DurabilityPolicy, qos_profile_sensor_data, QoSProfile
from rclpy.time import Time
from sensor_msgs.msg import CompressedImage, LaserScan
from std_srvs.srv import SetBool, Trigger
from tf2_ros import Buffer, TransformException, TransformListener

REPLY_TIMEOUT = 5.0     # s
CAMERA_PERIOD = 0.06    # s, görüntüler bundan sık gönderilmez (saniyede 15)


def yaw_of(rotation):
    return 2 * math.atan2(rotation.z, rotation.w)


class RosLink(Node):
    """
    ROS'u kendi iş parçacığında dinler, olayları asyncio döngüsüne aktarır.

    Aynı iş parçacığında sürekli yoklamak robot dururken bile işlemciyi yoruyordu.
    """

    def __init__(self):
        super().__init__('gateway')
        self.sites_dir = self.declare_parameter('sites_dir', '').value
        self.site = self.declare_parameter('site', '').value
        self.world = self.declare_parameter('world', '').value  # Gazebo dünyası
        self.port = self.declare_parameter('port', 8080).value
        self.pin = self.declare_parameter('pin', '').value
        self.last_stamp = None
        self.last_change = 0.0
        self.tf_buffer = Buffer()
        self.tf_listener = TransformListener(self.tf_buffer, self)
        self.start_client = self.create_client(StartMission, 'mission/start')
        self.stop_client = self.create_client(Trigger, 'mission/stop')
        self.scan_client = self.create_client(SetScanning, 'mission/scan')
        self.explore_client = self.create_client(Trigger, 'mission/explore')
        self.lift_client = self.create_client(SetBool, 'manual/lift')
        self.drive_pub = self.create_publisher(Twist, 'manual/cmd_vel', 1)
        self.sensors = {}           # izlenen algılayıcı -> aboneliği
        self.last_picture = 0.0
        self.executor_ = SingleThreadedExecutor()
        self.executor_.add_node(self)
        self.thread = threading.Thread(target=self.executor_.spin, daemon=True)

    def listen(self, on_status, on_path, on_map, on_scan, on_camera):
        """Dinlemeye başlar. Geri çağrılar, bunu çağıran asyncio döngüsünde çalışır."""
        loop = asyncio.get_running_loop()
        self.on_scan = lambda points: loop.call_soon_threadsafe(on_scan, points)
        self.on_camera = lambda data: loop.call_soon_threadsafe(on_camera, data)
        latched = QoSProfile(depth=1, durability=DurabilityPolicy.TRANSIENT_LOCAL)
        self.create_subscription(
            MissionStatus, 'mission/status',
            lambda msg: loop.call_soon_threadsafe(on_status, msg), latched)
        self.create_subscription(
            OccupancyGrid, 'map', lambda msg: loop.call_soon_threadsafe(on_map, msg), latched)
        self.create_subscription(
            Path, 'plan', lambda msg: loop.call_soon_threadsafe(on_path, msg), 1)
        self.thread.start()

    def watch(self, wanted):
        """Yalnızca istenen algılayıcıları dinler; kimse bakmıyorken işlemci yorulmasın."""
        # Abonelikler, onları kullanan iş parçacığında değiştirilir
        self.executor_.create_task(self.set_sensors, frozenset(wanted))

    def set_sensors(self, wanted):
        kinds = {'scan': (LaserScan, 'scan', self.read_scan),
                 'camera': (CompressedImage, 'camera/image_raw/compressed', self.read_camera)}
        for kind in self.sensors.keys() - wanted:
            self.destroy_subscription(self.sensors.pop(kind))
        for kind in wanted - self.sensors.keys():
            self.sensors[kind] = self.create_subscription(*kinds[kind], qos_profile_sensor_data)

    def read_scan(self, msg):
        """Taramayı haritadaki noktalara çevirir; robotun yeri bilinmiyorsa atar."""
        for stamp in (Time.from_msg(msg.header.stamp), Time()):
            try:
                tf = self.tf_buffer.lookup_transform('map', msg.header.frame_id, stamp).transform
                break
            except TransformException:
                continue    # tarama, robotun o anki yerinden önce gelmiş olabilir
        else:
            return
        seen = scan_to_points(
            msg.ranges, msg.angle_min, msg.angle_increment, msg.range_min, msg.range_max)
        points = transform(seen, tf.translation.x, tf.translation.y, yaw_of(tf.rotation))
        self.on_scan(points.round(2).tolist())

    def read_camera(self, msg):
        now = time.monotonic()
        if now - self.last_picture < CAMERA_PERIOD:
            return
        self.last_picture = now
        self.on_camera(bytes(msg.data))

    def connected(self):
        return self.start_client.service_is_ready()

    def robot_pose(self):
        """Robotun haritadaki yeri (x, y, yaw); bilinmiyorsa ya da eskiyse None."""
        try:
            tf = self.tf_buffer.lookup_transform('map', 'base_footprint', Time())
        except TransformException:
            return None
        # Yeni veri gelmiyorsa yer artık bilinmiyordur. Gerçek saatle ölçülür:
        # simülasyon saatini dinlemek saniyede 1000 ileti demek
        stamp = Time.from_msg(tf.header.stamp).nanoseconds
        if stamp != self.last_stamp:
            self.last_stamp, self.last_change = stamp, time.monotonic()
        if time.monotonic() - self.last_change > 3.0:
            return None
        t = tf.transform.translation
        return t.x, t.y, yaw_of(tf.transform.rotation)

    def drive(self, speed, turn):
        msg = Twist()
        msg.linear.x, msg.angular.z = speed, turn
        self.drive_pub.publish(msg)

    async def lift(self, up):
        await self.call(self.lift_client, SetBool.Request(data=up))

    async def start(self, site, mission, step):
        await self.call(self.start_client, StartMission.Request(
            site=site, mission=mission, start_step=step))

    async def stop(self):
        await self.call(self.stop_client, Trigger.Request())

    async def set_scanning(self, scan, site=''):
        """Taramayı başlatır ya da bitirir; site boşsa taramadan önceki depoya dönülür."""
        await self.call(self.scan_client, SetScanning.Request(scan=scan, site=site))

    async def explore(self):
        """Taranan haritayı robot kendisi gezsin. stop ile durdurulur."""
        await self.call(self.explore_client, Trigger.Request())

    async def call(self, client, request):
        """Yanıtı bekler; robot kabul etmezse SiteError verir."""
        if not client.service_is_ready():
            raise SiteError('error.runner_offline')
        loop = asyncio.get_running_loop()
        reply = loop.create_future()

        def finish(result):
            if not reply.done():    # süre dolmuş olabilir
                reply.set_result(result)
        pending = client.call_async(request)
        pending.add_done_callback(
            lambda done: loop.call_soon_threadsafe(finish, done.result()))
        try:
            result = await asyncio.wait_for(reply, REPLY_TIMEOUT)
        except asyncio.TimeoutError:
            client.remove_pending_request(pending)
            raise SiteError('error.no_reply') from None
        if not result.success:
            reason = json.loads(result.message)
            raise SiteError(reason['code'], **reason['values'])

    def close(self):
        self.executor_.shutdown()
        if self.thread.is_alive():
            self.thread.join()
        self.destroy_node()
