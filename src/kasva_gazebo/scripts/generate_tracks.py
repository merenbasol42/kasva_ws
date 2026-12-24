#!/usr/bin/env python3
"""
Çizgi takip pistlerini üretir ve models/track_<ad>/ altına yazar.

Yeni pist eklemek için TRACKS sözlüğüne kapalı bir eğri ekleyip çalıştırın:

    python3 src/kasva_gazebo/scripts/generate_tracks.py

Her pist (0, 0) noktasından +x yönünde geçecek şekilde yerleştirilir. Robot da
orada doğduğu için her pistte çizginin üzerinde başlar.
"""

from pathlib import Path

import numpy as np

LINE_WIDTH = 0.05   # m
LINE_HEIGHT = 0.002  # m, zeminle çakışmasın diye
STEP = 0.03         # m, çizgi parçalarının boyu
MODELS_DIR = Path(__file__).resolve().parent.parent / 'models'


def oval(t):
    """Yuvarlatılmış dikdörtgene yakın, kolay pist."""
    c, s = np.cos(t), np.sin(t)
    return 3.0 * np.sign(c) * np.abs(c) ** 0.8, 1.6 * np.sign(s) * np.abs(s) ** 0.8


def curvy(t):
    """Sağa ve sola virajlı pist."""
    r = 2.4 + 0.55 * np.sin(3 * t) + 0.15 * np.cos(2 * t)
    return r * np.cos(t), r * np.sin(t)


def eight(t):
    """Ortasında kendini kesen sekiz."""
    return 3.0 * np.sin(t), 3.0 * np.sin(t) * np.cos(t)


TRACKS = {'oval': oval, 'curvy': curvy, 'eight': eight}

MODEL_CONFIG = """<?xml version="1.0"?>
<model>
  <name>track_{name}</name>
  <version>1.0</version>
  <sdf version="1.10">model.sdf</sdf>
  <description>Çizgi takip pisti: {name}. generate_tracks.py ile üretildi.</description>
</model>
"""

MODEL_SDF = """<?xml version="1.0"?>
<!-- generate_tracks.py ile üretildi, elle düzenlemeyin. -->
<sdf version="1.10">
  <model name="track_{name}">
    <static>true</static>
    <link name="link">
      <visual name="line">
        <cast_shadows>false</cast_shadows>
        <geometry>
          <mesh><uri>model://track_{name}/meshes/track.stl</uri></mesh>
        </geometry>
        <material>
          <ambient>0.01 0.01 0.01 1</ambient>
          <diffuse>0.01 0.01 0.01 1</diffuse>
          <specular>0 0 0 1</specular>
        </material>
      </visual>
    </link>
  </model>
</sdf>
"""


def centerline(curve):
    """Eğriyi eşit aralıklı noktalara böler ve başlangıcı orijine taşır."""
    points = np.column_stack(curve(np.linspace(0, 2 * np.pi, 20001)))
    distance = np.concatenate(
        [[0], np.cumsum(np.linalg.norm(np.diff(points, axis=0), axis=1))])
    count = int(distance[-1] / STEP)
    samples = np.linspace(0, distance[-1], count, endpoint=False)
    points = np.column_stack(
        [np.interp(samples, distance, points[:, i]) for i in range(2)])

    tangent = np.roll(points, -1, axis=0) - np.roll(points, 1, axis=0)
    yaw = np.arctan2(tangent[:, 1], tangent[:, 0])
    turn = np.angle(np.exp(1j * (np.roll(yaw, -1) - np.roll(yaw, 1))))
    curvature = np.abs(turn) / (2 * distance[-1] / count)

    # Başlangıç: önündeki bir metrenin en düz olduğu nokta
    window = int(1.0 / STEP)
    ahead = [np.roll(curvature, -i)[:window].max() for i in range(count)]
    start = int(np.argmin(ahead))

    c, s = np.cos(-yaw[start]), np.sin(-yaw[start])
    points = (points - points[start]) @ np.array([[c, -s], [s, c]]).T
    return np.roll(points, -start, axis=0), 1 / curvature.max(), distance[-1]


def ribbon(points):
    """Orta çizgiden LINE_WIDTH genişliğinde, yukarı bakan üçgenler üretir."""
    tangent = np.roll(points, -1, axis=0) - np.roll(points, 1, axis=0)
    tangent /= np.linalg.norm(tangent, axis=1, keepdims=True)
    normal = np.column_stack([-tangent[:, 1], tangent[:, 0]]) * LINE_WIDTH / 2
    height = np.full((len(points), 1), LINE_HEIGHT)
    left = np.hstack([points + normal, height])
    right = np.hstack([points - normal, height])
    left_next, right_next = np.roll(left, -1, axis=0), np.roll(right, -1, axis=0)
    return np.concatenate([
        np.stack([left, right, right_next], axis=1),
        np.stack([left, right_next, left_next], axis=1),
    ])


def write_stl(path, triangles):
    record = np.dtype([('normal', '<f4', 3), ('vertices', '<f4', (3, 3)), ('attr', '<u2')])
    data = np.zeros(len(triangles), dtype=record)
    data['normal'] = (0, 0, 1)
    data['vertices'] = triangles
    header = b'kasva track'.ljust(80, b' ')
    path.write_bytes(header + np.uint32(len(data)).astype('<u4').tobytes() + data.tobytes())


def main():
    for name, curve in TRACKS.items():
        points, min_radius, length = centerline(curve)
        model_dir = MODELS_DIR / f'track_{name}'
        (model_dir / 'meshes').mkdir(parents=True, exist_ok=True)
        (model_dir / 'model.config').write_text(MODEL_CONFIG.format(name=name))
        (model_dir / 'model.sdf').write_text(MODEL_SDF.format(name=name))
        write_stl(model_dir / 'meshes' / 'track.stl', ribbon(points))
        print(f'{name}: uzunluk {length:.1f} m, en dar viraj {min_radius:.2f} m')


if __name__ == '__main__':
    main()
