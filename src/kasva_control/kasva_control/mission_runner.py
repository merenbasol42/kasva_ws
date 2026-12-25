"""Kayıtlı görevleri yürüten düğüm: noktaya gider, yük rafını alır ve bırakır."""

import math

from action_msgs.msg import GoalStatus
from geometry_msgs.msg import Point32, Polygon, PoseStamped, Twist
from kasva_interfaces.msg import MissionStatus
from kasva_interfaces.srv import SetScanning, StartMission
from nav2_msgs.action import NavigateToPose
from nav_msgs.msg import OccupancyGrid, Odometry
import numpy as np
from rclpy.action import ActionClient
from rclpy.node import Node
from rclpy.qos import DurabilityPolicy, qos_profile_sensor_data, QoSProfile
from rclpy.time import Time
from sensor_msgs.msg import JointState, LaserScan
from std_msgs.msg import Float64
from std_srvs.srv import SetBool, Trigger
from tf2_ros import Buffer, TransformException, TransformListener

from .exploration import Explorer, Grid
from .heading_planner import inverse_transform, scan_to_points, transform, wrap
from .localization import Localization, LocalizationError
from .messages import CodedError, describe, message, to_json
from .missions import check, Site, SiteError
from .node_runner import run
from .rack import compose, fit_rack, is_blocked, LEG_RADIUS, line_command, push_back

CLEAR_OF_RACK = 1.0     # m, robotla rafın merkezleri bu kadar uzaksa birbirine değmezler
# Otomatik tarama
TURN_MARGIN = 0.06      # m, yerinde dönerken engelle robot arasında kalan pay
# Nav2'nin rotası engelden en az bu kadar uzak geçer. Rafın altında ayaklara en çok 0.35 m
# kalır, robot kısa yol diye oraya girmez
ROUTE_RADIUS = 0.4      # m
SCAN_TURN = 0.7         # rad/s, başta çevreye bakarken
MAP_TIMEOUT = 5.0       # s, SLAM haritayı saniyede bir yayınlar
SCAN_PATIENCE = 10.0    # s, kesilen veri bu sürede gelmezse tarama durur


class MissionError(CodedError):
    """Görev sürdürülemiyor."""


def yaw_of(q):
    return math.atan2(2 * (q.w * q.z + q.x * q.y), 1 - 2 * (q.y * q.y + q.z * q.z))


