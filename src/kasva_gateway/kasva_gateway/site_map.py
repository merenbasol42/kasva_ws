"""Depo haritası: cihaza gidecek görüntü ve boş yer denetimi."""

import base64
import io
import math

from kasva_control.missions import read_yaml, SiteError
import numpy as np
from PIL import Image


class SiteMap:
    """Nav2 biçimindeki harita (.yaml + görüntü)."""

    def __init__(self, map_file):
        info = read_yaml(map_file)
        image_file = map_file.parent / str(info.get('image', ''))
        try:
            with Image.open(image_file) as image:
                self.image = image.convert('L')
        except (OSError, ValueError, Image.DecompressionBombError) as error:
            raise SiteError(f'Harita görüntüsü açılamadı: {image_file.name}') from error
        try:
            self.resolution = float(info['resolution'])
            self.x, self.y = float(info['origin'][0]), float(info['origin'][1])
            occupied = float(info.get('occupied_thresh', 0.65)) * 255
            negate = bool(info.get('negate', 0))
            if not (self.resolution > 0 and math.isfinite(
                    self.resolution + self.x + self.y + occupied)):
                raise ValueError('ölçüler geçersiz')
        except (IndexError, KeyError, TypeError, ValueError) as error:
            raise SiteError(f'{map_file.name} beklenen biçimde değil') from error
        gray = np.asarray(self.image, dtype=float)
        self.free = (gray if negate else 255 - gray) < occupied

    def area_is_free(self, pose, x_from, x_to, half_width):
        """Verilen konuma göre dikdörtgen alan boş ve haritanın içinde mi."""
        px, py, yaw = pose
        cos, sin = math.cos(yaw), math.sin(yaw)
        step = self.resolution
        along, across = np.meshgrid(
            x_from + step * np.arange(int((x_to - x_from) / step) + 1),
            -half_width + step * np.arange(int(2 * half_width / step) + 1))
        columns = np.floor((px + cos * along - sin * across - self.x) / step)
        rows = np.floor((py + sin * along + cos * across - self.y) / step)
        height, width = self.free.shape
        if (columns.min() < 0 or columns.max() >= width
                or rows.min() < 0 or rows.max() >= height):
            return False
        return bool(self.free[height - 1 - rows.astype(int), columns.astype(int)].all())

    def as_dict(self):
        """Cihaza gönderilecek hali. Tarayıcılar PGM açamadığı için görüntü PNG olur."""
        png = io.BytesIO()
        self.image.save(png, 'PNG')
        return {'png': base64.b64encode(png.getvalue()).decode('ascii'),
                'width': self.image.width, 'height': self.image.height,
                'resolution': self.resolution, 'x': self.x, 'y': self.y}
