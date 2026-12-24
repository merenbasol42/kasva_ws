"""QML'in kullandığı veriler ve komutlar."""

import functools
import math

from kasva_control.missions import (
    ACTIONS, check, free_name, list_sites, Mission, Point, POINT_ACTIONS, Site, SiteError, Step)
from kasva_interfaces.msg import MissionStatus
from PySide6.QtCore import Property, QObject, QPointF, QTimer, QUrl, Signal, Slot

from .ros_link import RosLink
from .site_map import SiteMap

STATES = {
    MissionStatus.IDLE: 'idle', MissionStatus.RUNNING: 'running',
    MissionStatus.SUCCEEDED: 'succeeded', MissionStatus.FAILED: 'failed',
    MissionStatus.STOPPED: 'stopped'}
# Rafa girip çıkmak için boş olması gereken alan, noktanın çerçevesinde (m):
# robot 1.5 m geriden yanaşır, raf yarım metreye yakın genişliktedir
DOCK_AREA = (-1.9, 0.4, 0.45)
NO_STATUS = {'state': 'idle', 'site': '', 'mission': '', 'step': -1, 'resumeStep': -1,
             'round': 0, 'loaded': False, 'message': ''}


def reports_errors(method):
    """Dosya ve ad hatalarını pencerede gösterir."""
    @functools.wraps(method)
    def wrapper(self, *args):
        try:
            return method(self, *args)
        except (SiteError, OSError) as error:
            self.notice.emit(str(error))
            return None
    return wrapper


