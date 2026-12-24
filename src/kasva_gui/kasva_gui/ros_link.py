"""Arayüzün ROS bağlantısı: robotun yeri, rota, görev durumu ve komutlar."""

import math
import time

from kasva_interfaces.msg import MissionStatus
from kasva_interfaces.srv import StartMission
from nav_msgs.msg import Path
from rclpy.executors import SingleThreadedExecutor
from rclpy.node import Node
from rclpy.qos import DurabilityPolicy, QoSProfile
from rclpy.time import Time
from std_srvs.srv import Trigger
from tf2_ros import Buffer, TransformException, TransformListener


class RosLink(Node):
    """Olayları geri çağrılarla bildirir. Qt'nin iş parçacığında çalışır."""

    def __init__(self, on_status, on_path, on_reply):
        super().__init__('mission_gui')
        self.sites_dir = self.declare_parameter('sites_dir', '').value
        self.site = self.declare_parameter('site', '').value
        self.on_reply = on_reply
        self.last_stamp = None
        self.last_change = 0.0
        self.tf_buffer = Buffer()
        self.tf_listener = TransformListener(self.tf_buffer, self)
        self.create_subscription(
            MissionStatus, 'mission/status', on_status,
            QoSProfile(depth=1, durability=DurabilityPolicy.TRANSIENT_LOCAL))
        self.create_subscription(Path, 'plan', on_path, 1)
        self.start_client = self.create_client(StartMission, 'mission/start')
        self.stop_client = self.create_client(Trigger, 'mission/stop')
        self.executor_ = SingleThreadedExecutor()
        self.executor_.add_node(self)

    def spin(self):
        """Bekleyen işleri yapar. Pencere donmasın diye çağrı başına sınırlıdır."""
        for _ in range(10):
            self.executor_.spin_once(timeout_sec=0)

    def connected(self):
        return self.start_client.service_is_ready()

    def robot_pose(self):
        """Robotun haritadaki yeri (x, y, yaw); bilinmiyorsa ya da eskiyse None."""
        try:
            tf = self.tf_buffer.lookup_transform('map', 'base_footprint', Time())
        except TransformException:
            return None
        # Yeni veri gelmiyorsa robot gitmiştir. Gerçek saatle ölçülür: simülasyon saatini
        # dinlemek saniyede 1000 ileti demek, arayüzü boşuna yorar
        stamp = Time.from_msg(tf.header.stamp).nanoseconds
        if stamp != self.last_stamp:
            self.last_stamp, self.last_change = stamp, time.monotonic()
        if time.monotonic() - self.last_change > 3.0:
            return None
        t, q = tf.transform.translation, tf.transform.rotation
        return t.x, t.y, 2 * math.atan2(q.z, q.w)

    def start(self, site, mission, step):
        request = StartMission.Request(site=site, mission=mission, start_step=step)
        self.call(self.start_client, request)

    def stop(self):
        self.call(self.stop_client, Trigger.Request())

    def call(self, client, request):
        if not client.service_is_ready():
            self.on_reply(False, 'Robota bağlı değil')
            return

        def done(future):
            reply = future.result()
            self.on_reply(reply.success, reply.message)
        client.call_async(request).add_done_callback(done)

    def close(self):
        self.executor_.shutdown()
        self.destroy_node()
