"""
Robottaki depo dosyalarını cihazların komutlarıyla düzenler.

ROS'tan ve ağdan bağımsızdır. Dosyalar her işlemde yeniden okunur: elle ya da
başka bir programla yapılan değişikliğin üstüne eski hali yazılmaz.
"""

import math
from pathlib import Path
from tempfile import TemporaryDirectory

from kasva_control.missions import (
    ACTIONS, check, clean_name, free_name, list_sites, Mission, Point, POINT_ACTIONS, read_yaml,
    Site, SiteError, Step, write_yaml)

from .site_map import SiteMap

# Rafa girip çıkmak için boş olması gereken alan, noktanın çerçevesinde (m):
# robot 1.5 m geriden yanaşır, raf yarım metreye yakın genişliktedir
DOCK_AREA = (-1.9, 0.4, 0.45)
IMAGE_TYPES = ('.pgm', '.png', '.bmp')      # Nav2'nin okuyabildikleri


def text(command, key):
    value = command.get(key)
    if not isinstance(value, str):
        raise SiteError(f"'{key}' metin olmalı")
    return value


def number(command, key):
    value = command.get(key)
    try:
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            value = float(value)
            if math.isfinite(value):
                return value
    except OverflowError:
        pass
    raise SiteError(f"'{key}' sayı olmalı")


def read_point(command):
    yaw = math.remainder(number(command, 'yaw'), 2 * math.pi)
    return Point(number(command, 'x'), number(command, 'y'), yaw)


def read_step(data):
    if not isinstance(data, dict):
        raise SiteError('Adım beklenen biçimde değil')
    action = text(data, 'action')
    if action not in ACTIONS:
        raise SiteError(f'Bilinmeyen adım: {action}')
    if action in POINT_ACTIONS:
        return Step(action, text(data, 'point'))
    return Step(action, seconds=number(data, 'seconds'))


def existing_point(site, name):
    if name not in site.points:
        raise SiteError(f"'{name}' adında bir nokta yok")
    return name