class Backend(QObject):
    """
    Açık depoyu ve görevi tutar. Her düzenleme dosyaya hemen yazılır.

    Listeler QML'e hazır sözlükler olarak verilir; bir şey değişince ilgili
    sinyal yayılır ve QML listeyi yeniden okur.
    """

    sitesChanged = Signal()
    siteChanged = Signal()
    pointsChanged = Signal()
    missionsChanged = Signal()
    missionChanged = Signal()
    statusChanged = Signal()
    robotChanged = Signal()
    pathChanged = Signal()
    notice = Signal(str)

    def __init__(self):
        super().__init__()
        self._site = None
        self._map = None
        self._mission_name = ''
        self._mission = Mission()
        self._status = dict(NO_STATUS)
        self._connected = False
        self._robot = None
        self._path = []
        self._clear = {}    # nokta -> raf alıp bırakmaya yer var mı
        self.ros = RosLink(self.on_status, self.on_path, self.on_reply)
        self._sites = list_sites(self.ros.sites_dir)

        self._spin_timer = QTimer(self, interval=20)
        self._spin_timer.timeout.connect(self.ros.spin)
        self._poll_timer = QTimer(self, interval=100)
        self._poll_timer.timeout.connect(self.poll)

    def start(self):
        """QML yüklendikten sonra çağrılır ki ilk hatalar da görünsün."""
        if self.ros.site or self._sites:
            self.openSite(self.ros.site or self._sites[0])
        self._spin_timer.start()
        self._poll_timer.start()

    def close(self):
        self._spin_timer.stop()
        self._poll_timer.stop()
        self.ros.close()

    # ROS olayları

    def on_status(self, msg):
        before = self.starts_loaded()
        self._status = {
            'state': STATES.get(msg.state, 'idle'), 'site': msg.site, 'mission': msg.mission,
            'step': msg.step, 'resumeStep': msg.resume_step, 'round': msg.round,
            'loaded': msg.loaded, 'message': msg.message}
        self.statusChanged.emit()
        if self._status['state'] != 'running' and self._path:
            self._path = []
            self.pathChanged.emit()
        if before != self.starts_loaded():
            self.refresh_mission()

    def on_path(self, msg):
        if self._status['state'] == 'running':
            self._path = [QPointF(p.pose.position.x, p.pose.position.y)
                          for p in msg.poses[::3] + msg.poses[-1:]]
            self.pathChanged.emit()

    def on_reply(self, success, message):
        if not success:
            self.notice.emit(message)

    def poll(self):
        connected = self.ros.connected()
        if connected != self._connected:
            self._connected = connected
            if not connected:
                self._status = dict(NO_STATUS)
            self.statusChanged.emit()
        robot = self.ros.robot_pose()
        if robot != self._robot:
            self._robot = robot
            self.robotChanged.emit()

    # QML'in okuduğu değerler

    @Property('QVariantList', notify=sitesChanged)
    def sites(self):
        return self._sites

    @Property(str, notify=siteChanged)
    def siteName(self):
        return self._site.name if self._site else ''

    @Property('QVariantMap', notify=siteChanged)
    def map(self):
        return self._map.as_dict() if self._map else {}

    @Property('QVariantList', notify=pointsChanged)
    def points(self):
        if not self._site:
            return []
        return [{'name': name, 'x': p.x, 'y': p.y, 'yaw': p.yaw}
                for name, p in self._site.points.items()]

    @Property('QVariantList', notify=missionsChanged)
    def missions(self):
        result = []
        for name in self._site.mission_names() if self._site else []:
            try:
                mission = self._site.load_mission(name)
                issues = check(mission, self._site.points, self.starts_loaded())
                error = next((i.message for i in issues if i.blocking), '')
                result.append({'name': name, 'count': len(mission.steps),
                               'loop': mission.loop, 'error': error})
            except SiteError as problem:
                result.append({'name': name, 'count': 0, 'loop': False,
                               'error': str(problem)})
        return result

    @Property('QVariantMap', notify=missionChanged)
    def mission(self):
        if not self._mission_name:
            return {'name': '', 'loop': False, 'steps': [], 'issue': '', 'ready': False}
        issues = check(self._mission, self._site.points, self.starts_loaded())
        steps = []
        for index, step in enumerate(self._mission.steps):
            mine = [i for i in issues if i.step == index]
            worst = next((i for i in mine if i.blocking), mine[0] if mine else None)
            message, blocking = (worst.message, worst.blocking) if worst else ('', False)
            if not message and step.action in ('pick', 'drop') and not self.has_room(step.point):
                message = ('Harita burada yanaşmaya yer göstermiyor. '
                           'Noktanın okunu ya da yerini değiştirin')
            steps.append({'action': step.action, 'point': step.point, 'seconds': step.seconds,
                          'issue': message, 'blocking': blocking})
        whole = next((i.message for i in issues if i.step < 0), '')
        return {'name': self._mission_name, 'loop': self._mission.loop, 'steps': steps,
                'issue': whole, 'ready': not any(i.blocking for i in issues)}

    @Property('QVariantMap', notify=statusChanged)
    def status(self):
        return {**self._status, 'connected': self._connected}

    @Property('QVariantMap', notify=robotChanged)
    def robot(self):
        if self._robot is None:
            return {'known': False, 'x': 0.0, 'y': 0.0, 'yaw': 0.0}
        x, y, yaw = self._robot
        return {'known': True, 'x': x, 'y': y, 'yaw': yaw}

    @Property('QVariantList', notify=pathChanged)
    def path(self):
        return self._path

    # Depo

    @Slot(str)
    @reports_errors
    def openSite(self, name):
        site = Site(self.ros.sites_dir, name)
        site_map = SiteMap(site.map_file)
        self._site, self._map = site, site_map
        self._clear.clear()
        names = site.mission_names()
        self._mission_name, self._mission = '', Mission()
        self.siteChanged.emit()
        self.pointsChanged.emit()
        self.missionsChanged.emit()
        self.missionChanged.emit()
        if names:
            self.openMission(names[0])

    @Slot(str, QUrl, result=bool)
    @reports_errors
    def createSite(self, name, map_url):
        site = Site.create(self.ros.sites_dir, name, map_url.toLocalFile())
        self._sites = list_sites(self.ros.sites_dir)
        self.sitesChanged.emit()
        self.openSite(site.name)
        return True

    # Noktalar

    @Slot(float, float, float, result=str)
    @reports_errors
    def addPoint(self, x, y, yaw):
        name = free_name('Nokta', self._site.points)
        self._site.set_point(name, Point(x, y, yaw))
        self.points_edited()
        return name

    @Slot(result=str)
    @reports_errors
    def addRobotPoint(self):
        if self._robot is None:
            raise SiteError('Robotun yeri bilinmiyor')
        return self.addPoint(*self._robot)

    @Slot(str, float, float, float)
    @reports_errors
    def setPoint(self, name, x, y, yaw):
        yaw = math.remainder(yaw, 2 * math.pi)
        self._site.set_point(name, Point(x, y, yaw))
        self.points_edited()

    @Slot(str, str, result=str)
    @reports_errors
    def renamePoint(self, old, new):
        new = self._site.rename_point(old, new)
        if self._mission_name:
            self._mission = self._site.load_mission(self._mission_name)
        self.points_edited()
        return new

    @Slot(str)
    @reports_errors
    def deletePoint(self, name):
        self._site.delete_point(name)
        self.points_edited()

    # Görevler

    @Slot(str)
    @reports_errors
    def openMission(self, name):
        mission = self._site.load_mission(name)
        self._mission_name, self._mission = name, mission
        self.missionChanged.emit()

    @Slot()
    @reports_errors
    def createMission(self):
        name = free_name('Görev', self._site.mission_names())
        self._site.save_mission(name, Mission())
        self.missionsChanged.emit()
        self.openMission(name)

    @Slot()
    @reports_errors
    def copyMission(self):
        name = free_name(self._mission_name, self._site.mission_names())
        self._site.save_mission(name, self._mission)
        self.missionsChanged.emit()
        self.openMission(name)

    @Slot(str)
    @reports_errors
    def renameMission(self, new):
        try:
            self._mission_name = self._site.rename_mission(self._mission_name, new)
        finally:
            # Ad kabul edilmediyse kutuya eskisi geri gelsin
            self.missionsChanged.emit()
            self.missionChanged.emit()

    @Slot()
    @reports_errors
    def deleteMission(self):
        self._site.delete_mission(self._mission_name)
        self._mission_name, self._mission = '', Mission()
        self.missionsChanged.emit()
        self.missionChanged.emit()
        names = self._site.mission_names()
        if names:
            self.openMission(names[0])

    @Slot(bool)
    @reports_errors
    def setLoop(self, loop):
        self._mission.loop = loop
        self.save_mission()

    @Slot(str, str)
    @reports_errors
    def addStep(self, action, point):
        if action not in ACTIONS:
            raise SiteError(f'Bilinmeyen adım: {action}')
        step = Step(action, point) if action in POINT_ACTIONS else Step(action, seconds=5.0)
        self._mission.steps.append(step)
        self.save_mission()

    @Slot(int, str)
    @reports_errors
    def setStepPoint(self, index, point):
        self._mission.steps[index].point = point
        self.save_mission()

    @Slot(int, float)
    @reports_errors
    def setStepSeconds(self, index, seconds):
        self._mission.steps[index].seconds = seconds
        self.save_mission()

    @Slot(int, int)
    @reports_errors
    def moveStep(self, index, offset):
        steps = self._mission.steps
        if 0 <= index + offset < len(steps):
            steps.insert(index + offset, steps.pop(index))
            self.save_mission()

    @Slot(int)
    @reports_errors
    def removeStep(self, index):
        del self._mission.steps[index]
        self.save_mission()

    # Oynatma

    @Slot(str)
    def startMission(self, name):
        self.ros.start(self.siteName, name, 0)

    @Slot()
    def resumeMission(self):
        self.ros.start(
            self._status['site'], self._status['mission'], self._status['resumeStep'])

    @Slot()
    def stopMission(self):
        self.ros.stop()

    # Yardımcılar

    def starts_loaded(self):
        """Şimdi başlatılacak görev yükle mi başlar; çalışırken yük o görevindir."""
        return self._status['loaded'] and self._status['state'] != 'running'

    def has_room(self, name):
        if name not in self._clear:
            p = self._site.points[name]
            self._clear[name] = self._map.area_is_free((p.x, p.y, p.yaw), *DOCK_AREA)
        return self._clear[name]

    def points_edited(self):
        self._clear.clear()
        QTimer.singleShot(0, self.pointsChanged.emit)
        self.refresh_later()

    def save_mission(self):
        self._site.save_mission(self._mission_name, self._mission)
        self.refresh_later()

    def refresh_later(self):
        """Listeyi, onu değiştiren satırın kendi olayı bittikten sonra yeniler."""
        QTimer.singleShot(0, self.refresh_mission)

    def refresh_mission(self):
        self.missionsChanged.emit()
        self.missionChanged.emit()
