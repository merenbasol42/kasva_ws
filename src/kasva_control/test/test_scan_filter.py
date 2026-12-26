import math

from kasva_control.geometry import transform
from kasva_control.rack import LEG_RADIUS, LEGS
from kasva_control.scan_filter import crop, on_carried_rack
import numpy as np
import pytest

LIDAR = (0.29, 0.0, 0.0)
FIELD = math.radians(230)
STEP = math.radians(0.2)


@pytest.mark.parametrize('first, step', [(-math.pi, STEP), (0.0, STEP), (math.pi, -STEP)])
def test_only_the_open_side_is_kept_whichever_way_the_lidar_turns(first, step):
    order, angles = crop(first, step, 1800, FIELD)
    assert len(order) == pytest.approx(1151, abs=1)
    assert np.abs(angles).max() <= FIELD / 2 + 1e-6
    # Alıcılar ışının açısını angle_min + i * angle_increment ile bulur
    assert np.diff(angles) == pytest.approx(STEP)
    raw = first + step * order
    assert np.cos(raw - angles) == pytest.approx(1.0)


def seen(points, angles, width):
    """Her ışının points'teki en yakın noktaya uzaklığı; width: noktaların yarıçapı."""
    local = points - LIDAR[:2]
    distance = np.linalg.norm(local, axis=1)
    bearing = np.arctan2(local[:, 1], local[:, 0])
    hit = np.abs(angles[:, None] - bearing) < np.arcsin(width / distance)
    return np.where(hit, distance - width, np.inf).min(axis=1)


@pytest.mark.parametrize('shift', [(0.0, 0.0, 0.0), (0.03, -0.02, 0.05)])
def test_legs_of_the_carried_rack_are_removed(shift):
    angles = crop(-math.pi, STEP, 1800, FIELD)[1]
    ranges = seen(transform(LEGS, *shift), angles, LEG_RADIUS)
    assert np.isfinite(ranges).sum() > 50       # iki ön ayak görüş alanında
    assert np.array_equal(on_carried_rack(ranges, angles, LIDAR), np.isfinite(ranges))


def test_obstacles_beside_the_carried_rack_stay():
    angles = crop(-math.pi, STEP, 1800, FIELD)[1]
    beside = np.array([[0.20, 0.50], [0.20, -0.50], [0.45, 0.38], [0.6, 0.0]])
    ranges = seen(beside, angles, 0.01)
    assert np.isfinite(ranges).any()
    assert not on_carried_rack(ranges, angles, LIDAR).any()
