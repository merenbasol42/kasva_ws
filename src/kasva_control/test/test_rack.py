import math

from kasva_control.heading_planner import transform
from kasva_control.rack import compose, fit_rack, is_blocked, LEGS, line_command
import numpy as np
import pytest

RACK = (3.0, 1.0, 0.4)


def leg_points(pose, legs=LEGS):
    rng = np.random.default_rng(0)
    points = np.repeat(transform(legs, *pose), 20, axis=0)
    return points + rng.normal(0, 0.01, points.shape)


def test_rack_is_found_from_a_wrong_guess():
    wall = np.column_stack([np.linspace(1, 5, 50), np.full(50, 2.5)])
    points = np.vstack([leg_points(RACK), wall])
    found = fit_rack(points, (3.08, 0.93, 0.3))
    assert found == pytest.approx(RACK, abs=0.02)


def test_one_hidden_leg_is_tolerated_two_are_not():
    assert fit_rack(leg_points(RACK, LEGS[:3]), RACK) == pytest.approx(RACK, abs=0.02)
    assert fit_rack(leg_points(RACK, LEGS[:2]), RACK) is None


def test_empty_place_has_no_rack():
    assert fit_rack(np.empty((0, 2)), RACK) is None


@pytest.mark.parametrize('reverse', [False, True])
def test_line_drive_reaches_target_aligned(reverse):
    target = (2.0, -1.0, 2.5)
    start = (1.5 if reverse else -1.5, 0.15, 0.15)
    x, y, yaw = compose(target, start)
    for _ in range(2000):
        speed, turn, remaining = line_command((x, y, yaw), target, 0.2, reverse)
        if remaining < 0.005:
            break
        x += speed * math.cos(yaw) * 0.05
        y += speed * math.sin(yaw) * 0.05
        yaw += turn * 0.05
    assert (x, y) == pytest.approx(target[:2], abs=0.02)
    assert yaw == pytest.approx(target[2], abs=0.04)


def test_only_obstacles_in_the_corridor_block():
    assert is_blocked(np.array([[0.5, 0.1]]), 0.3, 0.32, 0.65)
    assert not is_blocked(np.array([[0.5, 0.38], [1.0, 0.0]]), 0.3, 0.32, 0.65)
