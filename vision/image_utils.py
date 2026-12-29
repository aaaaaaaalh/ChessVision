from functools import lru_cache

import cv2
import numpy as np


def to_gray(bgr):
    return cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)


def character_mask(crop):
    """Return the dominant glyph colour and a binary mask, ignoring the rim."""
    h, w = crop.shape[:2]
    roi = np.zeros((h, w), np.uint8)
    cv2.ellipse(roi, (w//2, h//2), (int(w*.42), int(h*.42)), 0, 0, 360, 255, -1)
    hsv = cv2.cvtColor(crop, cv2.COLOR_BGR2HSV)
    red = (cv2.inRange(hsv, (0, 90, 100), (12, 255, 255))
           | cv2.inRange(hsv, (168, 90, 100), (180, 255, 255))) & roi
    white = cv2.inRange(hsv, (0, 0, 155), (180, 80, 255)) & roi
    r, w_count = cv2.countNonZero(red), cv2.countNonZero(white)
    if max(r, w_count) < max(6, 0.01 * h * w) or max(r, w_count) < 1.4 * min(r, w_count):
        return None, None
    return ("red", red) if r > w_count else ("white", white)


def normalized(mask):
    x, y, w, h = cv2.boundingRect(mask)
    return cv2.resize(mask[y:y+h, x:x+w], (20, 24), interpolation=cv2.INTER_NEAREST)


@lru_cache(maxsize=1)
def digit_templates():
    """Only for upright synthetic test digits. Never applied to real chess glyphs."""
    templates = {}
    for score in (1, 2, 3, 5, 10):
        im = np.full((33, 33, 3), 20, np.uint8)
        size = 0.44 if score == 10 else 0.55
        (w, h), _ = cv2.getTextSize(str(score), 0, size, 2)
        cv2.putText(im, str(score), (16-w//2, 16+h//2), 0, size, (245,)*3, 2, cv2.LINE_AA)
        templates[score] = normalized(character_mask(im)[1])
    return templates


def synthetic_score(mask):
    glyph = normalized(mask)
    refs = digit_templates()
    return min(refs, key=lambda k: cv2.norm(glyph, refs[k], cv2.NORM_L1))
