"""Gateway'in ROS bağlantısı: robotun yeri, rota, görev durumu ve komutlar."""

import asyncio
import math
import threading
import time

from kasva_control.missions import SiteError
from kasva_interfaces.msg import MissionStatus
from kasva_interfaces.srv import StartMission
from nav_msgs.msg import Path
from rclpy.executors import SingleThreadedExecutor
from rclpy.node import Node
from rclpy.qos import DurabilityPolicy, QoSProfile
from rclpy.time import Time
from std_srvs.srv import Trigger
from tf2_ros import Buffer, TransformException, TransformListener

REPLY_TIMEOUT = 5.0     # s


class RosLink(Node):
    """
    ROS'u kendi iş parçacığında dinler, olayları asyncio döngüsüne aktarır.

    Aynı iş parçacığında sürekli yoklamak robot dururken bile işlemciyi yoruyordu.
    """

    def __init__(self):
        super().__init__('gateway')
        self.sites_dir = self.declare_parameter('sites_dir', '').value
        self.site = self.declare_parameter('site', '').value
        self.port = self.declare_parameter('port', 8080).value
        self.pin = self.declare_parameter('pin', '').value
        self.last_stamp = None
        self.last_change = 0.0
        self.tf_buffer = Buffer()
        self.tf_listener = TransformListener(self.tf_buffer, self)
        self.start_client = self.create_client(StartMission, 'mission/start')
        self.stop_client = self.create_client(Trigger, 'mission/stop')
        self.executor_ = SingleThreadedExecutor()
        self.executor_.add_node(self)
        self.thread = threading.Thread(target=self.executor_.spin, daemon=True)

    def listen(self, on_status, on_path):
        """Dinlemeye başlar. Geri çağrılar, bunu çağıran asyncio döngüsünde çalışır."""
        loop = asyncio.get_running_loop()
        self.create_subscription(
            MissionStatus, 'mission/status',
            lambda msg: loop.call_soon_threadsafe(on_status, msg),
            QoSProfile(depth=1, durability=DurabilityPolicy.TRANSIENT_LOCAL))
        self.create_subscription(
            Path, 'plan', lambda msg: loop.call_soon_threadsafe(on_path, msg), 1)
        self.thread.start()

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
        t, q = tf.transform.translation, tf.transform.rotation
        return t.x, t.y, 2 * math.atan2(q.z, q.w)

    async def start(self, site, mission, step):
        await self.call(self.start_client, StartMission.Request(
            site=site, mission=mission, start_step=step))

    async def stop(self):
        await self.call(self.stop_client, Trigger.Request())

    async def call(self, client, request):
        """Yanıtı bekler; robot kabul etmezse SiteError verir."""
        if not client.service_is_ready():
            raise SiteError('Görev yürütücü çalışmıyor')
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
            raise SiteError('Robot yanıt vermedi') from None
        if not result.success:
            raise SiteError(result.message)

    def close(self):
        self.executor_.shutdown()
        if self.thread.is_alive():
            self.thread.join()
        self.destroy_node()
