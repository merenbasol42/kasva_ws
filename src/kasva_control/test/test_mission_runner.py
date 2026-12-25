"""Görev yürütücünün harita taraması ve depoya dönüşü. Düğüm gerçek, robot ve Nav2 yoktur."""

import json
import math
import os
import time
from types import SimpleNamespace

os.environ['ROS_DOMAIN_ID'] = '95'    # açık bir simülasyona bağlanmasın

from action_msgs.msg import GoalStatus  # noqa: E402
from geometry_msgs.msg import PoseWithCovarianceStamped, TransformStamped, Twist  # noqa: E402
from kasva_control import localization, mission_runner  # noqa: E402
from kasva_control.mission_runner import MissionRunner  # noqa: E402
from kasva_control.missions import Mission, Site, Step  # noqa: E402
from kasva_interfaces.msg import MissionStatus  # noqa: E402
from kasva_interfaces.srv import SetScanning, StartMission  # noqa: E402
from nav2_msgs.srv import ClearEntireCostmap, ManageLifecycleNodes  # noqa: E402
from nav_msgs.msg import OccupancyGrid  # noqa: E402
import numpy as np  # noqa: E402
import pytest  # noqa: E402
from rcl_interfaces.msg import SetParametersResult  # noqa: E402
from rcl_interfaces.srv import SetParameters  # noqa: E402
import rclpy  # noqa: E402
from rclpy.executors import SingleThreadedExecutor  # noqa: E402
from rclpy.node import Node  # noqa: E402
from rclpy.qos import DurabilityPolicy, QoSProfile  # noqa: E402
from rclpy.task import Future  # noqa: E402
from std_srvs.srv import Empty, SetBool, Trigger  # noqa: E402
from test_exploration import World  # noqa: E402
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
        if self.runner.status.scanning:
            self.nav2.child = 'scan_odom'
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


class Navigator:
    """Nav2'nin gitme eylemi: hedefe hemen varır, gidemez ya da yolda kalır."""

    def __init__(self):
        self.goals = []
        self.active = None          # süren hedefin sonucu
        self.failures = 0           # sıradaki bu kadar hedefe gidilemez
        self.on_the_way = False     # True: hiç varmaz
        self.arrived = lambda pose: None

    def server_is_ready(self):
        return True

    def send_goal_async(self, goal):
        pose = goal.pose.pose
        self.goals.append((pose.position.x, pose.position.y,
                           2 * math.atan2(pose.orientation.z, pose.orientation.w)))
        self.active = Future()
        if self.failures:
            self.failures -= 1
            self.active.set_result(SimpleNamespace(status=GoalStatus.STATUS_ABORTED))
        elif not self.on_the_way:
            self.arrived(self.goals[-1])
            self.active.set_result(SimpleNamespace(status=GoalStatus.STATUS_SUCCEEDED))
        handle = Future()
        handle.set_result(SimpleNamespace(
            accepted=True, get_result_async=lambda: self.active,
            cancel_goal_async=lambda: setattr(self, 'active', None)))
        return handle


PERIOD = 0.05       # s, robotun ölçümleri


class Scan:
    """Duvarları bilinen bir yeri tarayan robot (test_exploration.World); yalnızca önünü görür."""

    def __init__(self, sites, world, start, monkeypatch):
        monkeypatch.setattr(mission_runner, 'SCAN_TURN', 6.0)
        self.robot = Switcher(sites, '-p', 'scanning:=true', '-p', 'explore_range:=20.0')
        self.runner, self.world, self.pose = self.robot.runner, world, start
        # SLAM'in haritası ile odom aynıdır
        self.robot.nav2.frame = (0.0, 0.0, 0.0)
        self.seeing, self.turn = True, 0.0
        self.runner.lift = 0.0
        self.runner.points = np.array([[2.0, 0.0]])
        self.runner.scan_start = start[:2]
        self.runner.drive = lambda speed, turn: setattr(self, 'turn', turn)
        self.nav = self.runner.navigator = Navigator()
        self.nav.arrived = lambda pose: setattr(self, 'pose', pose)
        self.map_pub = self.robot.nav2.create_publisher(
            OccupancyGrid, 'map',
            QoSProfile(depth=1, durability=DurabilityPolicy.TRANSIENT_LOCAL))
        self.robot.nav2.create_timer(PERIOD, self.sense)
        self.robot.nav2.create_timer(4 * PERIOD, self.draw)
        self.sense()
        self.until(lambda: self.runner.lookup('map', 'odom') == (0.0, 0.0, 0.0))

    def sense(self):
        self.pose = (*self.pose[:2], self.pose[2] + self.turn * PERIOD)
        if self.seeing:
            self.world.look(self.pose)
            self.runner.pose = self.pose
            self.runner.odom_time = self.runner.scan_time = self.runner.get_clock().now()

    def draw(self):
        if self.seeing:
            grid = OccupancyGrid(data=self.world.cells.ravel().tolist())
            grid.info.resolution = 0.05
            grid.info.height, grid.info.width = self.world.cells.shape
            self.map_pub.publish(grid)

    def until(self, condition):
        self.robot.until(condition)

    def start(self):
        """Reddedilirse nedenini verir."""
        response = self.runner.on_explore(Trigger.Request(), Trigger.Response())
        return '' if response.success else json.loads(response.message)['code']

    def finish(self):
        self.until(lambda: self.runner.mission is None)
        return self.runner.status.state, self.robot.told()


