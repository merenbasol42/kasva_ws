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

    corridor_half_width: float = 0.42  # m, dönerken köşelerin süpürdüğü yarıçap + pay
    side_half_width: float = 0.34      # m, robotun yarı genişliği + pay
    lookahead: float = 2.0             # m, bundan uzaktaki engeller önemsiz
    min_clearance: float = 0.60        # m, bundan kapalı yönler elenir
    goal_weight: float = 1.0
    clearance_weight: float = 2.0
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


def transform(points, x, y, yaw):
    """(N, 2) noktaları, (x, y, yaw) konumundaki çerçeveden üst çerçeveye taşır."""
    cos, sin = np.cos(yaw), np.sin(yaw)
    return points @ np.array([[cos, sin], [-sin, cos]]) + [x, y]


def inverse_transform(points, x, y, yaw):
    """Üst çerçevedeki noktaları (x, y, yaw) konumundaki çerçeveye taşır."""
    cos, sin = np.cos(yaw), np.sin(yaw)
    return (points - [x, y]) @ np.array([[cos, -sin], [sin, cos]])


def out_of_view(points, angle_min, angle_max, max_distance):
    """
    Lidarın göremediği yakın noktaları seçer (lidar çerçevesinde).

    Görüş alanındakiler atılır, onların yerini yeni tarama alır.
    """
    angles = np.arctan2(points[:, 1], points[:, 0])
    hidden = (angles < angle_min) | (angles > angle_max)
    return points[hidden & (np.hypot(points[:, 0], points[:, 1]) < max_distance)]


def clearances(points, headings, half_width, limit):
    """
    Her yön için koridordaki ilk engele olan mesafeyi verir (en çok limit).

    half_width tek sayı ya da her nokta için ayrı değer olabilir.
    """
    cos, sin = np.cos(headings)[:, None], np.sin(headings)[:, None]
    x, y = points[:, 0], points[:, 1]
    forward = cos * x + sin * y
    lateral = cos * y - sin * x
    blocking = (forward > 0) & (np.abs(lateral) < half_width)
    distance = np.where(blocking, forward, limit)
    return np.minimum(distance.min(axis=1, initial=limit), limit)


def choose_heading(
        points, goal_bearing, goal_distance, previous, config, side_points=np.empty((0, 2))):
    """
    Gidilecek yönü seçer ve (yön, boş mesafe) döndürür.

    Yönler robotun önüne göre radyandır. previous bir önceki seçimdir, yoksa
    None verilir. Her yön kapalıysa None döner.

    side_points, lidarın görmediği yan ve arkadaki engellerdir. Onlara dar koridor
    uygulanır; geniş koridorla robot dar geçitte her yönü kapalı sanıp kalır.
    """
    # Hedefin arkasındaki engeller yolu kapatmaz
    limit = min(config.lookahead, goal_distance)
    headings = np.append(HEADINGS, goal_bearing)
    half_widths = np.repeat(
        [config.corridor_half_width, config.side_half_width], [len(points), len(side_points)])
    clear = clearances(np.vstack([points, side_points]), headings, half_widths, limit)
    free = clear >= min(config.min_clearance, limit)
    if not free.any():
        return None

    cost = (config.goal_weight * np.abs(wrap(headings - goal_bearing))
            + config.clearance_weight * (1 - clear / limit))
    if previous is not None:
        cost += config.smooth_weight * np.abs(wrap(headings - previous))
    best = np.argmin(np.where(free, cost, np.inf))
    return float(headings[best]), float(clear[best])
