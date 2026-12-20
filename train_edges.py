"""Regenerate the sharpening lookup table from synthetic strokes only."""
from pathlib import Path

import cv2 as cv
import numpy as np


def train():
    sums = np.zeros((256, 511), np.float64)
    counts = np.zeros_like(sums)
    rng = np.random.default_rng(128)
    for _ in range(12):
        image = np.full((720, 1280), 255, np.uint8)
        for top in [120, 260, 440, 580]:
            space = int(rng.integers(9, 19))
            for i in range(5):
                y = top + space*i
                cv.line(image, (60, y), (1220, y), 0, 1, cv.LINE_AA)
            for x in range(85, 1210, 40):
                y = top + int(rng.integers(-4, 13))*space//2
                cv.ellipse(image, (x, y), (space*2//3, space//2), -20, 0, 360,
                           0, int(rng.choice([-1, 2, 3])), cv.LINE_AA)
                cv.line(image, (x+space//2, y), (x+space//2, y-3*space), 0, 2, cv.LINE_AA)
                cv.circle(image, (x+space, y), 2, 0, -1, cv.LINE_AA)
        for sigma in (0, .4, .6, .85, 1.1, 1.45):
            blurred = cv.GaussianBlur(image, (0, 0), sigma) if sigma else image
            keys = blurred.astype(np.int32)*512 + 255 - cv.GaussianBlur(blurred, (0, 0), .95)
            counts += np.bincount(keys.ravel(), minlength=sums.size).reshape(sums.shape)
            errors = image.astype(float) - blurred
            sums += np.bincount(keys.ravel(), weights=errors.ravel(), minlength=sums.size).reshape(sums.shape)
    pred = cv.GaussianBlur(sums, (0, 0), 2)/(cv.GaussianBlur(counts, (0, 0), 2)+10)
    d = np.arange(-255, 256)
    pred = np.where(pred*d > 0, np.sign(pred)*np.minimum(np.abs(pred), np.abs(d)*1.55), 0)
    return np.rint(np.clip(pred, -48, 48)).astype('int8')


if __name__ == '__main__':
    np.save(Path(__file__).with_name('edge-model.npy'), train())
