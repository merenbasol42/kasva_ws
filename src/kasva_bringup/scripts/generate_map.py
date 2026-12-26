#!/usr/bin/env python3
"""
Bir deponun Nav2 haritasını (harita.pgm, harita.yaml) Gazebo dünyasından üretir.

SLAM haritası bir derece kadar yatık çıkabiliyor, bu da rafın bırakıldığı yeri
kaydırıyor. Dünya zaten bilindiği için harita doğrudan çizilir. Dünyadaki duvar, raf ya da
engeller değişince yeniden çalıştırın:

    python3 src/kasva_bringup/scripts/generate_map.py                 # warehouse -> sites/depo
    python3 src/kasva_bringup/scripts/generate_map.py <dünya> <depo>  # başka dünya ve depo

Sabit (static) modellerin kutu ve silindirleri çizilir; model dünyanın içine yazılmış ya da
models/ klasöründen <include> ile eklenmiş olabilir. Taşınabilir raflar sabit değildir, çizilmez.
"""

import argparse
import math
from pathlib import Path
import xml.etree.ElementTree as ET

import numpy as np

SRC = Path(__file__).resolve().parents[2]
WORLDS = SRC / 'kasva_simulate' / 'worlds'
MODELS = SRC / 'kasva_simulate' / 'models'
SITES = SRC / 'kasva_bringup' / 'sites'
RESOLUTION = 0.05       # m
LIDAR_HEIGHT = 0.135    # m, haritaya yalnızca lidarın gördüğü yükseklik girer
FREE, OCCUPIED = 254, 0


def read_pose(element):
    text = element.findtext('pose')
    return [float(v) for v in text.split()] if text else [0.0] * 6


def read_models(world_file):
    """Dünyadaki modeller ve yerleri; <include> ile eklenenler dosyalarından okunur."""
    world = ET.parse(world_file).getroot().find('world')
    for model in world.findall('model'):
        yield model, read_pose(model)
    for include in world.findall('include'):
        name = include.findtext('uri').removeprefix('model://')
        yield ET.parse(MODELS / name / 'model.sdf').getroot().find('model'), read_pose(include)


def read_obstacles(world_file):
    """Lidar yüksekliğindeki sabit cisimler: (x, y, yaw, tür, boyutlar)."""
    obstacles = []
    for model, (mx, my, mz, _, _, model_yaw) in read_models(world_file):
        if model.findtext('static') != 'true':
            continue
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
    parser = argparse.ArgumentParser(description='Gazebo dünyasından depo haritası üretir')
    parser.add_argument('world', nargs='?', default='warehouse', help='worlds/ içindeki dünya')
    parser.add_argument('site', nargs='?', default='depo', help='sites/ içindeki depo klasörü')
    args = parser.parse_args()
    world_file, site = WORLDS / f'{args.world}.sdf', SITES / args.site
    if not world_file.is_file():
        parser.error(f'dünya yok: {world_file}')
    if not site.is_dir():
        parser.error(f'depo klasörü yok: {site}')

    obstacles = read_obstacles(world_file)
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
    half_cell = RESOLUTION / 2 - 1e-4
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
    (site / 'harita.pgm').write_bytes(header + image[::-1].tobytes())
    (site / 'harita.yaml').write_text(
        f'image: harita.pgm\nmode: trinary\nresolution: {RESOLUTION}\n'
        f'origin: [{x_min:.3f}, {y_min:.3f}, 0]\n'
        'negate: 0\noccupied_thresh: 0.65\nfree_thresh: 0.196\n')
    print(f'{site}/harita.pgm: {image.shape[1]}x{image.shape[0]} hücre, {len(obstacles)} engel')


if __name__ == '__main__':
    main()