@pytest.fixture
def scan(sites, monkeypatch):
    world = World(8, 5)
    world.box(4, 0, 4.1, 3.5)       # iki bölüm, aralarında geçit
    scan = Scan(sites, world, (1.5, 1.0, 0.0), monkeypatch)
    yield scan
    scan.robot.close()


def test_robot_explores_by_itself_until_nothing_is_left(scan):
    assert scan.start() == ''
    status = scan.runner.status
    assert (status.state, status.scanning, status.step) == (MissionStatus.RUNNING, True, -1)
    assert scan.finish() == (MissionStatus.SUCCEEDED, 'runner.explored')
    assert scan.world.known(0, 0, 8, 5) > 0.98
    assert scan.nav.goals and scan.turn == 0.0
    assert scan.runner.status.resume_step == -1
    # Bitince elle sürülebilir, yeniden başlatılabilir
    assert scan.start() == ''
    assert scan.finish() == (MissionStatus.SUCCEEDED, 'runner.explored')


def test_exploring_stays_in_range_and_says_so(scan):
    scan.runner.explore_range = 3.0
    scan.start()
    assert scan.finish() == (MissionStatus.SUCCEEDED, 'runner.explored_in_range')
    assert json.loads(scan.runner.status.message)['values'] == {'range': 3.0}
    assert all(math.dist(goal[:2], (1.5, 1.0)) <= 3.0 for goal in scan.nav.goals)


def test_exploring_is_refused_when_the_robot_is_busy(scan):
    runner = scan.runner
    runner.set_loaded(True)
    assert scan.start() == 'error.scanning_loaded'
    runner.set_loaded(False)
    runner.lift = None
    assert scan.start() == 'error.no_lift_data'
    runner.lift = 0.0
    runner.manual_lift = iter(())
    assert scan.start() == 'error.lift_moving'
    runner.manual_lift = None
    runner.status.scanning = False
    assert scan.start() == 'error.not_scanning'
    runner.status.scanning = True
    runner.switching = iter([None])
    assert scan.start() == 'error.switching'
    runner.switching = None

    # Kendisi sürerken elle sürülmez, asansör çalışmaz, ikinci kez başlamaz
    assert scan.start() == ''
    assert scan.start() == 'error.exploring'
    response = runner.on_manual_lift(SetBool.Request(data=True), SetBool.Response())
    assert json.loads(response.message)['code'] == 'error.exploring'
    command = Twist()
    command.linear.x = 0.3
    runner.on_manual_drive(command)
    assert runner.manual_time is None


def test_exploring_is_stopped_and_continued_by_hand(scan):
    runner = scan.runner
    scan.nav.on_the_way = True
    scan.start()
    scan.until(lambda: scan.nav.active)
    assert runner.on_stop(Trigger.Request(), Trigger.Response()).success
    assert scan.nav.active is None      # Nav2'nin hedefi iptal edildi
    assert (runner.status.state, scan.robot.told()) == (
        MissionStatus.STOPPED, 'runner.explore_stopped')
    command = Twist()
    command.linear.x = 0.3
    runner.on_manual_drive(command)
    assert runner.manual_time is not None
    scan.nav.on_the_way = False
    assert scan.start() == '' and runner.manual_time is None
    assert scan.finish() == (MissionStatus.SUCCEEDED, 'runner.explored')


