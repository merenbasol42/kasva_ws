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

POINT_ACTIONS = ('go', 'pick', 'drop')
ACTIONS = (*POINT_ACTIONS, 'wait')


class SiteError(Exception):
    """Depo ya da görev dosyası kullanılamıyor; ileti kullanıcıya gösterilir."""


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
    message: str
    blocking: bool = True


def clean_name(name):
    """Dosya adı olarak da kullanılan adı düzeltir, uygun değilse SiteError verir."""
    name = ' '.join(unicodedata.normalize('NFC', name).split())
    if not name:
        raise SiteError('Ad boş olamaz')
    if len(name) > 60:
        raise SiteError('Ad en çok 60 karakter olabilir')
    if name.startswith('.') or any(c in '/\\' or not c.isprintable() for c in name):
        raise SiteError('Ad nokta ile başlayamaz, / ve \\ içeremez')
    return name


def list_sites(root):
    return sorted(p.parent.name for p in Path(root).glob('*/site.yaml'))


def read_yaml(path):
    try:
        data = yaml.safe_load(path.read_text(encoding='utf-8'))
    except (OSError, UnicodeDecodeError, yaml.YAMLError) as error:
        raise SiteError(f'{path.name} okunamadı: {error}') from error
    if not isinstance(data, dict):
        raise SiteError(f'{path.name} beklenen biçimde değil')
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
        raise SiteError(f'{path.name} kaydedilemedi: {error.strerror}') from error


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
            raise SiteError(f'{self.name}/site.yaml içindeki noktalar bozuk') from error

    @classmethod
    def create(cls, root, name, map_yaml):
        """Haritayı yeni bir klasöre kopyalayıp boş bir depo açar."""
        path = Path(root) / clean_name(name)
        if path.exists():
            raise SiteError(f"'{path.name}' adında bir depo zaten var")
        map_yaml = Path(map_yaml)
        info = read_yaml(map_yaml)
        image = map_yaml.parent / str(info.get('image', ''))
        if not image.is_file() or 'resolution' not in info or 'origin' not in info:
            raise SiteError(f'{map_yaml.name} bir harita dosyası değil')
        try:
            path.mkdir(parents=True)
            shutil.copyfile(image, path / f'harita{image.suffix}')
        except OSError as error:
            raise SiteError(f'Depo oluşturulamadı: {error.strerror}') from error
        write_yaml(path / 'harita.yaml', {**info, 'image': f'harita{image.suffix}'})
        write_yaml(path / 'site.yaml', {'map': 'harita.yaml', 'points': {}})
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
            raise SiteError(f"'{new}' adında bir nokta zaten var")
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
            raise SiteError(f"'{name}' şu görevlerde kullanılıyor: {', '.join(users)}")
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
            raise SiteError(f"'{name}' adında bir görev yok")
        data = read_yaml(path)
        try:
            steps = [Step(str(s['action']), str(s.get('point', '')),
                          number(s.get('seconds', 0.0))) for s in data.get('steps') or []]
        except (AttributeError, KeyError, TypeError, ValueError) as error:
            raise SiteError(f"'{name}' görevinin adımları bozuk") from error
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
                raise SiteError(f"'{new}' adında bir görev zaten var")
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
        return [Issue(-1, 'Görevde adım yok')]
    if not 0 <= start < len(steps):
        return [Issue(-1, f'Görevde {start + 1}. adım yok')]
    order = list(range(start, len(steps)))
    if mission.loop if loop is None else loop:
        order += range(len(steps))

    issues = []
    rack_at = {}    # nokta -> görev sırasında oraya raf bırakıldı mı / oradan alındı mı

    def report(index, message, blocking=True):
        issue = Issue(index, message, blocking)
        if issue not in issues:
            issues.append(issue)

    for index in order:
        step = steps[index]
        if step.action not in ACTIONS:
            report(index, f"Bilinmeyen adım: '{step.action}'")
            continue
        if step.action == 'wait':
            if step.seconds <= 0:
                report(index, 'Bekleme süresi sıfırdan büyük olmalı')
            continue
        if not step.point:
            report(index, 'Nokta seçilmedi')
            continue
        if step.point not in points:
            report(index, f"'{step.point}' noktası bu depoda yok")
            continue
        rack = rack_at.get(step.point)
        if step.action == 'pick':
            if loaded:
                report(index, 'Robotun üstünde zaten yük var, önce bırakmalı')
            elif rack is False:
                report(index, 'Buradaki raf görevde zaten alınıyor. Yerine yenisi '
                              'konmazsa görev burada durur', False)
            loaded = True
            rack_at[step.point] = False
        elif step.action == 'drop':
            if not loaded:
                report(index, 'Robotun üstünde yük yok, önce almalı')
            elif rack:
                report(index, 'Buraya görevde zaten raf bırakılıyor. Yer boşalana kadar '
                              'robot bekler', False)
            loaded = False
            rack_at[step.point] = True
        elif rack:
            report(index, 'Bu noktada görevde bırakılan raf duruyor, robot oraya '
                          'gidemeyebilir', False)
    return issues
