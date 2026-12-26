"""
360 derecelik ham taramadan güvenilir kısmı ayırıp /scan olarak yayınlar.

Lidar gövdedeki yarığın içindedir, arkaya bakan ışınlar robotun kendi içine çarpar. Taşınan rafın
ön ayakları da görüş alanındadır; silinmezse robot kendi yükünü engel sanır.
"""

import math

import numpy as np
from rclpy.node import Node
from rclpy.qos import qos_profile_sensor_data
from rclpy.time import Time
from sensor_msgs.msg import JointState, LaserScan
from tf2_ros import Buffer, TransformException, TransformListener

from .geometry import transform, wrap
from .node_runner import run
from .rack import LEG_RADIUS, LEGS

# Raf robotun üstünde birkaç santimetre kaymış olabilir
LEG_REACH = LEG_RADIUS + 0.055      # m, ayağın merkezinden bu kadar yakını silinir
LIFTED = 0.02                       # m, asansör bundan yukarıdaysa raf taşınıyor olabilir


def crop(angle_min, angle_increment, count, field_of_view):
    """
    Önü ortalayan field_of_view (rad) içindeki ışınların sırasını ve açılarını verir.

    Lidar turuna 0'dan da -pi'den de başlayabilir, iki yöne de dönebilir. Sonuç hep sağdan soladır.
    """
    # Tam arkaya düşen ışın yuvarlamayla iki uca da gidebilir, zaten kırpılır
    angles = wrap(angle_min + angle_increment * np.arange(count))
    order = np.argsort(angles)
    order = order[np.abs(angles[order]) <= field_of_view / 2 + 1e-6]
    return order, angles[order]


def on_carried_rack(ranges, angles, lidar):
    """Taşınan rafın ayaklarına çarpan ışınlar. lidar: base_footprint çerçevesindeki yeri."""
    reach = np.where(np.isfinite(ranges), ranges, 0.0)
    points = transform(
        np.column_stack([reach * np.cos(angles), reach * np.sin(angles)]), *lidar)
    distance = np.linalg.norm(points[:, None] - LEGS[None], axis=2).min(axis=1)
    return np.isfinite(ranges) & (distance < LEG_REACH)


class ScanFilter(Node):

    def __init__(self):
        super().__init__('scan_filter')
        self.field_of_view = math.radians(self.declare_parameter('field_of_view', 230.0).value)
        self.lift = 0.0
        self.lidar = None       # lidarın base_footprint'teki yeri (x, y, yaw), değişmez
        self.tf_buffer = Buffer()
        self.tf_listener = TransformListener(self.tf_buffer, self)
        self.publisher = self.create_publisher(LaserScan, 'scan', 10)
        self.create_subscription(JointState, 'joint_states', self.on_joints, 10)
        self.create_subscription(LaserScan, 'scan_raw', self.on_scan, qos_profile_sensor_data)

    def on_joints(self, msg):
        if 'lift_joint' in msg.name:
            self.lift = msg.position[msg.name.index('lift_joint')]

    def on_scan(self, msg):
        if self.lidar is None and not self.find_lidar(msg.header.frame_id):
            return
        order, angles = crop(
            msg.angle_min, msg.angle_increment, len(msg.ranges), self.field_of_view)
        if len(order) < 2:
            return
        ranges = np.asarray(msg.ranges, dtype=np.float32)[order]
        if self.lift > LIFTED:
            # NaN: ölçüm yok. inf olsaydı orası boş sayılırdı
            ranges[on_carried_rack(ranges, angles, self.lidar)] = math.nan
        if len(msg.intensities) == len(msg.ranges):
            msg.intensities = np.asarray(msg.intensities, dtype=np.float32)[order].tolist()
        msg.ranges = ranges.tolist()
        msg.angle_min, msg.angle_max = float(angles[0]), float(angles[-1])
        msg.angle_increment = abs(msg.angle_increment)
        msg.time_increment = 0.0    # ışınların sırası değişmiş olabilir
        self.publisher.publish(msg)

    def find_lidar(self, frame):
        try:
            tf = self.tf_buffer.lookup_transform('base_footprint', frame, Time()).transform
        except TransformException:
            return False
        q = tf.rotation
        yaw = math.atan2(2 * (q.w * q.z + q.x * q.y), 1 - 2 * (q.y * q.y + q.z * q.z))
        self.lidar = tf.translation.x, tf.translation.y, yaw
        self.tf_listener.unregister()
        return True

    def stop(self):
        """Robotu sürmez, kapanırken yapacağı bir şey yok."""


def main():
    run(ScanFilter)
