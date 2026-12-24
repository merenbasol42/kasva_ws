"""Kameradaki çizgiyi PD denetleyiciyle takip eden düğüm."""

import math

import cv2
from cv_bridge import CvBridge
from geometry_msgs.msg import Twist
import numpy as np
from rclpy.node import Node
from rclpy.qos import qos_profile_sensor_data
from rclpy.time import Time
from sensor_msgs.msg import CompressedImage, Image

from .line_detection import detect_line, draw_debug
from .node_runner import run


class LineFollower(Node):
    """Kamerayı dinler, hız komutu yayınlar."""

    def __init__(self):
        super().__init__('line_follower')
        self.max_speed = self.declare_parameter('max_speed', 0.5).value
        self.min_speed = self.declare_parameter('min_speed', 0.15).value
        self.max_turn = self.declare_parameter('max_turn', 2.0).value
        self.kp = self.declare_parameter('kp', 2.7).value
        self.kd = self.declare_parameter('kd', 0.2).value
        self.threshold = self.declare_parameter('threshold', 70).value
        self.roi_top = self.declare_parameter('roi_top', 0.52).value
        self.roi_bottom = self.declare_parameter('roi_bottom', 0.93).value
        self.min_area = self.declare_parameter('min_area', 0.002).value
        self.search_turn = self.declare_parameter('search_turn', 0.8).value
        self.search_time = self.declare_parameter('search_time', 8.0).value
        self.image_timeout = self.declare_parameter('image_timeout', 0.5).value

        self.bridge = CvBridge()
        self.last_offset = None   # çizgi en son nerede görüldü
        self.last_seen = 0.0      # çizgi en son ne zaman görüldü (s)
        self.last_image = None    # son görüntü ne zaman geldi (düğüm saati)
        self.state = None

        self.cmd_pub = self.create_publisher(Twist, 'cmd_vel', 10)
        self.debug_pub = self.create_publisher(Image, '~/debug_image', 1)
        self.create_subscription(
            CompressedImage, 'camera/image_raw/compressed', self.on_image,
            qos_profile_sensor_data)
        self.create_timer(0.1, self.check_camera)

    def on_image(self, msg):
        self.last_image = self.get_clock().now()
        now = Time.from_msg(msg.header.stamp).nanoseconds * 1e-9
        # Çizgi için yarı çözünürlük yeter, açması da daha hızlıdır
        image = cv2.imdecode(np.frombuffer(msg.data, np.uint8), cv2.IMREAD_REDUCED_COLOR_2)
        if image is None:
            return
        line = detect_line(
            image, self.threshold, self.roi_top, self.roi_bottom, self.min_area)

        if line is not None:
            self.follow(line, now)
        else:
            self.search(now)

        if self.debug_pub.get_subscription_count() > 0:
            draw_debug(image, line, self.roi_top, self.roi_bottom)
            debug = self.bridge.cv2_to_imgmsg(image, 'bgr8')
            debug.header = msg.header
            self.debug_pub.publish(debug)

    def follow(self, line, now):
        dt = now - self.last_seen
        rate = 0.0
        if self.last_offset is not None and 0.0 < dt < 0.2:
            rate = (line.offset - self.last_offset) / dt
        self.last_offset, self.last_seen = line.offset, now

        # Çizgi sağdaysa (offset > 0) sağa, yani negatif yöne dön
        turn = -(self.kp * line.offset + self.kd * rate)
        turn = max(-self.max_turn, min(self.max_turn, turn))
        speed = self.max_speed * (1.0 - min(1.0, abs(line.offset)))
        self.drive(max(self.min_speed, speed), turn)
        self.set_state('Çizgi takip ediliyor')

    def search(self, now):
        if self.last_offset is not None and now - self.last_seen < self.search_time:
            # Çizginin kaybolduğu tarafa doğru yerinde dön
            self.drive(0.0, -math.copysign(self.search_turn, self.last_offset))
            self.set_state('Çizgi kayboldu, aranıyor')
        else:
            self.stop()
            self.set_state('Çizgi yok, bekleniyor')

    def check_camera(self):
        if self.last_image is None:
            return
        age = (self.get_clock().now() - self.last_image).nanoseconds * 1e-9
        if age > self.image_timeout:
            self.stop()
            self.set_state('Kameradan görüntü gelmiyor, robot durduruldu')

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
    run(LineFollower)


if __name__ == '__main__':
    main()