def test_unreachable_places_are_skipped_and_reported(scan):
    for y in (2.0, 3.5):
        scan.world.box(2.2, y, 2.8, y + 0.5)    # arkaları ayrı ayrı görülecek
    scan.world.cells[:] = -1
    scan.nav.failures = 3
    scan.start()
    assert scan.finish() == (MissionStatus.FAILED, 'runner.explore_failed')
    reason = json.loads(scan.runner.status.message)['values']['reason']
    assert reason == {'code': 'fault.places_not_reached', 'values': {'count': 3}}
    assert len(set(scan.nav.goals)) == 3    # aynı yere yeniden gidilmez

    # Biri olmazsa ötekilerle sürer, sonunda söyler
    scan.nav.failures = 1
    scan.start()
    assert scan.finish() == (MissionStatus.SUCCEEDED, 'runner.explored_partly')


def test_robot_stops_when_its_eyes_close(scan, monkeypatch):
    scan.nav.on_the_way = True
    scan.start()
    scan.until(lambda: scan.nav.active)
    scan.seeing = False             # lidar, odometri ve harita kesildi
    scan.until(lambda: scan.nav.active is None)
    assert scan.runner.mission is not None      # veri gelirse sürer
    scan.seeing = True
    scan.until(lambda: scan.nav.active)
    monkeypatch.setattr(mission_runner, 'SCAN_PATIENCE', 0.5)
    scan.seeing = False
    assert scan.finish() == (MissionStatus.FAILED, 'runner.explore_failed')
    assert scan.nav.active is None
    reason = json.loads(scan.runner.status.message)['values']['reason']
    assert reason['code'] == 'fault.no_scan_data'


def test_lost_position_does_not_cost_a_place(scan):
    # Konum kesilince Nav2 hedefi kendisi bırakır; o yer gidilemez sayılmaz
    scan.nav.on_the_way = True
    scan.start()
    for _ in range(2):
        scan.until(lambda: scan.nav.active and not scan.nav.active.done())
        scan.seeing = False
        scan.nav.active.set_result(SimpleNamespace(status=GoalStatus.STATUS_ABORTED))
        scan.until(scan.runner.is_blind)
        # Kesinti, robotun onu kendi döngüsünde görmesine yetecek kadar sürsün
        end = time.monotonic() + 4 * PERIOD
        scan.until(lambda: time.monotonic() > end)
        scan.seeing = True
    scan.until(lambda: len(scan.nav.goals) == 3)
    assert len({goal[:2] for goal in scan.nav.goals}) == 1
    scan.nav.active.set_result(SimpleNamespace(status=GoalStatus.STATUS_SUCCEEDED))
    scan.nav.on_the_way = False
    assert scan.finish() == (MissionStatus.SUCCEEDED, 'runner.explored')


def test_robot_does_not_spin_next_to_an_obstacle(scan):
    scan.runner.points = np.array([[0.3, 0.3]])
    scan.nav.on_the_way = True
    scan.start()
    scan.until(lambda: scan.nav.active)
    assert scan.pose == (1.5, 1.0, 0.0)


@pytest.mark.parametrize('name', ['Yeni', ''])
def test_finishing_the_scan_stops_the_robot_first(scan, name):
    scan.runner.status.previous_site = 'depo'
    scan.nav.on_the_way = True
    scan.start()
    scan.until(lambda: scan.nav.active)
    assert scan.robot.ask(False, 'yok') != ''       # reddedilirse tarama sürer
    assert scan.runner.mission is not None
    assert scan.robot.ask(False, name) == ''
    assert scan.runner.mission is None and scan.nav.active is None
    scan.until(lambda: scan.runner.switching is None)
    assert scan.runner.status.site == (name or 'depo')
    assert scan.runner.status.state == MissionStatus.IDLE


def test_routes_keep_out_of_racks_while_exploring(scan):
    runner, shapes = scan.runner, {}
    for name in runner.footprint_pubs:
        runner.footprint_pubs[name] = SimpleNamespace(publish=lambda msg, name=name: shapes.update(
            {name: min(math.hypot(p.x, p.y) for p in msg.points)}))
    runner.publish_footprint()
    usual = dict(shapes)
    scan.nav.on_the_way = True
    scan.start()
    scan.until(lambda: scan.nav.active)
    # Rota rafın ayaklarının arasına (yarısı 0.355 m) sığmaz, denetleyicinin ölçüsü değişmez
    assert shapes == {'local': usual['local'], 'global': pytest.approx(0.4)}
    runner.on_stop(Trigger.Request(), Trigger.Response())
    assert shapes == usual

    # Duvarın dibinden kendi ölçüsüyle çıkar
    scan.pose = (0.45, 1.0, 0.0)
    scan.start()
    scan.until(lambda: scan.nav.active)
    assert shapes == usual