class MissionRunner(Node):
    """
    Görevi adım adım yürütür. Yolu Nav2 ile gider, rafın altına kendisi girer.

    Adımlar üreteçtir (generator): her yield'de zamanlayıcının bir sonraki
    çağrısı beklenir, bu sırada düğüm konuları dinlemeye devam eder.

    Görev çalışmıyorken elle verilen sürüş ve asansör komutlarını da uygular. Robotu tek
    düğüm sürdüğü için elle kontrol ile görev birbirine karışmaz.

    Yeni bir harita taranırken (status.scanning) görev yerine otomatik tarama çalışır; o da bir
    üreteçtir ve durdurulup yerine elle sürülebilir. Taramaya geçişi ve depoya dönüşü de bu düğüm
    yönetir: görev çalışırken harita değişmemelidir.
    """

    def __init__(self):
        super().__init__('mission_runner')
        self.sites_dir = self.declare_parameter('sites_dir', '').value
        self.site_name = self.declare_parameter('site', '').value
        scanning = self.declare_parameter('scanning', False).value
        autostart = self.declare_parameter('mission', '').value
        autostart_loop = self.declare_parameter('loop', False).value
        self.approach = self.declare_parameter('approach_distance', 1.5).value
        self.dock_speed = self.declare_parameter('dock_speed', 0.2).value
        self.lift_height = self.declare_parameter('lift_height', 0.12).value
        self.nav_attempts = self.declare_parameter('nav_attempts', 3).value
        self.data_timeout = self.declare_parameter('data_timeout', 0.5).value
        self.manual_speed = self.declare_parameter('manual_speed', 0.5).value
        self.manual_turn = self.declare_parameter('manual_turn', 1.0).value
        self.manual_timeout = self.declare_parameter('manual_timeout', 0.5).value
        self.explore_range = self.declare_parameter('explore_range', 15.0).value
        self.footprint = self.declare_footprint('footprint')
        self.loaded_footprint = self.declare_footprint('loaded_footprint')
        # Yüksüz robotun yerinde dönmek için istediği yer
        self.turn_radius = max(math.hypot(x, y) for x, y in self.footprint) + TURN_MARGIN

        self.loaded = False
        self.dock = None            # altına girilen rafın yeri (odom), çıkınca None
        self.pose = None            # (x, y, yaw), odom çerçevesinde
        self.odom_time = None
        self.points = None          # engeller, base_footprint çerçevesinde
        self.leg_points = None      # aynı noktalar, ayağın merkezine itilmiş
        self.scan_time = None
        self.lift = None            # m, asansörün yüksekliği
        self.goal_handle = None     # süren Nav2 hedefi
        self.sending = None         # yanıtı beklenen Nav2 hedefi
        self.lift_checked = False
        self.mission = None         # çalışan görevin ya da otomatik taramanın üreteci
        self.manual_time = None     # son elle sürüş komutu; robot duruyorsa None
        self.manual_lift = None     # elle başlatılan asansör hareketinin üreteci
        self.switching = None       # depo ile tarama arasındaki geçişin üreteci
        self.grid = None            # taranan harita
        self.grid_time = None
        self.wide = False           # rota, robot ROUTE_RADIUS yarıçaplıymış gibi mi çizilsin
        self.scan_start = (0.0, 0.0)    # taramanın başladığı yer; scan:=true ile haritanın başı
        self.steps = []
        self.looping = False
        self.message = message('runner.scanning' if scanning else 'runner.idle')
        self.status = MissionStatus(
            site=self.site_name, step=-1, resume_step=-1, scanning=scanning)

        self.tf_buffer = Buffer()
        self.tf_listener = TransformListener(self.tf_buffer, self)
        self.localization = Localization(self, 'slam' if scanning else 'localization')
        self.navigator = ActionClient(self, NavigateToPose, 'navigate_to_pose')
        self.cmd_pub = self.create_publisher(Twist, 'cmd_vel', 10)
        self.lift_pub = self.create_publisher(Float64, 'lift/position', 10)
        self.footprint_pubs = {
            name: self.create_publisher(Polygon, f'{name}_costmap/footprint', 10)
            for name in ('local', 'global')}
        self.create_subscription(
            LaserScan, 'scan', self.on_scan, qos_profile_sensor_data)
        self.create_subscription(Odometry, 'odom', self.on_odom, 10)
        self.create_subscription(JointState, 'joint_states', self.on_joints, 10)
        latched = QoSProfile(depth=1, durability=DurabilityPolicy.TRANSIENT_LOCAL)
        self.create_subscription(OccupancyGrid, 'map', self.on_map, latched)
        self.status_pub = self.create_publisher(MissionStatus, 'mission/status', latched)
        self.create_service(StartMission, 'mission/start', self.on_start)
        self.create_service(Trigger, 'mission/stop', self.on_stop)
        self.create_service(SetScanning, 'mission/scan', self.on_set_scanning)
        self.create_service(Trigger, 'mission/explore', self.on_explore)
        self.create_subscription(Twist, 'manual/cmd_vel', self.on_manual_drive, 1)
        self.create_service(SetBool, 'manual/lift', self.on_manual_lift)
        self.publish_status()
        self.create_timer(0.05, self.update)
        # Nav2 geç açılsa ya da yeniden başlasa da güncel sınırı alsın
        self.create_timer(1.0, self.publish_footprint)
        if autostart:
            try:
                self.start(autostart, 0, autostart_loop)
            except SiteError as error:
                self.report(error.message, MissionStatus.FAILED)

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
            if not self.lift_checked:
                # Düğüm yük varken yeniden açıldıysa asansör yukarıdadır
                self.lift_checked = True
                if self.lift > self.lift_height / 2:
                    self.set_loaded(True)

    def on_map(self, msg):
        # Depodayken /map deponun kendi haritasıdır
        if self.status.scanning and msg.data:
            info = msg.info
            self.grid = Grid.read(
                np.array(msg.data, dtype=np.int8).reshape(info.height, info.width),
                info.resolution, info.origin.position.x, info.origin.position.y)
            self.grid_time = self.get_clock().now()

    def lookup(self, target, source):
        try:
            tf = self.tf_buffer.lookup_transform(target, source, Time()).transform
        except TransformException:
            return None
        return tf.translation.x, tf.translation.y, yaw_of(tf.rotation)

    # Dışarıya açık komutlar

    def on_start(self, request, response):
        try:
            if self.switching is not None:
                raise SiteError('error.switching')
            if self.status.scanning:
                raise SiteError('error.scanning')
            if request.site and request.site != self.site_name:
                raise SiteError(
                    'error.robot_elsewhere', site=request.site, robot_site=self.site_name)
            self.start(request.mission, request.start_step, request.loop)
            response.success = True
        except SiteError as error:
            response.message = to_json(error.message)
            self.get_logger().warning(f'Görev başlatılamadı: {error}')
        return response

    def on_stop(self, _, response):
        response.success = self.mission is not None
        if response.success:
            self.end(MissionStatus.STOPPED, message(
                'runner.explore_stopped' if self.status.scanning else 'runner.stopped'))
        else:
            response.message = to_json(message('error.no_mission_running'))
        return response

    def start(self, name, first, loop):
        """Görevi dosyadan okuyup başlatır. Sonraki düzenlemeler çalışanı etkilemez."""
        self.check_free()
        site = Site(self.sites_dir, self.site_name)
        mission = site.load_mission(name)
        loop = loop or mission.loop
        for issue in check(mission, site.points, self.loaded, first, loop):
            if issue.blocking:
                if issue.step < 0:
                    raise SiteError(issue.message['code'], **issue.message['values'])
                raise SiteError('error.at_step', step=issue.step + 1, reason=issue.message)
        self.stop_manual_drive()
        self.steps, self.looping = mission.steps, loop
        self.status.mission = name
        self.status.round = 1
        self.status.step = first
        self.status.resume_step = -1
        self.mission = self.run_mission(site.points, first, loop)
        self.report(message('runner.starting'), MissionStatus.RUNNING)

    def check_free(self):
        """Robot başka bir iş yapıyorsa nedenini söyleyip yeni işi reddeder."""
        if self.mission is not None:
            if self.status.scanning:
                raise SiteError('error.exploring')
            raise SiteError('error.mission_running', mission=self.status.mission)
        if self.manual_lift is not None:
            raise SiteError('error.lift_moving')

    def end(self, state, content):
        """Görevi ya da otomatik taramayı bitirir; kalan görevin süreceği adımı saklar."""
        self.stop()
        if self.mission is not None:
            self.mission.close()
            self.mission = None
            self.widen(False)
        step = self.status.step
        if state == MissionStatus.SUCCEEDED or self.status.scanning:
            self.status.resume_step = -1
        else:
            # Raf alındıktan ya da bırakıldıktan sonra kesildiyse o adım bitmiştir
            action = self.steps[step].action
            done = (action == 'pick' and self.loaded) or (action == 'drop' and not self.loaded)
            resume = step + 1 if done else step
            if resume == len(self.steps):
                resume = 0 if self.looping else -1
            self.status.resume_step = resume
        self.status.step = -1
        self.report(content, state)

    # Elle kontrol

    def on_manual_drive(self, msg):
        # Yarım kalkmış raf ayaklarını sürüklemesin: asansör hareket ederken sürülmez
        if (self.mission is not None or self.manual_lift is not None
                or self.switching is not None):
            return
        speed = float(np.clip(msg.linear.x, -self.manual_speed, self.manual_speed))
        turn = float(np.clip(msg.angular.z, -self.manual_turn, self.manual_turn))
        if not math.isfinite(speed + turn):
            return
        self.manual_time = self.get_clock().now() if speed or turn else None
        self.drive(speed, turn)

    def stop_manual_drive(self):
        if self.manual_time is not None:
            self.manual_time = None
            self.drive(0.0, 0.0)

    def on_manual_lift(self, request, response):
        try:
            if self.switching is not None:
                raise SiteError('error.switching')
            if self.lift is None:
                raise SiteError('error.no_lift_data')
            if self.manual_lift is None:    # hareket ederken yön değiştirilebilir
                self.check_free()
            self.stop_manual_drive()
            self.manual_lift = self.lift_by_hand(request.data)
            response.success = True
        except SiteError as error:
            response.message = to_json(error.message)
        return response

    def lift_by_hand(self, up):
        self.report(message('runner.raising' if up else 'runner.lowering'), MissionStatus.IDLE)
        # Yük algılayıcısı yok: asansör yukarıdaysa üstünde raf var sayılır
        if up:
            self.set_loaded(True)
        yield from self.move_lift(self.lift_height if up else 0.0)
        if not up and self.loaded:
            self.dock = self.pose   # indirilen rafın altındayız, görev önce oradan çıksın
            self.set_loaded(False)
        self.report(message('runner.raised' if up else 'runner.lowered'))

    def update_manual(self):
        if self.manual_time is not None:
            if self.age(self.manual_time) > self.manual_timeout:
                self.stop_manual_drive()    # komut kesildi, bağlantı kopmuş olabilir
            if self.dock and math.dist(self.pose[:2], self.dock[:2]) > CLEAR_OF_RACK:
                self.dock = None            # rafın altından elle çıkıldı
        if self.manual_lift is not None:
            try:
                next(self.manual_lift)
            except StopIteration:
                self.manual_lift = None
            except MissionError as error:
                self.manual_lift = None
                self.report(message('runner.lift_failed', reason=error.message))

    # Harita tarama

    def on_set_scanning(self, request, response):
        try:
            if self.switching is not None:
                raise SiteError('error.switching')
            target, previous = (
                self.begin_scan() if request.scan else self.finish_scan(request.site))
            frame = self.lookup('map', 'odom')
            if frame is None or self.pose is None:
                raise SiteError('error.no_position')
            if self.mission is not None:
                self.end(MissionStatus.STOPPED, message('runner.explore_stopped'))
            self.switching = self.switch(target, previous, frame)
            self.stop_manual_drive()
            response.success = True
        except SiteError as error:
            response.message = to_json(error.message)
        return response

    def begin_scan(self):
        """Depodan taramaya geçilebilir mi. Nereye geçileceğini ve olmazsa döneceği yeri verir."""
        if self.status.scanning:
            raise SiteError('error.already_scanning')
        self.check_free()
        if self.loaded:
            raise SiteError('error.scanning_loaded')
        return None, Site(self.sites_dir, self.site_name)

    def finish_scan(self, name):
        """Taramadan name deposuna, boşsa önceki depoya geçilebilir mi. begin_scan gibidir."""
        if not self.status.scanning:
            raise SiteError('error.not_scanning')
        previous = self.status.previous_site
        if not name and not previous:
            raise SiteError('error.no_previous_site')
        previous = Site(self.sites_dir, previous) if previous else None
        return Site(self.sites_dir, name) if name else previous, previous

    def switch(self, target, previous, frame):
        """target deposuna geçer, olmazsa previous'a döner. None: depo değil, tarama."""
        self.report(message('runner.site_opening', site=target.name) if target
                    else message('runner.scan_starting'), MissionStatus.IDLE)
        yield from self.wait(0.5)       # robot dursun
        try:
            yield from self.locate(target, frame, unsure=target is previous)
        except LocalizationError as error:
            try:
                yield from self.locate(previous, frame, unsure=self.status.scanning)
                content = message('runner.switch_failed', reason=error.message)
            except LocalizationError as second:
                # Yer bilinmiyor: başlatılan görev konum beklerken kalır, robot yürümez
                content = message('runner.position_lost', reason=second.message)
            self.enter(previous, content, MissionStatus.FAILED)
            return
        self.enter(target, message('runner.site_opened', site=target.name) if target
                   else message('runner.scanning'), previous=previous)

    def locate(self, site, frame, unsure):
        return self.localization.open(site.map_file, frame, unsure) if site \
            else self.localization.scan(frame)

    def enter(self, site, content, state=MissionStatus.IDLE, previous=None):
        """Robotun yeni yerini bildirir."""
        self.site_name = site.name if site else ''
        self.grid = self.grid_time = None
        if site is None and self.lookup('map', 'odom'):
            self.scan_start = self.place()[:2]
        self.status = MissionStatus(
            site=self.site_name, step=-1, resume_step=-1, scanning=site is None,
            previous_site=previous.name if previous and not site else '')
        self.report(content, state)

    # Otomatik tarama

    def on_explore(self, _, response):
        try:
            if self.switching is not None:
                raise SiteError('error.switching')
            if not self.status.scanning:
                raise SiteError('error.not_scanning')
            self.check_free()
            if self.lift is None:
                raise SiteError('error.no_lift_data')   # yüklü olup olmadığı bilinmiyor
            if self.loaded:
                raise SiteError('error.scanning_loaded')
            self.stop_manual_drive()
            self.mission = self.explore()
            self.report(message('runner.starting'), MissionStatus.RUNNING)
            response.success = True
        except SiteError as error:
            response.message = to_json(error.message)
        return response

    def explore(self):
        """Haritada görülmemiş yer kalmayana kadar gezer, bitiş iletisini verir."""
        yield from self.wait_for_data()
        yield from self.leave_dock()
        self.report(message('runner.exploring'))
        yield from self.look_around()
        explorer = Explorer(self.turn_radius, self.scan_start, self.explore_range)
        failures = unreached = 0
        while True:
            yield from self.wait_for_map()
            goal = explorer.choose(self.grid, self.place())
            if goal is None:
                break
            # Engelin dibinde duran robot kendi ölçüsüyle çıkar, yoksa oradan rota çizilemez
            room = self.grid.clearance(self.place()) > ROUTE_RADIUS + 0.05
            if room != self.wide:
                self.widen(room)
                yield from self.wait(1.0)   # Nav2 maliyetleri yeniden hesaplasın
            reached = yield from self.look_at(explorer, goal)
            if reached is None:
                failures = 0
                continue
            if goal.final or not reached:
                explorer.skip(goal)
            failures = 0 if reached else failures + 1
            unreached += not reached
            if failures == self.nav_attempts:
                raise MissionError('fault.places_not_reached', count=failures)
        if explorer.beyond:
            return message('runner.explored_in_range', range=self.explore_range)
        return message('runner.explored_partly' if unreached else 'runner.explored')

    def widen(self, wide):
        self.wide = wide
        self.publish_footprint()

    def look_around(self):
        """Olduğu yerde bir tur döner: lidar arkayı görmez. Yer darsa hiç dönmez."""
        turned, last, start = 0.0, self.pose[2], self.get_clock().now()
        while turned < 2 * math.pi and self.age(start) < 4 * math.pi / SCAN_TURN:
            if np.linalg.norm(self.points, axis=1).min(initial=np.inf) < self.turn_radius:
                break
            self.drive(0.0, 0.0 if self.is_blind() else SCAN_TURN)
            yield
            turned += wrap(self.pose[2] - last)
            last = self.pose[2]
        self.stop()

    def look_at(self, explorer, goal):
        """
        Sınıra gider. Varırsa True, gidemezse False verir.

        Sınır yoldayken görüldüyse ya da veri kesildiyse durur ve None verir.
        """
        start, checked, late = self.get_clock().now(), self.grid_time, False

        def interrupted():
            nonlocal checked, late
            late = self.age(start) > 30.0 + goal.distance / 0.2
            if late or self.is_blind():
                return True
            if self.grid_time == checked:
                return False
            checked = self.grid_time
            return not explorer.is_open(self.grid, goal)
        reached = yield from self.go_to(goal.pose, interrupted)
        if reached is False:
            # Konum kesilince Nav2 hedefi hemen bırakır; kesinti ise biraz sonra anlaşılır
            failed = self.get_clock().now()
            while self.age(failed) < self.data_timeout + 0.1:
                if self.is_blind():
                    return None
                yield
        return False if late else reached

    def wait_for_map(self):
        """Robot durduktan sonra çıkan haritayı bekler."""
        start = self.get_clock().now()
        while (self.grid_time is None or (self.grid_time - start).nanoseconds < 0.5e9
               or self.is_blind()):
            if self.age(start) > SCAN_PATIENCE:
                raise MissionError('fault.no_scan_data')
            yield

    def is_blind(self):
        """Lidar, odometri, harita ya da haritadaki yer kesildi mi."""
        position = self.localization.position_time()
        return (self.data_is_old() or position is None
                or self.age(position) > self.data_timeout
                or self.grid_time is not None and self.age(self.grid_time) > MAP_TIMEOUT)

    # Görev

    def update(self):
        if self.switching is not None:
            if next(self.switching, StopIteration) is StopIteration:
                self.switching = None
            return
        if self.mission is None:
            self.update_manual()
            return
        try:
            next(self.mission)
        except StopIteration as done:
            self.end(MissionStatus.SUCCEEDED, done.value or message('runner.completed'))
        except MissionError as error:
            self.end(MissionStatus.FAILED, message(
                'runner.explore_failed' if self.status.scanning else 'runner.failed',
                reason=error.message))

    def wait_for_data(self):
        self.report(message('runner.waiting_for_data'))
        while (self.pose is None or self.points is None or self.lift is None
               or self.lookup('map', 'odom') is None
               or not self.navigator.server_is_ready()):
            yield

    def run_mission(self, points, first, loop):
        yield from self.wait_for_data()
        yield from self.leave_dock()
        while True:
            for index in range(first, len(self.steps)):
                step = self.steps[index]
                self.status.step = index
                if step.action == 'wait':
                    self.report(message('runner.waiting', seconds=step.seconds))
                    yield from self.wait(step.seconds)
                    continue
                point = points[step.point]
                station = (point.x, point.y, point.yaw)
                if step.action == 'go':
                    self.report(message('runner.going', point=step.point))
                    yield from self.navigate(station)
                elif step.action == 'pick':
                    yield from self.pick_up(step.point, station)
                else:
                    yield from self.put_down(step.point, station)
            if not loop:
                return
            first = 0
            self.status.round += 1

    def leave_dock(self):
        """Önceki görev rafın altında kesildiyse önce oradan çıkar."""
        if self.dock is None:
            return
        if math.dist(self.pose[:2], self.dock[:2]) > self.approach + 0.3:
            self.dock = None    # robot bu arada elle uzaklaştırılmış
            return
        self.report(message('runner.leaving_rack'))
        # Yarım kalkmış raf ayaklarını sürüklemesin
        yield from self.move_lift(self.lift_height if self.loaded else 0.0)
        yield from self.back_out(self.dock)

    def pick_up(self, name, station):
        self.report(message('runner.going_to_rack', point=name))
        yield from self.move_lift(0.0)
        yield from self.navigate(station, self.approach)
        rack = yield from self.find_rack(station)
        self.report(message('runner.entering_rack', point=name))
        yield from self.drive_to(rack)
        self.report(message('runner.lifting_rack', point=name))
        self.set_loaded(True)
        yield from self.move_lift(self.lift_height)
        yield from self.back_out(rack)

    def put_down(self, name, station):
        self.report(message('runner.carrying_rack', point=name))
        yield from self.navigate(station, self.approach)
        yield from self.wait(0.5)
        target = self.to_odom(station)
        self.report(message('runner.placing_rack', point=name))
        yield from self.drive_to(target)
        yield from self.move_lift(0.0)
        self.set_loaded(False)
        yield from self.back_out(target)

    # Adımlar

    def wait(self, seconds):
        start = self.get_clock().now()
        while self.age(start) < seconds:
            yield

    def navigate(self, station, distance=0.0):
        """Nav2 ile istasyonun distance kadar önüne gider."""
        pose = compose(station, (-distance, 0.0, 0.0))
        for failures in range(1, self.nav_attempts + 1):
            if (yield from self.go_to(pose)):
                return
            self.get_logger().warning(f'Nav2 hedefe gidemedi ({failures}. deneme)')
            yield from self.wait(2.0)
        raise MissionError('fault.goal_not_reached')

    def go_to(self, pose, interrupted=lambda: False):
        """
        Nav2 ile haritadaki pose'a gider. Varırsa True, gidemezse False verir.

        interrupted doğru olursa robotu durdurur ve None verir.
        """
        x, y, yaw = pose
        goal = NavigateToPose.Goal()
        goal.pose = PoseStamped()
        goal.pose.header.frame_id = 'map'
        goal.pose.pose.position.x, goal.pose.pose.position.y = x, y
        goal.pose.pose.orientation.z = math.sin(yaw / 2)
        goal.pose.pose.orientation.w = math.cos(yaw / 2)
        while True:
            self.sending = self.navigator.send_goal_async(goal)
            while not self.sending.done():
                if interrupted():
                    self.stop()
                    return None
                yield
            handle, self.sending = self.sending.result(), None
            if handle.accepted:
                break
            yield from self.wait(1.0)   # Nav2 henüz etkinleşmedi
        self.goal_handle = handle
        result = handle.get_result_async()
        while not result.done():
            if interrupted():
                self.stop()
                return None
            yield
        self.goal_handle = None
        return result.result().status == GoalStatus.STATUS_SUCCEEDED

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
            raise MissionError('fault.rack_not_found')
        return rack

    def drive_to(self, target):
        """Lidarla önünü kollayarak düz bir çizgide target'a (odom) gider."""
        half_width = 0.45 if self.loaded else 0.30
        doing = self.message
        blocked = False
        self.dock = target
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
            if blocked != was_blocked:
                self.report(message('runner.blocked') if blocked else doing)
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
        self.dock = None
        yield from self.wait(0.5)

    def move_lift(self, height):
        start = self.get_clock().now()
        while abs(self.lift - height) > 0.004:
            if self.age(start) > 15.0:
                raise MissionError('fault.lift_stuck', height=round(height, 2))
            self.lift_pub.publish(Float64(data=height))
            yield
        yield from self.wait(0.5)

    # Yardımcılar

    def report(self, content, state=None):
        """Durumu iletisiyle yayınlar ve günlüğe yazar."""
        if state is not None:
            self.status.state = state
        self.message = content
        self.publish_status()
        if self.status.state == MissionStatus.FAILED:
            self.get_logger().error(describe(content))
        else:
            self.get_logger().info(describe(content))

    def publish_status(self):
        self.status.loaded = self.loaded
        self.status.message = to_json(self.message)
        self.status_pub.publish(self.status)

    def set_loaded(self, loaded):
        self.loaded = loaded
        self.publish_footprint()
        self.publish_status()

    def place(self):
        """Robotun haritadaki yeri (x, y, yaw)."""
        return compose(self.lookup('map', 'odom'), self.pose)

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
        around = [(ROUTE_RADIUS * math.cos(angle), ROUTE_RADIUS * math.sin(angle))
                  for angle in np.radians(np.arange(0, 360, 15))]
        for name, publisher in self.footprint_pubs.items():
            # Denetleyici çarpışmaya robotun gerçek ölçüsüyle bakar, yalnızca rota genişler
            shape = around if self.wide and name == 'global' else corners
            publisher.publish(Polygon(
                points=[Point32(x=float(x), y=float(y)) for x, y in shape]))

    def drive(self, speed, turn):
        msg = Twist()
        msg.linear.x = float(speed)
        msg.angular.z = float(turn)
        self.cmd_pub.publish(msg)

    def stop(self):
        if self.sending is not None:
            # Hedef yolda: kabul edilirse hemen iptal et, yoksa robot yine de gider
            self.sending.add_done_callback(
                lambda future: future.result().accepted and future.result().cancel_goal_async())
            self.sending = None
        if self.goal_handle is not None:
            self.goal_handle.cancel_goal_async()
            self.goal_handle = None
        self.drive(0.0, 0.0)


def main():
    run(MissionRunner)


if __name__ == '__main__':
    main()
