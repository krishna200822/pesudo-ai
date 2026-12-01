import random

import cv2
import numpy as np
from PIL import Image

from .truth import InvalidQuestion, answer
from .warehouse import PALETTE

VARIANT_VERSION = "warehouse-variants-1"
OPTIONS = {
    "occluder": ("adversarial", "Rack occlusion"),
    "brightness": ("robustness", "Reduced brightness"),
    "gaussian_noise": ("robustness", "Gaussian noise"),
    "blur": ("robustness", "Gaussian blur"),
}


def modify_scene(scene, severity, targets):
    rng = random.Random(scene["seed"] + 8319)
    stock = scene["objects"]
    candidates = [obj for obj in stock if obj["id"] in targets] or stock
    target = rng.choice(candidates)
    shift = (0.42, 0.31, 0.20)[severity - 1] * target["width"]
    toward_center = -1 if target["x"] > 0 else 1
    added = {
        **target,
        "id": max(obj["id"] for obj in stock) + 1,
        "x": round(target["x"] + shift * toward_center, 4),
        "y": round(target["y"] - 0.59, 4),
        "height": round(target["height"] * (0.77 + 0.055 * severity), 4),
        "color": rng.choice([color for color in PALETTE if color != target["color"]]),
    }
    return {**scene, "objects": [*stock, added], "difficulty": "hard"}


def shift_pixels(source, destination, kind, severity, seed):
    with Image.open(source) as image:
        original = np.asarray(image, dtype=np.uint8)
    if kind == "brightness":
        modified = original.astype(np.float32) * (1 - 0.12 * severity)
        modified = np.clip(np.rint(modified), 0, 255).astype(np.uint8)
    elif kind == "gaussian_noise":
        rng = np.random.default_rng(seed + 11777)
        noise = rng.normal(0, (3, 7, 12)[severity - 1], original.shape)
        modified = np.clip(np.rint(original + noise), 0, 255).astype(np.uint8)
    else:
        modified = cv2.GaussianBlur(original, (0, 0), (0.65, 1.15, 1.85)[severity - 1])
    Image.fromarray(modified).save(destination)
    return original, modified


def degraded_references(output, images, visibility):
    if images is None:
        return set()
    source, modified = (cv2.cvtColor(img, cv2.COLOR_RGB2GRAY) for img in images)
    with Image.open(output / "mask.png") as image:
        mask = np.asarray(image, dtype=np.int32)
    degraded = set()
    for obj in visibility:
        if not obj["clear"]:
            continue
        target = (mask == obj["id"]).astype(np.uint8)
        area = target > 0
        boundary = (cv2.dilate(target, np.ones((7, 7), np.uint8)) > 0) & (mask == 0)
        level = float(modified[area].mean())
        if level < 16:
            degraded.add(obj["id"])
        elif boundary.any():
            before = abs(float(source[area].mean()) - float(source[boundary].mean()))
            after = abs(level - float(modified[boundary].mean()))
            if before >= 18 and after < 8:
                degraded.add(obj["id"])
    return degraded


def repeated_questions(source_scene, scene, visibility, scene_id, degraded):
    pairs = []
    for old in source_scene["questions"]:
        if old["validation"]["status"] != "valid":
            continue
        question = {
            **old,
            "id": f"{scene_id}-{old['category']}",
            "source_question_id": old["id"],
            "difficulty": scene["difficulty"],
            "references": [],
            "expected": None,
        }
        try:
            expected, references = answer(old["program"], visibility, scene["width"])
            question.update(expected=expected, references=references)
            if degraded.intersection(references):
                question["variant_issue"] = "Perturbed reference fell below the legibility guard."
        except InvalidQuestion as exc:
            question["variant_issue"] = str(exc)
        pairs.append(question)
    return pairs