class Library:
    """Depoların klasörü."""

    def __init__(self, root):
        self.root = root
        self.maps = {}      # depo -> (dosyaların zamanı, harita)
        self.edits = {
            'add_point': self.add_point,
            'set_point': self.set_point,
            'rename_point': self.rename_point,
            'delete_point': self.delete_point,
            'create_mission': self.create_mission,
            'copy_mission': self.copy_mission,
            'save_mission': self.save_mission,
            'rename_mission': self.rename_mission,
            'delete_mission': self.delete_mission,
        }

    def sites(self):
        return list_sites(self.root)

    def edit(self, site_name, command):
        """Komutu uygular. Yeni ad oluştuysa onu verir."""
        return self.edits[command['op']](Site(self.root, site_name), command)

    def create_site(self, name, map_yaml, image, image_name):
        """Cihazdan gelen harita dosyalarıyla yeni depo açar, adını verir."""
        suffix = Path(image_name).suffix.lower()
        if suffix not in IMAGE_TYPES:
            raise SiteError(f"Harita görüntüsü şunlardan biri olmalı: {', '.join(IMAGE_TYPES)}")
        with TemporaryDirectory() as folder:
            source = Path(folder, 'harita.yaml')
            source.write_bytes(map_yaml)
            source.with_suffix(suffix).write_bytes(image)
            # Görüntünün yazılı yolu haritanın çıkarıldığı bilgisayara aittir
            write_yaml(source, {**read_yaml(source), 'image': f'harita{suffix}'})
            SiteMap(source)     # açılmayan harita depoya girmesin
            return Site.create(self.root, name, source).name

    # Cihaza gidenler

    def map(self, site):
        """Haritayı okur; dosyası değişmedikçe bir kez."""
        try:
            stamp = [p.stat().st_mtime_ns for p in sorted(site.map_file.parent.iterdir())
                     if p.stem == site.map_file.stem]
        except OSError as error:
            raise SiteError(f'{site.name} haritası okunamadı') from error
        known = self.maps.get(site.name)
        if known is None or known[0] != stamp:
            known = self.maps[site.name] = (stamp, SiteMap(site.map_file))
        return known[1]

    def map_view(self, site_name):
        return {'site': site_name, **self.map(Site(self.root, site_name)).as_dict()}

    def view(self, site_name, loaded):
        """Deponun noktaları ve denetlenmiş görevleri. loaded: görevler yükle mi başlar."""
        site = Site(self.root, site_name)
        site_map = self.map(site)
        cramped = {
            name for name, p in site.points.items()
            if not site_map.area_is_free((p.x, p.y, p.yaw), *DOCK_AREA)}
        missions = []
        for name in site.mission_names():
            try:
                mission = site.load_mission(name)
            except SiteError as error:
                missions.append({'name': name, 'loop': False, 'steps': [],
                                 'issue': str(error), 'ready': False})
                continue
            issues = check(mission, site.points, loaded)
            missions.append({
                'name': name, 'loop': mission.loop,
                'steps': [self.step_view(step, [i for i in issues if i.step == index], cramped)
                          for index, step in enumerate(mission.steps)],
                'issue': next((i.message for i in issues if i.step < 0), ''),
                'ready': not any(i.blocking for i in issues)})
        return {
            'site': site.name,
            'points': [{'name': name, 'x': p.x, 'y': p.y, 'yaw': p.yaw}
                       for name, p in site.points.items()],
            'missions': missions}

    @staticmethod
    def step_view(step, issues, cramped):
        worst = next((i for i in issues if i.blocking), issues[0] if issues else None)
        message, blocking = (worst.message, worst.blocking) if worst else ('', False)
        if not message and step.action in ('pick', 'drop') and step.point in cramped:
            message = ('Harita burada yanaşmaya yer göstermiyor. '
                       'Noktanın okunu ya da yerini değiştirin')
        return {'action': step.action, 'point': step.point, 'seconds': step.seconds,
                'issue': message, 'blocking': blocking}

    # Düzenleme komutları

    # Yeni ad, cihazın dilindeki 'name' ile başlar: Nokta 1, Point 1

    def add_point(self, site, command):
        name = free_name(clean_name(text({'name': 'Nokta', **command}, 'name')), site.points)
        site.set_point(name, read_point(command))
        return name

    def set_point(self, site, command):
        site.set_point(existing_point(site, text(command, 'name')), read_point(command))

    def rename_point(self, site, command):
        return site.rename_point(
            existing_point(site, text(command, 'name')), text(command, 'new_name'))

    def delete_point(self, site, command):
        site.delete_point(existing_point(site, text(command, 'name')))

    def create_mission(self, site, command):
        name = free_name(
            clean_name(text({'name': 'Görev', **command}, 'name')), site.mission_names())
        site.save_mission(name, Mission())
        return name

    def copy_mission(self, site, command):
        source = text(command, 'name')
        mission = site.load_mission(source)
        name = free_name(source, site.mission_names())
        site.save_mission(name, mission)
        return name

    def save_mission(self, site, command):
        """Görevin tamamını yazar. Silinmiş görev, geç gelen bir kayıtla geri gelmez."""
        name = self.existing_mission(site, command)
        steps, loop = command.get('steps'), command.get('loop')
        if not isinstance(steps, list) or not isinstance(loop, bool):
            raise SiteError('Görev beklenen biçimde değil')
        site.save_mission(name, Mission([read_step(step) for step in steps], loop))

    def rename_mission(self, site, command):
        return site.rename_mission(
            self.existing_mission(site, command), text(command, 'new_name'))

    def delete_mission(self, site, command):
        site.delete_mission(self.existing_mission(site, command))

    @staticmethod
    def existing_mission(site, command):
        name = text(command, 'name')
        if not site.mission_path(name).is_file():
            raise SiteError(f"'{name}' adında bir görev yok")
        return name
