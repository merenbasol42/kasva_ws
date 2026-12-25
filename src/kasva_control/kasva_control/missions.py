"""
Depo ve görev dosyalarını okur, yazar, denetler. ROS'tan bağımsızdır.

Her depo bir klasördür:

    depo/site.yaml            harita, noktalar, simülasyon ayarı
    depo/missions/<ad>.yaml   görevler
    depo/harita.yaml, .pgm    Nav2 haritası

Görevin adımları: go (noktaya git), pick (noktadaki rafı al), drop (rafı noktaya
bırak), wait (saniye kadar bekle). Al ve bırak adımları noktaya kendisi gider.
"""

from dataclasses import dataclass, field
import math
import os
from pathlib import Path
import shutil
import unicodedata

import yaml

from .messages import CodedError, message

POINT_ACTIONS = ('go', 'pick', 'drop')
ACTIONS = (*POINT_ACTIONS, 'wait')


class SiteError(CodedError):
    """Depo ya da görev dosyası kullanılamıyor."""


@dataclass
class Point:
    """Haritada yer. yaw, robotun rafın altına giriş yönüdür (rad)."""

    x: float
    y: float
    yaw: float = 0.0


@dataclass
class Step:
    """Görevin bir adımı."""

    action: str
    point: str = ''
    seconds: float = 0.0


@dataclass
class Mission:
    """Adımlar ve döngü ayarı."""

    steps: list = field(default_factory=list)
    loop: bool = False


@dataclass(frozen=True)
class Issue:
    """Denetimde bulunan sorun. blocking ise görev başlatılamaz."""

    step: int       # -1: görevin tamamı
    message: dict
    blocking: bool = True


def clean_name(name):
    """Dosya adı olarak da kullanılan adı düzeltir, uygun değilse SiteError verir."""
    name = ' '.join(unicodedata.normalize('NFC', name).split())
    if not name:
        raise SiteError('error.name_empty')
    if len(name) > 60:
        raise SiteError('error.name_too_long')
    if name.startswith('.') or any(c in '/\\' or not c.isprintable() for c in name):
        raise SiteError('error.name_invalid')
    return name


def list_sites(root):
    return sorted(p.parent.name for p in Path(root).glob('*/site.yaml'))


def read_yaml(path):
    try:
        data = yaml.safe_load(path.read_text(encoding='utf-8'))
    except (OSError, UnicodeDecodeError, yaml.YAMLError) as error:
        raise SiteError('error.file_unreadable', file=path.name, error=str(error)) from error
    if not isinstance(data, dict):
        raise SiteError('error.file_invalid', file=path.name)
    return data


def write_yaml(path, data):
    """Yarım dosya kalmasın diye önce yanına yazar, sonra yerine koyar."""
    temporary = path.with_name(f'.{path.name}.tmp')
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        temporary.write_text(
            yaml.safe_dump(data, allow_unicode=True, sort_keys=False), encoding='utf-8')
        os.replace(temporary, path)
    except OSError as error:
        raise SiteError('error.file_not_saved', file=path.name, error=error.strerror) from error


def number(value):
    value = float(value)
    if not math.isfinite(value):
        raise ValueError('sayı sonlu değil')
    return value


