"""Lidar noktaları ve konumlar için ortak hesaplar. ROS'tan bağımsızdır."""

import numpy as np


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
