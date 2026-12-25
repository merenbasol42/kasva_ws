"""Görev yürütücünün harita taraması ve depoya dönüşü. Düğüm gerçek, robot ve Nav2 yoktur."""

import json
import math
import os
import time

os.environ['ROS_DOMAIN_ID'] = '95'    # açık bir simülasyona bağlanmasın

from geometry_msgs.msg import PoseWithCovarianceStamped, TransformStamped, Twist  # noqa: E402
from kasva_control import localization  # noqa: E402
from kasva_control.mission_runner import MissionRunner  # noqa: E402
from kasva_control.missions import Mission, Site, Step  # noqa: E402
from kasva_interfaces.msg import MissionStatus  # noqa: E402
from kasva_interfaces.srv import SetScanning, StartMission  # noqa: E402
from nav2_msgs.srv import ClearEntireCostmap, ManageLifecycleNodes  # noqa: E402
import pytest  # noqa: E402
from rcl_interfaces.msg import SetParametersResult  # noqa: E402
from rcl_interfaces.srv import SetParameters  # noqa: E402
import rclpy  # noqa: E402
from rclpy.executors import SingleThreadedExecutor  # noqa: E402
from rclpy.node import Node  # noqa: E402
from std_srvs.srv import Empty, SetBool  # noqa: E402
from tf2_ros import TransformBroadcaster  # noqa: E402


@pytest.fixture
def scanner():
    rclpy.init(args=['--ros-args', '-p', 'scanning:=true'])
    node = MissionRunner()
    yield node
    node.destroy_node()
    rclpy.shutdown()


def test_missions_are_refused_while_scanning(scanner):
    assert scanner.status.scanning is True
    assert json.loads(scanner.status.message)['code'] == 'runner.scanning'
    for site in ('', 'depo'):
        response = scanner.on_start(
            StartMission.Request(site=site, mission='Taşı'), StartMission.Response())
        assert response.success is False
        assert json.loads(response.message)['code'] == 'error.scanning'
    # Tarama çalışırken biterse ret de biter; bu görev yalnızca bulunamaz
    scanner.status.scanning = False
    response = scanner.on_start(StartMission.Request(mission='Taşı'), StartMission.Response())
    assert json.loads(response.message)['code'] != 'error.scanning'


def test_robot_is_driven_and_lifted_while_scanning(scanner):
    sent = []
    scanner.drive = lambda speed, turn: sent.append((speed, turn))
    command = Twist()
    command.linear.x, command.angular.z = 0.3, -0.5
    scanner.on_manual_drive(command)
    assert sent == [(0.3, -0.5)]
    scanner.lift = 0.0
    assert scanner.on_manual_lift(SetBool.Request(data=True), SetBool.Response()).success


RESET, STARTUP = ManageLifecycleNodes.Request.RESET, ManageLifecycleNodes.Request.STARTUP
FRAME = (1.0, 2.0, 0.5)     # depodayken map -> odom


class FakeNav2(Node):
    """Yaşam döngüsü yöneticileri, map_server ve amcl'nin dışarıdan görünen yüzü."""

    def __init__(self):
        super().__init__('nav2')
        self.calls = []
        self.refused = set()        # başarısız olacak istekler
        self.frame = FRAME          # etkin düğümün yayınladığı map -> odom; None: yayın yok
        self.child = 'odom'         # SLAM scan_odom'u yayınlar
        for name in ('localization', 'slam'):
            self.create_service(
                ManageLifecycleNodes, f'lifecycle_manager_{name}/manage_nodes',
                lambda request, response, name=name: self.manage(name, request, response))
        for name in ('map_server', 'amcl'):
            self.create_service(
                SetParameters, f'{name}/set_parameters',
                lambda request, response, name=name: self.set_parameters(
                    name, request, response))
        self.create_service(
            ClearEntireCostmap, 'global_costmap/clear_entirely_global_costmap',
            lambda _, response: self.calls.append('costmap') or response)
        self.create_service(
            Empty, 'request_nomotion_update',
            lambda _, response: self.calls.append('measure') or response)
        self.create_subscription(
            PoseWithCovarianceStamped, 'initialpose',
            lambda msg: self.calls.append((msg.pose.pose.position.x, msg.pose.covariance[0])), 1)
        self.tf = TransformBroadcaster(self)
        self.create_timer(0.02, self.publish)

    def manage(self, name, request, response):
        call = (name, request.command)
        self.calls.append(call)
        response.success = call not in self.refused
        if response.success and request.command == STARTUP and self.frame is not None:
            self.child = 'scan_odom' if name == 'slam' else 'odom'
            self.frame = (0.0, 0.0, 0.0) if name == 'slam' else FRAME
        return response

    def set_parameters(self, name, request, response):
        self.calls.append((name, {
            p.name: p.value.string_value or round(p.value.double_value, 3)
            for p in request.parameters}))
        response.results = [SetParametersResult(successful=True) for _ in request.parameters]
        return response

    def publish(self):
        if self.frame is None:
            return
        tf = TransformStamped()
        tf.header.stamp = self.get_clock().now().to_msg()
        tf.header.frame_id, tf.child_frame_id = 'map', self.child
        x, y, yaw = self.frame
        tf.transform.translation.x, tf.transform.translation.y = x, y
        tf.transform.rotation.z, tf.transform.rotation.w = math.sin(yaw / 2), math.cos(yaw / 2)
        self.tf.sendTransform(tf)