class Site:
    """Bir depo. Değiştiren her işlem dosyaya hemen yazılır."""

    def __init__(self, root, name):
        self.path = Path(root) / clean_name(name)
        self.name = self.path.name
        self.data = read_yaml(self.path / 'site.yaml')
        self.map_file = self.path / str(self.data.get('map', 'harita.yaml'))
        self.simulation = self.data.get('simulation') or {}
        try:
            self.points = {
                str(key): Point(number(p['x']), number(p['y']), number(p.get('yaw', 0.0)))
                for key, p in (self.data.get('points') or {}).items()}
        except (AttributeError, KeyError, TypeError, ValueError) as error:
            raise SiteError('error.points_corrupt', site=self.name) from error

    @classmethod
    def create(cls, root, name, map_yaml, simulation=None):
        """Haritayı yeni bir klasöre kopyalayıp boş bir depo açar."""
        path = Path(root) / clean_name(name)
        if path.exists():
            raise SiteError('error.site_exists', name=path.name)
        map_yaml = Path(map_yaml)
        info = read_yaml(map_yaml)
        image = map_yaml.parent / str(info.get('image', ''))
        if not image.is_file() or 'resolution' not in info or 'origin' not in info:
            raise SiteError('error.not_a_map', file=map_yaml.name)
        try:
            path.mkdir(parents=True)
            shutil.copyfile(image, path / f'harita{image.suffix}')
        except OSError as error:
            raise SiteError('error.site_not_created', error=error.strerror) from error
        write_yaml(path / 'harita.yaml', {**info, 'image': f'harita{image.suffix}'})
        write_yaml(path / 'site.yaml', {
            'map': 'harita.yaml', **({'simulation': simulation} if simulation else {}),
            'points': {}})
        return cls(root, path.name)

    # Noktalar

    def save_points(self):
        self.data['points'] = {
            name: {'x': round(p.x, 3), 'y': round(p.y, 3), 'yaw': round(p.yaw, 4)}
            for name, p in self.points.items()}
        write_yaml(self.path / 'site.yaml', self.data)

    def set_point(self, name, point):
        self.points[clean_name(name)] = point
        self.save_points()

    def rename_point(self, old, new):
        """Adı görevlerin içinde de değiştirir."""
        new = clean_name(new)
        if new == old:
            return new
        if new in self.points:
            raise SiteError('error.point_exists', name=new)
        self.points = {new if name == old else name: p for name, p in self.points.items()}
        self.save_points()
        for name in self.missions_using(old):
            mission = self.load_mission(name)
            for step in mission.steps:
                if step.point == old:
                    step.point = new
            self.save_mission(name, mission)
        return new

    def delete_point(self, name):
        users = self.missions_using(name)
        if users:
            raise SiteError('error.point_in_use', name=name, missions=', '.join(users))
        del self.points[name]
        self.save_points()

    # Görevler

    def mission_path(self, name):
        return self.path / 'missions' / f'{clean_name(name)}.yaml'

    def mission_names(self):
        return sorted(p.stem for p in (self.path / 'missions').glob('*.yaml')
                      if not p.name.startswith('.'))

    def missions_using(self, point):
        users = []
        for name in self.mission_names():
            try:
                if any(step.point == point for step in self.load_mission(name).steps):
                    users.append(name)
            except SiteError:
                pass    # bozuk dosya, açılınca bildirilir
        return users

    def load_mission(self, name):
        path = self.mission_path(name)
        if not path.is_file():
            raise SiteError('error.mission_not_found', name=name)
        data = read_yaml(path)
        try:
            steps = [Step(str(s['action']), str(s.get('point', '')),
                          number(s.get('seconds', 0.0))) for s in data.get('steps') or []]
        except (AttributeError, KeyError, TypeError, ValueError) as error:
            raise SiteError('error.steps_corrupt', name=name) from error
        return Mission(steps, bool(data.get('loop', False)))

    def save_mission(self, name, mission):
        steps = [
            {'action': s.action, 'seconds': round(s.seconds, 1)} if s.action == 'wait'
            else {'action': s.action, 'point': s.point} for s in mission.steps]
        write_yaml(self.mission_path(name), {'loop': mission.loop, 'steps': steps})

    def rename_mission(self, old, new):
        new = clean_name(new)
        if new != old:
            if self.mission_path(new).exists():
                raise SiteError('error.mission_exists', name=new)
            self.mission_path(old).rename(self.mission_path(new))
        return new

    def delete_mission(self, name):
        self.mission_path(name).unlink(missing_ok=True)


def free_name(base, taken):
    """Alınmamış bir ad bulur: 'Nokta 1', 'Nokta 2'..."""
    index = 1
    while f'{base} {index}' in taken:
        index += 1
    return f'{base} {index}'


def check(mission, points, loaded=False, start=0, loop=None):
    """
    Görevi adım adım kafadan oynatıp sorunları bulur.

    loaded, robotun başlarken yüklü olup olmadığıdır. Döngüde ikinci tur da
    oynatılır: ilk turda sorunsuz olan bir görev ikincide takılabilir.
    """
    steps = mission.steps
    if not steps:
        return [Issue(-1, message('issue.no_steps'))]
    if not 0 <= start < len(steps):
        return [Issue(-1, message('issue.step_not_found', step=start + 1))]
    order = list(range(start, len(steps)))
    if mission.loop if loop is None else loop:
        order += range(len(steps))

    issues = []
    rack_at = {}    # nokta -> görev sırasında oraya raf bırakıldı mı / oradan alındı mı

    def report(index, code, blocking=True, **values):
        issue = Issue(index, message(code, **values), blocking)
        if issue not in issues:
            issues.append(issue)

    for index in order:
        step = steps[index]
        if step.action not in ACTIONS:
            report(index, 'error.unknown_action', action=step.action)
            continue
        if step.action == 'wait':
            if step.seconds <= 0:
                report(index, 'issue.wait_is_zero')
            continue
        if not step.point:
            report(index, 'issue.no_point')
            continue
        if step.point not in points:
            report(index, 'issue.point_not_found', point=step.point)
            continue
        rack = rack_at.get(step.point)
        if step.action == 'pick':
            if loaded:
                report(index, 'issue.already_loaded')
            elif rack is False:
                report(index, 'issue.rack_already_taken', False)
            loaded = True
            rack_at[step.point] = False
        elif step.action == 'drop':
            if not loaded:
                report(index, 'issue.not_loaded')
            elif rack:
                report(index, 'issue.place_already_filled', False)
            loaded = False
            rack_at[step.point] = True
        elif rack:
            report(index, 'issue.rack_in_the_way', False)
    return issues
