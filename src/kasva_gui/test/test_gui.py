"""Pencereyi ekransız açar ve fareyle, klavyeyle kullanır."""

import math
import os
from pathlib import Path

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
os.environ.setdefault('QT_QUICK_BACKEND', 'software')
os.environ['ROS_DOMAIN_ID'] = '97'    # açık bir simülasyona bağlanmasın

from kasva_control.missions import Mission, Site, Step  # noqa: E402
from kasva_gui.backend import Backend  # noqa: E402
from kasva_interfaces.msg import MissionStatus  # noqa: E402
from PySide6.QtCore import QObject, QPoint, QPointF, Qt, QUrl  # noqa: E402
from PySide6.QtGui import QGuiApplication, QImage  # noqa: E402
from PySide6.QtQml import QQmlApplicationEngine  # noqa: E402
from PySide6.QtQuickControls2 import QQuickStyle  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
import pytest  # noqa: E402
import rclpy  # noqa: E402

QML = Path(__file__).resolve().parents[1] / 'qml' / 'Main.qml'
LEFT = Qt.MouseButton.LeftButton


@pytest.fixture(scope='session')
def app():
    QQuickStyle.setStyle('Basic')
    return QGuiApplication([])


class Gui:
    """Penceredeki öğeleri objectName ile bulup kullanır."""

    def __init__(self, sites):
        rclpy.init(args=['--ros-args', '-p', f'sites_dir:={sites}'])
        self.sites = sites
        self.backend = Backend()
        self.notices, self.warnings = [], []
        self.backend.notice.connect(self.notices.append)
        self.engine = QQmlApplicationEngine()
        self.engine.warnings.connect(
            lambda items: self.warnings.extend(w.toString() for w in items))
        self.engine.setInitialProperties({'backend': self.backend})
        self.engine.load(QML)
        assert self.engine.rootObjects(), self.warnings
        self.window = self.engine.rootObjects()[0]
        self.backend.start()
        self.settle()

    def settle(self):
        QTest.qWait(120)

    def item(self, name):
        def search(item):
            if item.objectName() == name:
                return item
            for child in item.childItems():
                found = search(child)
                if found:
                    return found
            return None
        found = search(self.window.contentItem())
        assert found, f'{name} yok'
        return found

    def click(self, name):
        item = self.item(name)
        assert item.isEnabled() and item.isVisible(), f'{name} kullanılamıyor'
        center = item.mapToScene(QPointF(item.width() / 2, item.height() / 2)).toPoint()
        QTest.mouseClick(self.window, LEFT, pos=center)
        self.settle()

    def on_map(self, x, y):
        view = self.item('map')
        return view.mapToScene(QPointF(
            view.property('originX') + x * view.property('zoom'),
            view.property('originY') - y * view.property('zoom'))).toPoint()

    def drag(self, start, end):
        QTest.mousePress(self.window, LEFT, pos=start)
        for i in range(1, 6):
            QTest.mouseMove(self.window, start + (end - start) * (i / 5))
            QTest.qWait(10)
        QTest.mouseRelease(self.window, LEFT, pos=end)
        self.settle()

    def type(self, name, text):
        item = self.item(name)
        item.forceActiveFocus()
        item.setProperty('text', '')
        for character in text:
            QTest.keyClick(self.window, character)
        QTest.keyClick(self.window, Qt.Key.Key_Return)
        self.settle()

    def saved(self):
        """Diskteki hali."""
        return Site(self.sites, 'depo')

    def close(self):
        self.window.close()
        del self.window
        del self.engine     # backend'den önce
        self.backend.close()
        rclpy.try_shutdown()


@pytest.fixture
def gui(app, tmp_path):
    image = QImage(200, 160, QImage.Format.Format_Grayscale8)     # 10 x 8 m, boş
    image.fill(254)
    image.save(str(tmp_path / 'bos.png'))
    (tmp_path / 'bos.yaml').write_text(
        'image: bos.png\nresolution: 0.05\norigin: [-1.0, -4.0, 0]\n')
    sites = tmp_path / 'sites'
    site = Site.create(sites, 'depo', tmp_path / 'bos.yaml')
    site.save_mission('Boş', Mission())
    gui = Gui(sites)
    yield gui
    gui.close()
    assert gui.warnings == []


