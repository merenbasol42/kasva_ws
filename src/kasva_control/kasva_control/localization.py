"""Robotun yerini bulan düğümler arasında geçiş: kayıtlı haritada AMCL, taramada SLAM Toolbox."""

import math

from geometry_msgs.msg import PoseWithCovarianceStamped, TransformStamped
from nav2_msgs.srv import ClearEntireCostmap, ManageLifecycleNodes
from rcl_interfaces.srv import SetParameters
from rclpy.duration import Duration
from rclpy.parameter import Parameter
from rclpy.time import Time
from std_srvs.srv import Empty
from tf2_ros import TransformBroadcaster, TransformException

from .messages import CodedError
from .rack import compose

TIMEOUT = 20.0      # s, tek bir isteğin yanıtı ve ilk konum için
UNSURE = (0.3, 0.1)     # m ve rad, tarama sırasında SLAM'in kaymış olabileceği kadar
MEASUREMENTS = 20       # AMCL'nin yeri dururken bulması için


class LocalizationError(CodedError):
    """Konumlama açılamadı ya da kapanmadı."""


class Localization:
    """
    map -> odom dönüşümünü AMCL ile SLAM Toolbox'tan hangisinin yayınladığını değiştirir.

    İkisini de navigate.launch.py açar (switchable), kullanılmayan boşta bekler. Açıp kapatan,
    Nav2'nin yaşam döngüsü yöneticileridir. Kapanan düğüm belleğini boşaltır; bu yüzden her
    tarama boş haritayla başlar.

    SLAM haritayı odometrinin başlangıcına göre çizer. Odometri zamanla döndüğü için harita depoya
    göre yatık çıkar, robotun açılıştaki yeri de haritanın başlangıcı olmazdı. Bu yüzden SLAM odom
    yerine scan_odom çerçevesini kullanır: scan_odom -> odom, taramaya geçerkenki map -> odom'dur.
    Böylece taranan harita önceki deponun çerçevesindedir ve robotun yeri geçişte değişmez.

    Yöntemler, mission_runner'ın adımları gibi üreteçtir. Geçiş sırasında robot durmalıdır.
    scan ve open, robotun yerini o andaki map -> odom dönüşümü (frame) olarak alır.
    """

    def __init__(self, node, running):
        self.node = node
        self.scan_odom = (0.0, 0.0, 0.0)
        self.broadcaster = TransformBroadcaster(node)
        node.create_timer(0.05, self.publish_scan_odom)
        self.running = running      # açık olan: 'localization' ya da 'slam', yoksa None
        self.managers = {
            name: node.create_client(
                ManageLifecycleNodes, f'lifecycle_manager_{name}/manage_nodes')
            for name in ('localization', 'slam')}
        self.map_params = node.create_client(SetParameters, 'map_server/set_parameters')
        self.amcl_params = node.create_client(SetParameters, 'amcl/set_parameters')
        self.guess_pub = node.create_publisher(PoseWithCovarianceStamped, 'initialpose', 1)
        self.measure = node.create_client(Empty, 'request_nomotion_update')
        self.costmap = node.create_client(
            ClearEntireCostmap, 'global_costmap/clear_entirely_global_costmap')

    def publish_scan_odom(self):
        if self.running != 'slam':
            return
        tf = TransformStamped()
        tf.header.frame_id, tf.child_frame_id = 'scan_odom', 'odom'
        # Değişmeyen dönüşüm biraz ileriye yazılır: az sonra gelecek tarama beklemesin
        tf.header.stamp = (self.node.get_clock().now() + Duration(seconds=0.2)).to_msg()
        x, y, yaw = self.scan_odom
        tf.transform.translation.x, tf.transform.translation.y = x, y
        tf.transform.rotation.z, tf.transform.rotation.w = math.sin(yaw / 2), math.cos(yaw / 2)
        self.broadcaster.sendTransform(tf)

    def scan(self, frame):
        """Boş haritayla taramaya başlar."""
        yield from self.stop()
        self.scan_odom = frame
        yield from self.start('slam')
        yield from self.clear_costmap()

    def open(self, map_file, frame, unsure=False):
        """Kayıtlı haritayı açar. unsure: robotun yeri başka bir haritadan geliyor, düzeltilir."""
        pose = compose(frame, self.node.pose)
        yield from self.stop()
        yield from self.set_parameters(self.map_params, {'yaml_filename': str(map_file)})
        yield from self.set_parameters(self.amcl_params, {
            f'initial_pose.{key}': float(value)
            for key, value in zip(('x', 'y', 'yaw'), pose)})
        yield from self.start('localization')
        if unsure:
            yield from self.search(pose)
        yield from self.clear_costmap()

    def search(self, pose):
        """Yeri, robot dururken lidarla pose'un çevresinde arar."""
        x, y, yaw = pose
        guess = PoseWithCovarianceStamped()
        guess.header.frame_id = 'map'
        guess.pose.pose.position.x, guess.pose.pose.position.y = x, y
        guess.pose.pose.orientation.z = math.sin(yaw / 2)
        guess.pose.pose.orientation.w = math.cos(yaw / 2)
        guess.pose.covariance[0] = guess.pose.covariance[7] = UNSURE[0] ** 2
        guess.pose.covariance[35] = UNSURE[1] ** 2
        start = self.node.get_clock().now()
        while not self.guess_pub.get_subscription_count():
            self.check_time(start)
            yield
        self.guess_pub.publish(guess)
        for _ in range(MEASUREMENTS):
            yield from self.node.wait(0.15)     # sıradaki tarama gelsin
            yield from self.call(self.measure, Empty.Request())

    def stop(self):
        if self.running is not None:
            yield from self.manage(self.running, ManageLifecycleNodes.Request.RESET)
            self.running = None
        self.node.tf_buffer.clear()     # eski konumla iş yapılmasın

    def start(self, name):
        started = self.node.get_clock().now()
        self.running = name     # yanıt gelmezse açılmış sayılır, geri dönerken kapatılır
        yield from self.manage(name, ManageLifecycleNodes.Request.STARTUP)
        while (stamp := self.position_time()) is None or stamp < started:
            self.check_time(started)
            yield
        # Dönüşümler ileri tarihlidir. O ana kadar öncekininkilerle karışıktır, Nav2 yer bulamaz
        while self.node.get_clock().now() < stamp:
            yield

    def clear_costmap(self):
        """Önceki haritayla işlenmiş engeller yeni haritaya göre kaymış olabilir."""
        yield from self.call(self.costmap, ClearEntireCostmap.Request())

    def position_time(self):
        """Bilinen son map -> odom dönüşümünün zamanı."""
        try:
            tf = self.node.tf_buffer.lookup_transform('map', 'odom', Time())
        except TransformException:
            return None
        return Time.from_msg(tf.header.stamp)

    def manage(self, name, command):
        response = yield from self.call(
            self.managers[name], ManageLifecycleNodes.Request(command=command))
        if not response.success:
            self.running = None
            raise LocalizationError('fault.localization_failed')

    def set_parameters(self, client, values):
        response = yield from self.call(client, SetParameters.Request(parameters=[
            Parameter(name, value=value).to_parameter_msg() for name, value in values.items()]))
        if not all(result.successful for result in response.results):
            raise LocalizationError('fault.localization_failed')

    def call(self, client, request):
        start = self.node.get_clock().now()
        while not client.service_is_ready():
            self.check_time(start)
            yield
        future = client.call_async(request)
        while not future.done():
            self.check_time(start)
            yield
        return future.result()

    def check_time(self, start):
        if self.node.age(start) > TIMEOUT:
            raise LocalizationError('fault.localization_silent')
