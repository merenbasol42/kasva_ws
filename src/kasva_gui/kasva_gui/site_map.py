"""Depo haritası: görüntü, metre-piksel ilişkisi ve boş yer denetimi."""

import math

from kasva_control.missions import read_yaml, SiteError
from PySide6.QtCore import QUrl
from PySide6.QtGui import QImage


class SiteMap:
    """Nav2 biçimindeki harita (.yaml + görüntü)."""

    def __init__(self, map_file):
        info = read_yaml(map_file)
        image_file = map_file.parent / str(info.get('image', ''))
        self.image = QImage(str(image_file)).convertToFormat(QImage.Format.Format_Grayscale8)
        if self.image.isNull():
            raise SiteError(f'Harita görüntüsü açılamadı: {image_file.name}')
        try:
            self.resolution = float(info['resolution'])
            self.x, self.y = float(info['origin'][0]), float(info['origin'][1])
            occupied = float(info.get('occupied_thresh', 0.65))
            self.negate = bool(info.get('negate', 0))
        except (IndexError, KeyError, TypeError, ValueError) as error:
            raise SiteError(f'{map_file.name} beklenen biçimde değil') from error
        self.occupied = occupied * 255
        self.url = QUrl.fromLocalFile(str(image_file)).toString()

    def is_free(self, x, y):
        """Engel yoksa ve haritanın içindeyse True."""
        column = math.floor((x - self.x) / self.resolution)
        row = self.image.height() - 1 - math.floor((y - self.y) / self.resolution)
        if not (0 <= column < self.image.width() and 0 <= row < self.image.height()):
            return False
        gray = self.image.pixelColor(column, row).red()
        return (gray if self.negate else 255 - gray) < self.occupied

    def area_is_free(self, pose, x_from, x_to, half_width):
        """Verilen konuma göre dikdörtgen bir alanın boş olup olmadığına bakar."""
        px, py, yaw = pose
        cos, sin = math.cos(yaw), math.sin(yaw)
        step = self.resolution
        for i in range(int((x_to - x_from) / step) + 1):
            for j in range(int(2 * half_width / step) + 1):
                along, across = x_from + i * step, -half_width + j * step
                if not self.is_free(px + cos * along - sin * across,
                                    py + sin * along + cos * across):
                    return False
        return True

    def as_dict(self):
        """QML'in kullanacağı değerler."""
        return {'source': self.url, 'width': self.image.width(),
                'height': self.image.height(), 'resolution': self.resolution,
                'x': self.x, 'y': self.y}