class Switcher:
    """Görev yürütücü ile sahte Nav2'yi birlikte çalıştırır."""

    def __init__(self, sites, *arguments):
        rclpy.init(args=['--ros-args', '-p', f'sites_dir:={sites}', *arguments])
        self.sites, self.runner, self.nav2 = sites, MissionRunner(), FakeNav2()
        self.runner.pose = (1.0, 0.0, 0.0)      # odom'da
        self.executor = SingleThreadedExecutor()
        self.executor.add_node(self.runner)
        self.executor.add_node(self.nav2)
        self.until(lambda: self.runner.lookup('map', 'odom'))

    def close(self):
        self.executor.shutdown()
        self.runner.destroy_node()
        self.nav2.destroy_node()
        rclpy.shutdown()

    def until(self, condition):
        end = time.monotonic() + 10
        while not condition():
            assert time.monotonic() < end
            self.executor.spin_once(timeout_sec=0.05)

    def ask(self, scan, site=''):
        """Reddedilirse nedenini verir."""
        response = self.runner.on_set_scanning(
            SetScanning.Request(scan=scan, site=site), SetScanning.Response())
        assert response.success is not bool(response.message)
        return '' if response.success else json.loads(response.message)['code']

    def switch(self, scan, site=''):
        """Geçişi sonuna kadar yürütür, Nav2'ye yapılan çağrıları verir."""
        self.nav2.calls.clear()
        assert self.ask(scan, site) == ''
        self.until(lambda: self.runner.switching is None)
        return self.nav2.calls

    def told(self):
        return json.loads(self.runner.status.message)['code']


@pytest.fixture
def sites(tmp_path):
    (tmp_path / 'oda.pgm').write_bytes(b'P5\n1 1\n255\n\xfe')
    (tmp_path / 'oda.yaml').write_text('image: oda.pgm\nresolution: 0.05\norigin: [0, 0, 0]\n')
    for name in ('depo', 'Yeni'):
        site = Site.create(tmp_path / 'sites', name, tmp_path / 'oda.yaml')
        site.save_mission('Bekle', Mission([Step('wait', seconds=100.0)]))
    return tmp_path / 'sites'


@pytest.fixture
def robot(sites):
    switcher = Switcher(sites, '-p', 'site:=depo')
    yield switcher
    switcher.close()


def opened(sites, name, x, y, yaw):
    """Kayıtlı deponun açılırken yapılan çağrıları."""
    return [('map_server', {'yaml_filename': str(sites / name / 'harita.yaml')}),
            ('amcl', {'initial_pose.x': x, 'initial_pose.y': y, 'initial_pose.yaw': yaw}),
            ('localization', STARTUP), 'costmap']


def test_robot_goes_from_a_site_to_scanning_and_to_the_new_site(robot):
    runner = robot.runner
    assert robot.switch(True) == [('localization', RESET), ('slam', STARTUP), 'costmap']
    status = runner.status
    assert (status.scanning, status.site, status.previous_site) == (True, '', 'depo')
    assert robot.told() == 'runner.scanning'
    # Taranan harita önceki deponun çerçevesinde başlar
    assert runner.localization.scan_odom == pytest.approx(FRAME)

    # Robotun yeri, SLAM'in düzelttiği map -> odom ile odometriden bulunur
    robot.nav2.frame = (0.5, 0.0, 0.0)
    robot.until(lambda: runner.lookup('map', 'odom')[0] == 1.5)
    assert robot.switch(False, 'Yeni') == [
        ('slam', RESET), *opened(robot.sites, 'Yeni', 2.378, 2.479, 0.5)]
    status = runner.status
    assert (status.scanning, status.site, status.previous_site) == (False, 'Yeni', '')
    assert runner.site_name == 'Yeni'
    response = runner.on_start(
        StartMission.Request(site='Yeni', mission='Bekle'), StartMission.Response())
    assert response.success


