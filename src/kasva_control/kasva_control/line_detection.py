"""Kamera görüntüsünde koyu çizgiyi bulur. ROS'tan bağımsızdır."""

from dataclasses import dataclass

import cv2
import numpy as np


@dataclass
class Line:
    """Görüntüde bulunan çizgi."""

    offset: float         # -1: sol kenar, 0: orta, +1: sağ kenar
    center: tuple         # (x, y) piksel, tam görüntüde
    contour: np.ndarray   # tam görüntü koordinatlarında


def detect_line(image, threshold, roi_top, roi_bottom, min_area):
    """
    Açık zemindeki koyu çizgiyi arar, bulamazsa None döndürür.

    roi_top ve roi_bottom bakılacak yatay bandın sınırlarıdır (0: üst, 1: alt).
    min_area, bandın alanına oranla en küçük çizgi alanıdır.
    """
    height, width = image.shape[:2]
    top, bottom = int(height * roi_top), int(height * roi_bottom)
    gray = cv2.cvtColor(image[top:bottom], cv2.COLOR_BGR2GRAY)
    mask = cv2.inRange(gray, 0, threshold)
    contours, _ = cv2.findContours(
        mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE, offset=(0, top))
    if not contours:
        return None

    contour = max(contours, key=cv2.contourArea)
    moments = cv2.moments(contour)
    if moments['m00'] < max(min_area * mask.size, 1.0):
        return None

    x = moments['m10'] / moments['m00']
    y = moments['m01'] / moments['m00']
    return Line(offset=2 * x / width - 1, center=(int(x), int(y)), contour=contour)


def draw_debug(image, line, roi_top, roi_bottom):
    """Bakılan bandı ve bulunan çizgiyi görüntünün üzerine çizer."""
    height, width = image.shape[:2]
    top, bottom = int(height * roi_top), int(height * roi_bottom)
    cv2.rectangle(image, (0, top), (width - 1, bottom), (255, 160, 0), 1)
    cv2.line(image, (width // 2, top), (width // 2, bottom), (0, 0, 255), 1)
    if line is None:
        cv2.putText(image, 'CIZGI YOK', (10, 30),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 0, 255), 2)
    else:
        cv2.drawContours(image, [line.contour], -1, (0, 200, 0), 2)
        cv2.circle(image, line.center, 5, (0, 0, 255), -1)
    return image
