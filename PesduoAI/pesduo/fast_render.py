import cv2
import numpy as np
from PIL import Image

from .warehouse import PALETTE, SHELVES

VERSION = "fast-1"


def poly(array, points, color):
    cv2.fillConvexPoly(array, np.asarray(points, dtype=np.int32), color, lineType=cv2.LINE_8)


def rectangle(x, y, w, h):
    return [(x, y), (x + w, y), (x + w, y + h), (x, y + h)]


def shade(color, factor):
    return tuple(min(255, round(c * factor)) for c in color)


def faces(kind, x, y, w, h, depth):
    if kind == "cone":
        return [
            (rectangle(x, y + h - 7, w, 7), 0.70),
            (
                [
                    (x + 4, y + h - 7),
                    (x + w // 2 - 4, y),
                    (x + w // 2 + 4, y),
                    (x + w - 4, y + h - 7),
                ],
                1.0,
            ),
            (
                [
                    (x + w * 0.26, y + h * 0.56),
                    (x + w * 0.74, y + h * 0.56),
                    (x + w * 0.81, y + h * 0.70),
                    (x + w * 0.19, y + h * 0.70),
                ],
                2.7,
            ),
        ]
    if kind == "barrel":
        pts = [
            (x + w * 0.20, y),
            (x + w * 0.80, y),
            (x + w, y + h * 0.12),
            (x + w, y + h * 0.88),
            (x + w * 0.80, y + h),
            (x + w * 0.20, y + h),
            (x, y + h * 0.88),
            (x, y + h * 0.12),
        ]
        return [
            (pts, 0.89),
            (rectangle(x + 4, y + h * 0.25, w - 8, 4), 1.18),
            (rectangle(x + 4, y + h * 0.73, w - 8, 4), 1.18),
        ]
    if kind == "pallet":
        return [
            (rectangle(x, y + h - 5, w, 5), 0.72),
            (rectangle(x, y, w, 7), 1.12),
            (rectangle(x, y + 7, w * 0.2, h - 12), 0.85),
            (rectangle(x + w * 0.40, y + 7, w * 0.2, h - 12), 0.85),
            (rectangle(x + w * 0.80, y + 7, w * 0.2, h - 12), 0.85),
        ]
    parts = [
        ([(x, y), (x + w, y), (x + w + depth, y - depth), (x + depth, y - depth)], 1.20),
        (
            [
                (x + w, y),
                (x + w + depth, y - depth),
                (x + w + depth, y + h - depth),
                (x + w, y + h),
            ],
            0.66,
        ),
        (rectangle(x, y, w, h), 1.0),
    ]
    if kind == "crate":
        parts.extend(
            [
                (
                    [
                        (x + 2, y + 2),
                        (x + 7, y + 2),
                        (x + w - 2, y + h - 7),
                        (x + w - 2, y + h - 2),
                    ],
                    0.61,
                ),
                (
                    [
                        (x + w - 2, y + 2),
                        (x + w - 7, y + 2),
                        (x + 2, y + h - 7),
                        (x + 2, y + h - 2),
                    ],
                    0.61,
                ),
            ]
        )
    else:
        parts.append((rectangle(x + w // 2 - 3, y, 6, h), 1.29))
    return parts


def render(scene, output):
    width, height = scene["width"], scene["height"]
    ygrid, xgrid = np.mgrid[:height, :width]
    rng = np.random.default_rng(scene["seed"])
    glow = 34 * np.exp(
        -(
            ((xgrid - width * 0.53) / (width * 0.68)) ** 2
            + ((ygrid - height * 0.32) / (height * 0.73)) ** 2
        )
    )
    grain = rng.normal(0, 1.25, (height, width))
    bg = np.clip(22 + glow + grain, 0, 255)
    rgb = np.stack((bg * 0.85, bg * 0.94, bg), axis=-1).astype(np.uint8)
    mask = np.zeros((height, width), dtype=np.uint16)
    scale = width * 0.114
    skew = scene["camera_x"] * 15

    for x in range(46, width - 20, 44):
        cv2.line(rgb, (x, 40), (x, height - 45), (45, 51, 54), 1)
    for level in SHELVES:
        shelf_y = round(height * 0.90 - level * scale)
        poly(
            rgb,
            [(63, shelf_y), (width - 68, shelf_y), (width - 50, shelf_y - 11), (81, shelf_y - 11)],
            (89, 94, 96),
        )
        cv2.rectangle(rgb, (63, shelf_y), (width - 68, shelf_y + 9), (64, 74, 81), -1)
        cv2.line(rgb, (63, shelf_y + 1), (width - 68, shelf_y + 1), (115, 123, 125), 1)
    for x in (58, width - 68):
        cv2.rectangle(rgb, (x, 85), (x + 8, height - 55), (89, 98, 103), -1)

    projected = []
    for obj in sorted(scene["objects"], key=lambda item: (-item["y"], item["id"])):
        w = round(obj["width"] * scale)
        h = round(obj["height"] * scale)
        x = round(width / 2 + obj["x"] * scale - w / 2 + obj["y"] * skew)
        bottom = round(height * 0.90 - obj["z"] * scale + obj["y"] * -12)
        projected.append((obj, x, bottom, w, h))
        cv2.ellipse(rgb, (x + w // 2 + 5, bottom + 2), (w // 2 + 6, 4), 0, 0, 360, (37, 42, 44), -1)
    totals = {}
    for obj, x, bottom, w, h in projected:
        glyph = np.zeros_like(mask, dtype=np.uint8)
        color = PALETTE[obj["color"]]
        for points, brightness in faces(obj["kind"], x, bottom - h, w, h, 10):
            poly(rgb, points, shade(color, brightness))
            poly(glyph, points, 1)
        active = glyph != 0
        totals[str(obj["id"])] = int(np.count_nonzero(active))
        mask[active] = obj["id"]

    Image.fromarray(rgb).save(output / "image.png")
    Image.fromarray(mask).save(output / "mask.png")
    return totals
