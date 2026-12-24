import cv2
import numpy as np
import pytest

from kasva_control.line_detection import detect_line

WIDTH, HEIGHT = 640, 480


def floor():
    return np.full((HEIGHT, WIDTH, 3), 200, np.uint8)


def detect(image):
    return detect_line(image, threshold=70, roi_top=0.35, roi_bottom=0.75, min_area=0.003)


@pytest.mark.parametrize('x, expected', [(320, 0.0), (160, -0.5), (480, 0.5)])
def test_offset_matches_line_position(x, expected):
    image = floor()
    cv2.line(image, (x, 0), (x, HEIGHT), (0, 0, 0), 40)
    assert detect(image).offset == pytest.approx(expected, abs=0.02)


def test_empty_floor_has_no_line():
    assert detect(floor()) is None


def test_small_speck_is_ignored():
    image = floor()
    cv2.circle(image, (320, 260), 5, (0, 0, 0), -1)
    assert detect(image) is None


def test_line_outside_band_is_ignored():
    image = floor()
    image[:100] = 0
    assert detect(image) is None


def test_shadow_is_not_a_line():
    image = floor()
    image[:, 100:300] = 110
    assert detect(image) is None
