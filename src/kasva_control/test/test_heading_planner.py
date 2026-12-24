import math

from kasva_control.heading_planner import choose_heading, PlannerConfig, scan_to_points
import numpy as np
import pytest

CONFIG = PlannerConfig()
EMPTY = np.empty((0, 2))


def wall(x, y_from, y_to):
    y = np.arange(y_from, y_to, 0.02)
    return np.column_stack([np.full_like(y, x), y])


@pytest.mark.parametrize('bearing', [0.0, 0.7, -2.0])
def test_open_space_heads_straight_to_goal(bearing):
    heading, _ = choose_heading(EMPTY, bearing, 5.0, None, CONFIG)
    assert heading == pytest.approx(bearing)


def test_goes_around_on_the_open_side():
    # Engel solda daha uzun, sağdan geçmek kısa
    heading, _ = choose_heading(wall(1.0, -0.3, 1.5), 0.0, 5.0, None, CONFIG)
    assert math.radians(-90) < heading < math.radians(-10)


def test_gap_narrower_than_robot_is_not_entered():
    points = np.vstack([wall(0.35, -3.0, -0.2), wall(0.35, 0.2, 3.0)])
    heading, _ = choose_heading(points, 0.0, 5.0, None, CONFIG)
    assert abs(heading) > math.radians(30)


def test_gap_wider_than_robot_is_used():
    points = np.vstack([wall(0.8, -3.0, -0.45), wall(0.8, 0.45, 3.0)])
    heading, _ = choose_heading(points, 0.0, 5.0, None, CONFIG)
    assert heading == pytest.approx(0.0, abs=math.radians(5))


def test_obstacle_behind_goal_is_ignored():
    heading, clearance = choose_heading(wall(1.0, -1.0, 1.0), 0.0, 0.6, None, CONFIG)
    assert heading == pytest.approx(0.0)
    assert clearance == pytest.approx(0.6)


def test_surrounded_returns_none():
    angles = np.radians(np.arange(0, 360, 2))
    ring = 0.35 * np.column_stack([np.cos(angles), np.sin(angles)])
    assert choose_heading(ring, 0.0, 5.0, None, CONFIG) is None


def test_scan_to_points_drops_invalid_ranges():
    points = scan_to_points([1.0, math.inf, math.nan, 0.01, 2.0], 0.0, math.pi / 2, 0.1, 10.0)
    assert points == pytest.approx(np.array([[1.0, 0.0], [2.0, 0.0]]), abs=1e-9)
