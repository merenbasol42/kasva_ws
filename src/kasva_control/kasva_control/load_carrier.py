"""Yük rafını bir yerden alıp başka bir yere bırakan düğüm. Yolu Nav2 ile gider."""

import math

from action_msgs.msg import GoalStatus
from geometry_msgs.msg import Point32, Polygon, PoseStamped, Twist
from nav2_msgs.action import NavigateToPose
from nav_msgs.msg import Odometry
import numpy as np
from rclpy.action import ActionClient
from rclpy.node import Node
from rclpy.qos import qos_profile_sensor_data
from rclpy.time import Time
from sensor_msgs.msg import JointState, LaserScan
from std_msgs.msg import Float64
from tf2_ros import Buffer, TransformException, TransformListener

from .heading_planner import inverse_transform, scan_to_points, transform
from .node_runner import run
from .rack import compose, fit_rack, is_blocked, LEG_RADIUS, line_command, push_back


class MissionError(Exception):
    """Görev sürdürülemiyor."""


def yaw_of(q):
    return math.atan2(2 * (q.w * q.z + q.x * q.y), 1 - 2 * (q.y * q.y + q.z * q.z))


class LoadCarrier(Node):
    """
    Görevi adım adım yürütür.

    Adımlar üreteçtir (generator): her yield'de zamanlayıcının bir sonraki
    çağrısı beklenir, bu sırada düğüm konuları dinlemeye devam eder.
    """

    def __init__(self):
        super().__init__('load_carrier')
        self.pickup = self.declare_station('pickup', [9.3, 2.6, 0.0])
        self.dropoff = self.declare_station('dropoff', [1.0, -2.6, math.pi])
        self.loop = self.declare_parameter('loop', False).value
        self.approach = self.declare_parameter('approach_distance', 1.5).value
        self.dock_speed = self.declare_parameter('dock_speed', 0.2).value
        self.lift_height = self.declare_parameter('lift_height', 0.12).value
        self.nav_attempts = self.declare_parameter('nav_attempts', 3).value
        self.data_timeout = self.declare_parameter('data_timeout', 0.5).value
        self.footprint = self.declare_footprint('footprint')
        self.loaded_footprint = self.declare_footprint('loaded_footprint')

        self.loaded = False
        self.pose = None            # (x, y, yaw), odom çerçevesinde
        self.odom_time = None
        self.points = None          # engeller, base_footprint çerçevesinde
        self.leg_points = None      # aynı noktalar, ayağın merkezine itilmiş
        self.scan_time = None
        self.lift = None            # m, asansörün yüksekliği
        self.goal_handle = None

        self.tf_buffer = Buffer()
        self.tf_listener = TransformListener(self.tf_buffer, self)
        self.navigator = ActionClient(self, NavigateToPose, 'navigate_to_pose')
        self.cmd_pub = self.create_publisher(Twist, 'cmd_vel', 10)
        self.lift_pub = self.create_publisher(Float64, 'lift/position', 10)
        self.footprint_pubs = [
            self.create_publisher(Polygon, f'{name}_costmap/footprint', 10)
            for name in ('local', 'global')]
        self.create_subscription(
            LaserScan, 'scan', self.on_scan, qos_profile_sensor_data)
        self.create_subscription(Odometry, 'odom', self.on_odom, 10)
        self.create_subscription(JointState, 'joint_states', self.on_joints, 10)
        self.mission = self.run_mission()
        self.create_timer(0.05, self.update)
        # Nav2 geç açılsa ya da yeniden başlasa da güncel sınırı alsın
        self.create_timer(1.0, self.publish_footprint)

    def declare_station(self, name, default):
        value = self.declare_parameter(name, default).value
        if len(value) != 3:
            raise ValueError(f'{name} [x, y, yaw] biçiminde olmalı')
        return tuple(value)

    def declare_footprint(self, name):
        value = self.declare_parameter(name, [0.41, 0.28, -0.41, 0.28, -0.41, -0.28,
                                              0.41, -0.28]).value
        if len(value) < 6 or len(value) % 2:
            raise ValueError(f'{name} [x1, y1, x2, y2, ...] biçiminde olmalı')
        return list(zip(value[::2], value[1::2]))

    # Gelen veriler

    def on_scan(self, msg):
        lidar = self.lookup('base_footprint', msg.header.frame_id)
        if lidar is None:
            return
        seen = scan_to_points(
            msg.ranges, msg.angle_min, msg.angle_increment, msg.range_min, msg.range_max)
        self.points = transform(seen, *lidar)
        self.leg_points = transform(push_back(seen, LEG_RADIUS), *lidar)
        self.scan_time = self.get_clock().now()

    def on_odom(self, msg):
        p = msg.pose.pose
        self.pose = (p.position.x, p.position.y, yaw_of(p.orientation))
        self.odom_time = self.get_clock().now()

    def on_joints(self, msg):
        if 'lift_joint' in msg.name:
            self.lift = msg.position[msg.name.index('lift_joint')]

    def lookup(self, target, source):
        try:
            tf = self.tf_buffer.lookup_transform(target, source, Time()).transform
        except TransformException:
            return None
        return tf.translation.x, tf.translation.y, yaw_of(tf.rotation)

    # Görev

    def update(self):
        if self.mission is None:
            return
        try:
            next(self.mission)
        except StopIteration:
            self.mission = None
        except MissionError as error:
            self.stop()
            self.mission = None
            self.get_logger().error(f'Görev durdu: {error}')

    def run_mission(self):
        self.get_logger().info('Konum ve sensör verisi bekleniyor')
        while (self.pose is None or self.points is None or self.lift is None
               or self.lookup('map', 'odom') is None
               or not self.navigator.server_is_ready()):
            yield
        source, target = self.pickup, self.dropoff
        while True:
            yield from self.pick_up(source)
            yield from self.put_down(target)
            if not self.loop:
                break
            source, target = target, source
        self.get_logger().info('Görev tamamlandı')

    def pick_up(self, station):
        yield from self.move_lift(0.0)
        self.get_logger().info('Yükün önüne gidiliyor')
        yield from self.navigate(station)
        rack = yield from self.find_rack(station)
        self.get_logger().info('Raf bulundu, altına giriliyor')
        yield from self.drive_to(rack)
        yield from self.move_lift(self.lift_height)
        self.loaded = True
        self.publish_footprint()
        self.get_logger().info('Yük alındı')
        yield from self.back_out(rack)

    def put_down(self, station):
        self.get_logger().info('Yük bırakma yerine götürülüyor')
        yield from self.navigate(station)
        yield from self.wait(0.5)
        target = self.to_odom(station)
        yield from self.drive_to(target)
        yield from self.move_lift(0.0)
        self.get_logger().info('Yük bırakıldı')
        yield from self.back_out(target)
        self.loaded = False
        self.publish_footprint()

    # Adımlar

    def wait(self, seconds):
        start = self.get_clock().now()
        while self.age(start) < seconds:
            yield

    def navigate(self, station):
        """Nav2 ile istasyonun approach_distance kadar önüne gider."""
        x, y, yaw = compose(station, (-self.approach, 0.0, 0.0))
        goal = NavigateToPose.Goal()
        goal.pose = PoseStamped()
        goal.pose.header.frame_id = 'map'
        goal.pose.pose.position.x, goal.pose.pose.position.y = x, y
        goal.pose.pose.orientation.z = math.sin(yaw / 2)
        goal.pose.pose.orientation.w = math.cos(yaw / 2)
        failures = 0
        while failures < self.nav_attempts:
            sending = self.navigator.send_goal_async(goal)
            while not sending.done():
                yield
            handle = sending.result()
            if not handle.accepted:
                # Nav2 henüz etkinleşmedi
                yield from self.wait(1.0)
                continue
            self.goal_handle = handle
            result = handle.get_result_async()
            while not result.done():
                yield
            self.goal_handle = None
            if result.result().status == GoalStatus.STATUS_SUCCEEDED:
                return
            failures += 1
            self.get_logger().warning(f'Nav2 hedefe gidemedi ({failures}. deneme)')
            yield from self.wait(2.0)
        raise MissionError('Nav2 hedefe ulaşamadı')

    def find_rack(self, station):
        """Dururken bir saniye tarama toplar ve rafın odom'daki konumunu bulur."""
        yield from self.wait(0.5)
        samples, last, start = [], self.scan_time, self.get_clock().now()
        while self.age(start) < 1.0:
            if self.scan_time != last:
                last = self.scan_time
                samples.append(transform(self.leg_points, *self.pose))
            yield
        points = np.vstack(samples) if samples else np.empty((0, 2))
        rack = fit_rack(points, self.to_odom(station))
        if rack is None:
            raise MissionError('raf yerinde görünmüyor')
        return rack

    def drive_to(self, target):
        """Lidarla önünü kollayarak düz bir çizgide target'a (odom) gider."""
        half_width = 0.45 if self.loaded else 0.30
        blocked = False
        while True:
            if self.data_is_old():
                self.stop()
                yield
                continue
            speed, turn, remaining = line_command(self.pose, target, self.dock_speed)
            if remaining < 0.005:
                break
            was_blocked, blocked = blocked, is_blocked(self.points, half_width, 0.32, 0.65)
            if blocked:
                speed = turn = 0.0
                if not was_blocked:
                    self.get_logger().warning('Yanaşma yolunda engel var, bekleniyor')
            self.drive(speed, turn)
            yield
        self.stop()
        yield from self.wait(0.5)

    def back_out(self, station):
        """Geldiği çizgiden geri çıkar. Lidar arkayı görmez; yol az önce boştu."""
        target = compose(station, (-self.approach, 0.0, 0.0))
        while True:
            if self.data_is_old():
                self.stop()
                yield
                continue
            speed, turn, remaining = line_command(
                self.pose, target, self.dock_speed, reverse=True)
            if remaining < 0.02:
                break
            self.drive(speed, turn)
            yield
        self.stop()
        yield from self.wait(0.5)

    def move_lift(self, height):
        start = self.get_clock().now()
        while abs(self.lift - height) > 0.004:
            if self.age(start) > 15.0:
                raise MissionError(f'asansör {height:.2f} m yüksekliğe gelmedi')
            self.lift_pub.publish(Float64(data=height))
            yield
        yield from self.wait(0.5)

    # Yardımcılar

    def to_odom(self, station):
        """Haritadaki konumu, konum düzeltmelerinin sıçratmadığı odom'a çevirir."""
        x, y, yaw = self.lookup('map', 'odom')
        px, py = inverse_transform(np.array([station[:2]]), x, y, yaw)[0]
        return float(px), float(py), station[2] - yaw

    def age(self, stamp):
        return (self.get_clock().now() - stamp).nanoseconds * 1e-9

    def data_is_old(self):
        return max(self.age(self.odom_time), self.age(self.scan_time)) > self.data_timeout

    def publish_footprint(self):
        """Raf robottan geniştir; Nav2 yük varken dar yerlere girmesin."""
        corners = self.loaded_footprint if self.loaded else self.footprint
        msg = Polygon(points=[Point32(x=float(x), y=float(y)) for x, y in corners])
        for publisher in self.footprint_pubs:
            publisher.publish(msg)

    def drive(self, speed, turn):
        msg = Twist()
        msg.linear.x = float(speed)
        msg.angular.z = float(turn)
        self.cmd_pub.publish(msg)

    def stop(self):
        if self.goal_handle is not None:
            self.goal_handle.cancel_goal_async()
            self.goal_handle = None
        self.drive(0.0, 0.0)


def main():
    run(LoadCarrier)


if __name__ == '__main__':
    main()
