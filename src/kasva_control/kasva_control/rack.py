"""
Yük rafını lidarla bulma ve düz bir çizgide sürme hesapları. ROS'tan bağımsızdır.

Konumlar (x, y, yaw) üçlüsüdür: metre, metre, radyan.
"""

import math

import numpy as np

from .heading_planner import inverse_transform, transform, wrap

# Rafın ayakları, raf çerçevesinde (kasva_gazebo/models/load_rack/model.sdf ile aynı)
LEGS = np.array([[0.20, 0.38], [0.20, -0.38], [-0.20, 0.38], [-0.20, -0.38]])
LEG_RADIUS = 0.025


def compose(parent, child):
    """Üst çerçevedeki parent konumuna göre verilen child'ı üst çerçeveye taşır."""
    x, y = transform(np.array([child[:2]], dtype=float), *parent)[0]
    return float(x), float(y), float(wrap(parent[2] + child[2]))


def fit_rack(points, guess, gate=0.19, iterations=10):
    """
    Lidar noktalarından rafın konumunu bulur; en az üç ayak görülmüyorsa None döner.

    points ile guess aynı çerçevededir. guess rafın beklenen yeridir; ayakların
    beklenen yerinden gate'ten uzak noktalar rafa ait sayılmaz. points ayakların
    yüzeyi değil merkezi olmalıdır (push_back).
    """
    pose = guess
    for _ in range(iterations):
        expected = transform(LEGS, *pose)
        distance = np.linalg.norm(points[:, None] - expected[None], axis=2)
        nearest = distance.argmin(axis=1) if len(points) else np.empty(0, dtype=int)
        close = distance.min(axis=1, initial=np.inf) < gate
        seen = [i for i in range(len(LEGS)) if (close & (nearest == i)).any()]
        if len(seen) < 3:
            return None
        centers = np.array([points[close & (nearest == i)].mean(axis=0) for i in seen])
        pose = rigid_fit(LEGS[seen], centers)
    residual = np.linalg.norm(transform(LEGS[seen], *pose) - centers, axis=1).max()
    return pose if residual < 0.05 else None


def rigid_fit(source, target):
    """source noktalarını target'a en iyi oturtan (x, y, yaw) konumunu bulur."""
    a, b = source - source.mean(axis=0), target - target.mean(axis=0)
    yaw = math.atan2((a[:, 0] * b[:, 1] - a[:, 1] * b[:, 0]).sum(), (a * b).sum())
    x, y = target.mean(axis=0) - transform(source.mean(axis=0)[None], 0.0, 0.0, yaw)[0]
    return float(x), float(y), yaw


def push_back(points, depth):
    """Lidar çerçevesindeki noktaları ışın yönünde depth kadar uzağa iter."""
    distance = np.linalg.norm(points, axis=1, keepdims=True)
    return points * (1 + depth / distance)


def line_command(pose, target, max_speed, reverse=False):
    """
    Robotu target'tan geçen, target yönündeki doğru üzerinde target'a sürer.

    (hız, dönüş, kalan mesafe) döndürür; kalan mesafe hedef geçilince eksi olur.
    """
    x, y = inverse_transform(np.array([pose[:2]], dtype=float), *target)[0]
    yaw_error = wrap(pose[2] - target[2])
    direction = -1.0 if reverse else 1.0
    remaining = -direction * x
    # Doğrudan uzaksa ona doğru eğik gider, yaklaştıkça doğruya paralel olur
    desired = -direction * math.atan(3.0 * y)
    turn = float(np.clip(2.5 * wrap(desired - yaw_error), -0.6, 0.6))
    speed = float(np.clip(1.0 * remaining, 0.03, max_speed))
    # Yön hatası büyükse önce dön
    speed *= max(0.0, 1 - abs(wrap(desired - yaw_error)) / 0.3)
    return direction * speed, turn, float(remaining)


def is_blocked(points, half_width, x_from, x_to):
    """Robotun önündeki dikdörtgende engel var mı (robot çerçevesinde)."""
    return bool(((points[:, 0] > x_from) & (points[:, 0] < x_to)
                 & (np.abs(points[:, 1]) < half_width)).any())
