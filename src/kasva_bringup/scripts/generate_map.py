#!/usr/bin/env python3
"""
Deponun Nav2 haritasını (sites/depo/harita.pgm, harita.yaml) dünya dosyasından üretir.

SLAM haritası bir derece kadar yatık çıkabiliyor, bu da rafın bırakıldığı yeri
kaydırıyor. Dünya zaten bilindiği için harita doğrudan çizilir. Dünyadaki duvar, raf ya da
engeller değişince yeniden çalıştırın:

    python3 src/kasva_bringup/scripts/generate_map.py
"""

import math
from pathlib import Path
import xml.etree.ElementTree as ET

import numpy as np

SRC = Path(__file__).resolve().parents[2]
WORLD = SRC / 'kasva_gazebo' / 'worlds' / 'warehouse.sdf'
MAP = SRC / 'kasva_bringup' / 'sites' / 'depo' / 'harita'
RESOLUTION = 0.05       # m
LIDAR_HEIGHT = 0.135    # m, haritaya yalnızca lidarın gördüğü yükseklik girer
FREE, OCCUPIED = 254, 0


def read_pose(element):
    text = element.findtext('pose')
    return [float(v) for v in text.split()] if text else [0.0] * 6


def read_obstacles():
    """Lidar yüksekliğindeki sabit cisimler: (x, y, yaw, tür, boyutlar)."""
    obstacles = []
    for model in ET.parse(WORLD).getroot().iter('model'):
        mx, my, mz, _, _, model_yaw = read_pose(model)
        for collision in model.iter('collision'):
            x, y, z, _, _, yaw = read_pose(collision)
            box = collision.find('geometry/box/size')
            cylinder = collision.find('geometry/cylinder')
            if box is not None:
                size = [float(v) for v in box.text.split()]
            elif cylinder is not None:
                size = [float(cylinder.findtext('radius')), 0.0,
                        float(cylinder.findtext('length'))]
            else:
                continue    # zemin
            if abs(mz + z - LIDAR_HEIGHT) > size[2] / 2:
                continue
            cos, sin = math.cos(model_yaw), math.sin(model_yaw)
            obstacles.append((mx + cos * x - sin * y, my + sin * x + cos * y,
                              model_yaw + yaw, 'box' if box is not None else 'cylinder', size))
    return obstacles


def main():
    obstacles = read_obstacles()
    x_min = min(o[0] for o in obstacles) - 0.5
    x_max = max(o[0] for o in obstacles) + 0.5
    y_min = min(o[1] for o in obstacles) - 0.5
    y_max = max(o[1] for o in obstacles) + 0.5

    xs = np.arange(x_min + RESOLUTION / 2, x_max, RESOLUTION)
    ys = np.arange(y_min + RESOLUTION / 2, y_max, RESOLUTION)
    gx, gy = np.meshgrid(xs, ys)
    image = np.full(gx.shape, FREE, dtype=np.uint8)
    # Tam sınıra düşen hücreler boş kalsın. Yoksa yuvarlama duvarın yalnızca bir yanını
    # kalınlaştırır, harita dünyaya göre birkaç santimetre kayar
    half_cell = RESOLUTION / 2 - 1e-6
    for x, y, yaw, kind, size in obstacles:
        dx, dy = gx - x, gy - y
        if kind == 'box':
            along = np.cos(yaw) * dx + np.sin(yaw) * dy
            across = -np.sin(yaw) * dx + np.cos(yaw) * dy
            inside = ((np.abs(along) <= size[0] / 2 + half_cell)
                      & (np.abs(across) <= size[1] / 2 + half_cell))
        else:
            inside = np.hypot(dx, dy) <= size[0] + half_cell
        image[inside] = OCCUPIED

    # Görüntünün ilk satırı haritanın en üstü (en büyük y)
    header = f'P5\n{image.shape[1]} {image.shape[0]}\n255\n'.encode()
    MAP.with_suffix('.pgm').write_bytes(header + image[::-1].tobytes())
    MAP.with_suffix('.yaml').write_text(
        f'image: {MAP.name}.pgm\nmode: trinary\nresolution: {RESOLUTION}\n'
        f'origin: [{x_min:.3f}, {y_min:.3f}, 0]\n'
        'negate: 0\noccupied_thresh: 0.65\nfree_thresh: 0.196\n')
    print(f'{MAP}.pgm: {image.shape[1]}x{image.shape[0]} hücre, {len(obstacles)} engel')


if __name__ == '__main__':
    main()
