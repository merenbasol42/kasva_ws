"""Engellerden kaçarak hedef noktalara giden düğüm."""

import math

from geometry_msgs.msg import PoseStamped, Twist
from nav_msgs.msg import Odometry
import numpy as np
from rclpy.node import Node
from rclpy.qos import qos_profile_sensor_data
from rclpy.time import Time
from sensor_msgs.msg import LaserScan
from tf2_ros import Buffer, TransformException, TransformListener
from visualization_msgs.msg import Marker

from .heading_planner import (
    choose_heading, inverse_transform, out_of_view, PlannerConfig, scan_to_points, transform,
    wrap)
from .node_runner import run


class ObstacleAvoider(Node):
    """Lidar ve odometriyi dinler, sıradaki hedefe doğru hız komutu yayınlar."""

    def __init__(self):
        super().__init__('obstacle_avoider')
        waypoints = self.declare_parameter('waypoints', [8.0, 0.0, 0.0, 0.0]).value
        if len(waypoints) % 2:
            raise ValueError('waypoints [x1, y1, x2, y2, ...] biçiminde olmalı')
        self.loop = self.declare_parameter('loop', True).value
        self.max_speed = self.declare_parameter('max_speed', 0.5).value
        self.max_turn = self.declare_parameter('max_turn', 1.5).value
        self.kp = self.declare_parameter('kp', 2.0).value
        self.goal_tolerance = self.declare_parameter('goal_tolerance', 0.15).value
        self.stuck_time = self.declare_parameter('stuck_time', 30.0).value
        self.data_timeout = self.declare_parameter('data_timeout', 0.5).value
        self.memory_radius = self.declare_parameter('memory_radius', 1.5).value
        defaults = PlannerConfig()
        self.config = PlannerConfig(**{
            name: self.declare_parameter(name, value).value
            for name, value in vars(defaults).items()})

        self.goals = list(zip(waypoints[::2], waypoints[1::2]))
        self.repeat = self.loop
        self.pose = None            # (x, y, yaw)
        self.lidar_pose = None      # (x, y, yaw), base_footprint çerçevesinde
        self.points = None          # görülen engeller, base_footprint çerçevesinde
        self.side_points = None     # görüşten çıkmış yakın engeller, aynı çerçevede
        self.memory = np.empty((0, 2))  # ikisi birden, odom çerçevesinde
        self.scan_time = None
        self.odom_time = None
        self.previous = None        # son seçilen yön, odom çerçevesinde
        self.best_distance = math.inf
        self.progress_time = None
        self.state = None

        self.tf_buffer = Buffer()
        self.tf_listener = TransformListener(self.tf_buffer, self)
        self.cmd_pub = self.create_publisher(Twist, 'cmd_vel', 10)
        self.marker_pub = self.create_publisher(Marker, '~/markers', 10)
        self.create_subscription(
            LaserScan, 'scan', self.on_scan, qos_profile_sensor_data)
        self.create_subscription(Odometry, 'odom', self.on_odom, 10)
        self.create_subscription(PoseStamped, 'goal_pose', self.on_goal, 10)
        self.create_timer(0.05, self.update)

    def on_scan(self, msg):
        if self.pose is None or not self.find_lidar(msg.header.frame_id):
            return
        seen = scan_to_points(
            msg.ranges, msg.angle_min, msg.angle_increment, msg.range_min, msg.range_max)
        # Lidar yalnızca önü görür: yana ve arkaya kalan yakın engelleri hatırla,
        # yoksa robot yanından geçtiği engele dönerken çarpar
        known = inverse_transform(
            inverse_transform(self.memory, *self.pose), *self.lidar_pose)
        hidden = out_of_view(known, msg.angle_min, msg.angle_max, self.memory_radius)
        self.points = transform(seen, *self.lidar_pose)
        self.side_points = transform(hidden, *self.lidar_pose)
        self.memory = transform(np.vstack([self.points, self.side_points]), *self.pose)
        self.scan_time = self.get_clock().now()

    def find_lidar(self, frame):
        """Lidarın robot üzerindeki yerini TF'ten bir kez okur."""
        if self.lidar_pose is None:
            try:
                tf = self.tf_buffer.lookup_transform('base_footprint', frame, Time()).transform
            except TransformException:
                return False
            yaw = 2 * math.atan2(tf.rotation.z, tf.rotation.w)
            self.lidar_pose = (tf.translation.x, tf.translation.y, yaw)
        return True

    def on_odom(self, msg):
        p, q = msg.pose.pose.position, msg.pose.pose.orientation
        yaw = math.atan2(2 * (q.w * q.z + q.x * q.y), 1 - 2 * (q.y * q.y + q.z * q.z))
        self.pose = (p.x, p.y, yaw)
        self.odom_time = self.get_clock().now()

    def on_goal(self, msg):
        """RViz'deki '2D Goal Pose' devriyeyi bırakıp tek hedefe gönderir."""
        if msg.header.frame_id != 'odom':
            self.get_logger().warning(
                f"Hedef 'odom' çerçevesinde olmalı, '{msg.header.frame_id}' geldi")
            return
        self.goals = [(msg.pose.position.x, msg.pose.position.y)]
        self.repeat = False
        self.reset_progress()

    def update(self):
        if self.pose is None or self.points is None:
            return
        now = self.get_clock().now()
        age = (now - min(self.scan_time, self.odom_time)).nanoseconds * 1e-9
        if age > self.data_timeout:
            self.stop()
            self.set_state('Sensör verisi gelmiyor, robot durduruldu')
            return
        if not self.goals:
            self.stop()
            self.set_state('Hedef yok, bekleniyor')
            return

        x, y, yaw = self.pose
        goal_x, goal_y = self.goals[0]
        distance = math.hypot(goal_x - x, goal_y - y)
        self.set_state(f'Hedefe gidiliyor: ({goal_x:.1f}, {goal_y:.1f})')
        if distance < self.goal_tolerance:
            self.get_logger().info('Hedefe ulaşıldı')
            self.next_goal()
            return
        if self.is_stuck(distance, now):
            self.get_logger().warning('Hedefe yaklaşılamıyor, hedef atlandı')
            self.next_goal()
            return

        bearing = wrap(math.atan2(goal_y - y, goal_x - x) - yaw)
        previous = None if self.previous is None else wrap(self.previous - yaw)
        choice = choose_heading(
            self.points, bearing, distance, previous, self.config, self.side_points)
        if choice is None:
            # Her yön kapalı: açıklık bulmak için yerinde dön
            self.drive(0.0, 0.5)
            return

        heading, clearance = choice
        self.previous = wrap(heading + yaw)
        turn = max(-self.max_turn, min(self.max_turn, self.kp * heading))
        # Yön hatası büyükse yerinde dön; engele veya hedefe yaklaşırken yavaşla
        speed = self.max_speed * max(0.0, math.cos(heading)) ** 2
        speed *= min(1.0, clearance / 1.0)
        if abs(heading) > math.radians(60):
            speed = 0.0
        self.drive(speed, turn)
        self.show(goal_x, goal_y, heading, clearance)

    def is_stuck(self, distance, now):
        if self.progress_time is None or distance < self.best_distance - 0.05:
            self.best_distance, self.progress_time = distance, now
        return (now - self.progress_time).nanoseconds * 1e-9 > self.stuck_time

    def next_goal(self):
        self.stop()
        done = self.goals.pop(0)
        if self.repeat:
            self.goals.append(done)
        self.reset_progress()

    def reset_progress(self):
        self.best_distance = math.inf
        self.progress_time = None
        self.previous = None

    def show(self, goal_x, goal_y, heading, clearance):
        """Hedefi ve seçilen yönü RViz'de gösterir."""
        goal = Marker(type=Marker.CYLINDER, action=Marker.ADD, ns='goal')
        goal.header.frame_id = 'odom'
        goal.pose.position.x, goal.pose.position.y = float(goal_x), float(goal_y)
        goal.scale.x = goal.scale.y = 2 * self.goal_tolerance
        goal.scale.z = 0.02
        goal.color.g = goal.color.a = 0.8

        arrow = Marker(type=Marker.ARROW, action=Marker.ADD, ns='heading')
        arrow.header.frame_id = 'base_footprint'
        arrow.pose.position.z = 0.3
        arrow.pose.orientation.z = math.sin(heading / 2)
        arrow.pose.orientation.w = math.cos(heading / 2)
        arrow.scale.x = max(0.1, clearance)
        arrow.scale.y = arrow.scale.z = 0.05
        arrow.color.r = arrow.color.a = 0.9
        arrow.color.g = 0.5
        for marker in (goal, arrow):
            self.marker_pub.publish(marker)

    def set_state(self, state):
        if state != self.state:
            self.state = state
            self.get_logger().info(state)

    def drive(self, speed, turn):
        msg = Twist()
        msg.linear.x = float(speed)
        msg.angular.z = float(turn)
        self.cmd_pub.publish(msg)

    def stop(self):
        self.drive(0.0, 0.0)


def main():
    run(ObstacleAvoider)


if __name__ == '__main__':
    main()
