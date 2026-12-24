"""
Lidar taramasından engelsiz ve hedefe yakın bir yön seçer. ROS'tan bağımsızdır.

Aday yönlerin her biri için robotun genişliğinde bir koridor düşünülür ve bu
koridorda engele kadar olan boş mesafe bulunur. Yeterince açık yönler arasından
hedefe yakın, açık ve önceki seçimle uyumlu olan seçilir.
"""

from dataclasses import dataclass

import numpy as np


@dataclass
class PlannerConfig:
    """Yön seçme ayarları."""

    corridor_half_width: float = 0.30  # m, robotun yarı genişliği + pay
    lookahead: float = 2.0             # m, bundan uzaktaki engeller önemsiz
    min_clearance: float = 0.45        # m, bundan kapalı yönler elenir
    goal_weight: float = 1.0
    clearance_weight: float = 1.5
    smooth_weight: float = 0.4


HEADINGS = np.radians(np.arange(-180, 180, 5))


def wrap(angle):
    """Açıyı [-pi, pi) aralığına getirir."""
    return (angle + np.pi) % (2 * np.pi) - np.pi


def scan_to_points(ranges, angle_min, angle_increment, range_min, range_max):
    """Geçerli ölçümleri (N, 2) boyutlu x-y noktalarına çevirir."""
    ranges = np.asarray(ranges, dtype=float)
    angles = angle_min + angle_increment * np.arange(len(ranges))
    valid = np.isfinite(ranges) & (ranges >= range_min) & (ranges <= range_max)
    return np.column_stack(
        [ranges[valid] * np.cos(angles[valid]), ranges[valid] * np.sin(angles[valid])])


def clearances(points, headings, half_width, limit):
    """Her yön için koridordaki ilk engele olan mesafeyi verir (en çok limit)."""
    cos, sin = np.cos(headings)[:, None], np.sin(headings)[:, None]
    x, y = points[:, 0], points[:, 1]
    forward = cos * x + sin * y
    lateral = cos * y - sin * x
    blocking = (forward > 0) & (np.abs(lateral) < half_width)
    distance = np.where(blocking, forward, limit)
    return np.minimum(distance.min(axis=1, initial=limit), limit)


def choose_heading(points, goal_bearing, goal_distance, previous, config):
    """
    Gidilecek yönü seçer ve (yön, boş mesafe) döndürür.

    Yönler robotun önüne göre radyandır. previous bir önceki seçimdir, yoksa
    None verilir. Her yön kapalıysa None döner.
    """
    # Hedefin arkasındaki engeller yolu kapatmaz
    limit = min(config.lookahead, goal_distance)
    headings = np.append(HEADINGS, goal_bearing)
    clear = clearances(points, headings, config.corridor_half_width, limit)
    free = clear >= min(config.min_clearance, limit)
    if not free.any():
        return None

    cost = (config.goal_weight * np.abs(wrap(headings - goal_bearing))
            + config.clearance_weight * (1 - clear / limit))
    if previous is not None:
        cost += config.smooth_weight * np.abs(wrap(headings - previous))
    best = np.argmin(np.where(free, cost, np.inf))
    return float(headings[best]), float(clear[best])
