import math

from kasva_control.geometry import inverse_transform, scan_to_points, transform
import numpy as np
import pytest


def test_scan_to_points_drops_invalid_ranges():
    points = scan_to_points([1.0, math.inf, math.nan, 0.01, 2.0], 0.0, math.pi / 2, 0.1, 10.0)
    assert points == pytest.approx(np.array([[1.0, 0.0], [2.0, 0.0]]), abs=1e-9)


def test_transform_moves_points_to_parent_frame():
    points = np.array([[1.0, 0.0], [0.0, 2.0]])
    moved = transform(points, 0.3, 0.1, math.pi / 2)
    assert moved == pytest.approx(np.array([[0.3, 1.1], [-1.7, 0.1]]))
    assert inverse_transform(moved, 0.3, 0.1, math.pi / 2) == pytest.approx(points)