def test_cancelled_scan_returns_to_the_previous_site(robot):
    robot.switch(True)
    calls = robot.switch(False)
    *steps, costmap = opened(robot.sites, 'depo', 1.878, 2.479, 0.5)
    assert calls[:4] == [('slam', RESET), *steps]
    # SLAM kaymış olabilir: yer eski haritada, robot dururken aranır
    assert calls[4] == (pytest.approx(1.878, abs=0.001), pytest.approx(0.09))
    assert calls[5:] == ['measure'] * localization.MEASUREMENTS + [costmap]
    assert (robot.runner.status.scanning, robot.runner.status.site) == (False, 'depo')
    assert robot.told() == 'runner.site_opened'


def test_scanning_is_refused_when_the_robot_is_busy(robot):
    runner = robot.runner
    assert robot.ask(False) == 'error.not_scanning'
    runner.start('Bekle', 0, False)
    assert robot.ask(True) == 'error.mission_running'
    runner.end(MissionStatus.STOPPED, {'code': 'runner.stopped', 'values': {}})
    runner.lift = 0.0
    runner.on_manual_lift(SetBool.Request(data=True), SetBool.Response())
    assert robot.ask(True) == 'error.lift_moving'
    runner.manual_lift = None
    runner.set_loaded(True)
    assert robot.ask(True) == 'error.scanning_loaded'
    runner.set_loaded(False)
    pose, runner.pose = runner.pose, None
    assert robot.ask(True) == 'error.no_position'
    runner.pose = pose
    assert robot.nav2.calls == []

    # Geçiş bitene kadar robot hiçbir şey yapmaz
    assert robot.ask(True) == ''
    assert robot.ask(True) == robot.ask(False) == 'error.switching'
    response = runner.on_start(StartMission.Request(mission='Bekle'), StartMission.Response())
    assert json.loads(response.message)['code'] == 'error.switching'
    response = runner.on_manual_lift(SetBool.Request(data=True), SetBool.Response())
    assert json.loads(response.message)['code'] == 'error.switching'
    command = Twist()
    command.linear.x = 0.3
    runner.on_manual_drive(command)
    assert runner.manual_time is None
    robot.until(lambda: runner.switching is None)
    assert robot.ask(True) == 'error.already_scanning'


def test_robot_goes_back_when_the_switch_fails(robot):
    runner, nav2 = robot.runner, robot.nav2
    nav2.refused = {('slam', STARTUP)}
    assert robot.switch(True)[-4:] == opened(robot.sites, 'depo', 1.878, 2.479, 0.5)
    assert (runner.status.scanning, runner.status.site) == (False, 'depo')
    assert (runner.status.state, robot.told()) == (MissionStatus.FAILED, 'runner.switch_failed')

    # Önceki depo da açılamazsa yer bilinmez; görev konum bekler, robot yürümez
    nav2.refused = {('slam', STARTUP), ('localization', STARTUP)}
    nav2.frame = None
    robot.switch(True)
    assert robot.told() == 'runner.position_lost'
    assert runner.lookup('map', 'odom') is None


def test_silent_localization_does_not_hang_the_robot(robot, monkeypatch):
    monkeypatch.setattr(localization, 'TIMEOUT', 0.3)
    robot.nav2.frame = None         # SLAM açılır ama konum vermez
    calls = robot.switch(True)
    # Açılmış olabilecek SLAM kapatılmadan AMCL açılmaz: ikisi birden yayın yapmamalı
    assert calls.index(('slam', RESET)) < calls.index(('localization', STARTUP))
    assert robot.told() == 'runner.position_lost'


def test_robot_opened_for_scanning_has_no_site_to_return_to(sites):
    robot = Switcher(sites, '-p', 'scanning:=true')
    try:
        assert robot.ask(False) == 'error.no_previous_site'
        assert robot.ask(False, 'yok') != ''
        robot.nav2.refused = {('localization', STARTUP)}
        assert robot.switch(False, 'Yeni')[-2:] == [('slam', STARTUP), 'costmap']
        assert robot.runner.status.scanning is True
        assert robot.told() == 'runner.switch_failed'
        robot.nav2.refused = set()
        robot.switch(False, 'Yeni')
        assert robot.runner.status.site == 'Yeni'
    finally:
        robot.close()