def test_mission_is_built_with_the_mouse_and_saved(gui):
    gui.click('addPoint')
    start = gui.on_map(3.0, 1.0)
    gui.drag(start, start + QPoint(0, -60))     # ekranda yukarı: +y yönü
    points = gui.saved().points
    assert list(points) == ['Nokta 1']
    assert (points['Nokta 1'].x, points['Nokta 1'].y) == pytest.approx((3.0, 1.0), abs=0.03)
    assert points['Nokta 1'].yaw == pytest.approx(math.pi / 2, abs=0.05)

    gui.click('add_pick')       # seçili nokta kendiliğinden gelir
    gui.click('add_wait')
    gui.type('stepSeconds_1', '2,5')
    gui.click('add_drop')
    gui.type('missionName', 'Deneme')
    mission = gui.saved().load_mission('Deneme')
    assert mission.steps == [
        Step('pick', 'Nokta 1'), Step('wait', seconds=2.5), Step('drop', 'Nokta 1')]
    assert gui.saved().mission_names() == ['Deneme']

    gui.click('removeStep_0')
    assert [s.action for s in gui.saved().load_mission('Deneme').steps] == ['wait', 'drop']
    assert gui.backend.mission['ready'] is False    # yük almadan bırakıyor
    assert gui.notices == []


def test_point_is_moved_by_dragging_but_not_by_clicking(gui):
    gui.backend.addPoint(3.0, 1.0, 0.0)
    gui.settle()
    at = gui.on_map(3.0, 1.0)
    gui.drag(at, at + QPoint(2, 2))
    assert gui.saved().points['Nokta 1'].x == 3.0
    gui.drag(at, gui.on_map(5.0, -1.0))
    point = gui.saved().points['Nokta 1']
    assert (point.x, point.y) == pytest.approx((5.0, -1.0), abs=0.03)


def test_renamed_point_stays_in_the_mission(gui):
    gui.backend.addPoint(3.0, 1.0, 0.0)
    gui.backend.addStep('go', 'Nokta 1')
    assert gui.backend.renamePoint('Nokta 1', 'Rampa') == 'Rampa'
    gui.settle()
    assert gui.saved().load_mission('Boş').steps == [Step('go', 'Rampa')]
    gui.backend.deletePoint('Rampa')
    assert 'Boş' in gui.notices[-1]


def test_no_room_to_dock_is_shown(gui):
    gui.backend.addPoint(0.0, 0.0, 0.0)     # arkasında 1 m var, 1.9 m gerekir
    gui.backend.addStep('pick', 'Nokta 1')
    assert 'yer göstermiyor' in gui.backend.mission['steps'][0]['issue']
    gui.backend.setPoint('Nokta 1', 4.0, 0.0, 0.0)
    assert gui.backend.mission['steps'][0]['issue'] == ''


def test_editing_works_but_playing_does_not_without_a_robot(gui):
    gui.backend.addStep('wait', '')
    gui.settle()
    assert gui.item('start').isEnabled() is False
    gui.backend.startMission('Boş')
    assert gui.notices == ['Robota bağlı değil']


def test_load_on_the_robot_matters_only_when_starting(gui):
    gui.backend.addPoint(4.0, 0.0, 0.0)
    gui.backend.addStep('pick', 'Nokta 1')
    for state, ready in ((MissionStatus.RUNNING, True), (MissionStatus.STOPPED, False)):
        gui.backend.on_status(MissionStatus(state=state, loaded=True, mission='Boş'))
        assert gui.backend.mission['ready'] is ready


def test_new_site_copies_the_map(gui, tmp_path):
    assert gui.backend.createSite('İkinci', QUrl.fromLocalFile(str(tmp_path / 'bos.yaml')))
    gui.settle()
    assert gui.backend.sites == ['depo', 'İkinci']
    assert (gui.sites / 'İkinci' / 'harita.png').is_file()
    assert isinstance(gui.window, QObject)
