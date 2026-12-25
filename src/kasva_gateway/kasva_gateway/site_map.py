"""Depo haritası ve taranan harita: cihaza gidecek görüntü, boş yer denetimi, kayıt."""

import base64
import io
import math

from kasva_control.missions import read_yaml, SiteError
import numpy as np
from PIL import Image
import yaml

# Nav2'nin haritayı kaydederken kullandığı eşikler ve renkler. Bilinmeyen yerin rengi
# (255 - 205) / 255 = 0.19608'dir; free_thresh ondan küçük olmazsa boş sayılır
OCCUPIED_THRESH, FREE_THRESH = 0.65, 0.196
OCCUPIED, FREE, UNKNOWN = 0, 254, 205


def map_view(image, resolution, x, y):
    """Haritanın cihaza gönderilecek hali. Tarayıcılar PGM açamadığı için görüntü PNG olur."""
    png = io.BytesIO()
    image.save(png, 'PNG')
    return {'png': base64.b64encode(png.getvalue()).decode('ascii'),
            'width': image.width, 'height': image.height,
            'resolution': resolution, 'x': x, 'y': y}


class SiteMap:
    """Nav2 biçimindeki harita (.yaml + görüntü)."""

    def __init__(self, map_file):
        info = read_yaml(map_file)
        image_file = map_file.parent / str(info.get('image', ''))
        try:
            with Image.open(image_file) as image:
                self.image = image.convert('L')
        except (OSError, ValueError, Image.DecompressionBombError) as error:
            raise SiteError('error.image_unreadable', file=image_file.name) from error
        try:
            self.resolution = float(info['resolution'])
            self.x, self.y = float(info['origin'][0]), float(info['origin'][1])
            occupied = float(info.get('occupied_thresh', 0.65)) * 255
            negate = bool(info.get('negate', 0))
            if not (self.resolution > 0 and math.isfinite(
                    self.resolution + self.x + self.y + occupied)):
                raise ValueError('ölçüler geçersiz')
        except (IndexError, KeyError, TypeError, ValueError) as error:
            raise SiteError('error.file_invalid', file=map_file.name) from error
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
        return map_view(self.image, self.resolution, self.x, self.y)


class ScanMap:
    """SLAM'in o ana kadar çıkardığı harita (nav_msgs/OccupancyGrid)."""

    def __init__(self, grid):
        info = grid.info
        self.resolution = round(info.resolution, 6)     # float32: 0.05 değil 0.0500000007
        self.x, self.y = info.origin.position.x, info.origin.position.y
        # Hücreler doluluk yüzdesidir, bilinmiyorsa -1. Görüntünün ilk satırı en büyük y'dir
        cells = np.array(grid.data, dtype=np.int8).reshape(info.height, info.width)[::-1]
        self.pixels = np.full(cells.shape, UNKNOWN, dtype=np.uint8)
        self.pixels[(cells >= 0) & (cells <= FREE_THRESH * 100)] = FREE
        self.pixels[cells >= OCCUPIED_THRESH * 100] = OCCUPIED

    def same_as(self, other):
        return (other is not None and (self.x, self.y) == (other.x, other.y)
                and np.array_equal(self.pixels, other.pixels))

    def as_dict(self):
        return map_view(Image.fromarray(self.pixels), self.resolution, self.x, self.y)

    def files(self):
        """map_saver'ın yazacağı dosyalar: .yaml ve görüntünün içeriği, görüntünün adı."""
        height, width = self.pixels.shape
        info = {'image': 'harita.pgm', 'mode': 'trinary', 'resolution': self.resolution,
                'origin': [self.x, self.y, 0], 'negate': 0,
                'occupied_thresh': OCCUPIED_THRESH, 'free_thresh': FREE_THRESH}
        return (yaml.safe_dump(info, sort_keys=False).encode(),
                f'P5\n{width} {height}\n255\n'.encode() + self.pixels.tobytes(),
                info['image'])
