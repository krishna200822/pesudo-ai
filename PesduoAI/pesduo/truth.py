from collections import Counter
from itertools import combinations

import numpy as np
from PIL import Image

from .warehouse import CLASSES, PALETTE, SHELVES

TRUTH_VERSION = "geometry-1"
VALIDATION_VERSION = "visibility-1"
MIN_PIXELS = 55
MIN_FRACTION = 0.58
AMBIGUOUS_FRACTION = 0.12
CATEGORIES = {
    "counting": "Counting",
    "attributes": "Color identification",
    "spatial": "Spatial reasoning",
    "comparison": "Comparison",
    "recognition": "Object recognition",
}


class InvalidQuestion(ValueError):
    pass


def measure(scene, mask_path, totals):
    with Image.open(mask_path) as image:
        mask = np.asarray(image, dtype=np.int32)
    if mask.shape != (scene["height"], scene["width"]):
        raise ValueError("Mask dimensions differ from the scene.")
    objects = scene["objects"]
    ids = {obj["id"] for obj in objects}
    if len(ids) != len(objects) or 0 in ids or set(np.unique(mask)) - ids - {0}:
        raise ValueError("Mask instance identities differ from scene metadata.")
    if set(totals) != set(map(str, ids)):
        raise ValueError("Isolated footprints differ from the scene instance identities.")
    visible = []
    for obj in objects:
        ys, xs = np.where(mask == obj["id"])
        count, total = int(xs.size), totals[str(obj["id"])]
        if not 0 <= count <= total:
            raise ValueError("Visible area exceeds the isolated object footprint.")
        fraction = count / total if total else 0.0
        visible.append(
            {
                **obj,
                "pixels": count,
                "isolated_pixels": total,
                "fraction": fraction,
                "clear": count >= MIN_PIXELS and fraction >= MIN_FRACTION,
                "ambiguous": count >= MIN_PIXELS and AMBIGUOUS_FRACTION < fraction < MIN_FRACTION,
                "bbox": [int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1]
                if count
                else None,
                "center_x": float(xs.mean()) if count else None,
            }
        )
    return visible


def answer(program, objects, width):
    category = program["category"]
    kinds = program["kinds"]
    if (
        category not in CATEGORIES
        or len(kinds) != (2 if category in {"comparison", "spatial"} else 1)
        or len(set(kinds)) != len(kinds)
        or set(kinds) - CLASSES.keys()
    ):
        raise InvalidQuestion("Unsupported category or class arguments.")
    row = program.get("row")
    if (category in {"attributes", "recognition"}) != (row is not None):
        raise InvalidQuestion("Shelf reference is missing or unsupported.")
    if row is not None and row not in range(1, len(SHELVES) + 1):
        raise InvalidQuestion("Unknown shelf level.")
    matches = [o for o in objects if row is None or o["row"] == row]
    clear = [o for o in matches if o["clear"]]
    groups = [[o for o in clear if o["kind"] == k] for k in kinds]
    marked = [obj["id"] for group in groups for obj in group]
    if any(o["ambiguous"] and o["kind"] in kinds for o in matches):
        raise InvalidQuestion(
            "A referenced instance is partly visible near the inclusion boundary."
        )
    if category == "recognition":
        color = program.get("color")
        if color not in PALETTE or any(o["ambiguous"] and o["color"] == color for o in matches):
            raise InvalidQuestion("Color reference is invalid or occluded.")
        selected = [o for o in clear if o["color"] == color]
        if len(selected) != 1 or selected[0]["kind"] != kinds[0]:
            raise InvalidQuestion("Color reference is not unique.")
        return CLASSES[selected[0]["kind"]][0], [selected[0]["id"]]
    if category == "counting":
        return str(len(groups[0])), marked
    if category == "comparison":
        a, b = map(len, groups)
        return ("equal" if a == b else CLASSES[kinds[0 if a > b else 1]][1]), marked
    if any(len(group) != 1 for group in groups):
        raise InvalidQuestion("Class reference is not unique.")
    first = groups[0][0]
    if category == "attributes":
        return first["color"], marked
    second = groups[1][0]
    dx = second["center_x"] - first["center_x"]
    if abs(dx) < width * 0.12:
        raise InvalidQuestion("Image-plane horizontal separation is too small.")
    return ("yes" if dx > 0 else "no"), marked


def wording(program):
    category, kinds = program["category"], program["kinds"]
    row = program.get("row")
    shelf = {1: "bottom", 2: "middle", 3: "top"}.get(row)
    singular, plural = CLASSES[kinds[0]]
    if category == "counting":
        return f"How many clearly visible {plural} are on the rack? Reply with one integer."
    if category == "attributes":
        return f"What color is the {singular} on the {shelf} shelf? Reply with one color word."
    if category == "spatial":
        return (
            f"In the image, is the only visible {singular} to the left of the only "
            f"visible {CLASSES[kinds[1]][0]}? Reply yes or no."
        )
    if category == "recognition":
        options = ", ".join(pair[0] for pair in CLASSES.values())
        return f"What is the {program['color']} object on the {shelf} shelf? Choose one: {options}."
    other = CLASSES[kinds[1]][1]
    return f"Which are more numerous among visible items: {plural}, {other}, or equal?"


def make_questions(scene, visibility, scene_id):
    kinds = list(dict.fromkeys(o["kind"] for o in visibility if o["clear"]))
    scene_counts = Counter(o["kind"] for o in visibility if o["clear"])
    candidates = {category: [] for category in CATEGORIES}
    for kind in kinds:
        candidates["counting"].append({"kinds": [kind]})
    for obj in visibility:
        if obj["clear"]:
            ref = {"kinds": [obj["kind"]], "row": obj["row"]}
            candidates["attributes"].append(ref)
            candidates["recognition"].append({**ref, "color": obj["color"]})
    for first, second in combinations(kinds, 2):
        candidates["comparison"].append({"kinds": [first, second]})
        if scene_counts[first] == 1 and scene_counts[second] == 1:
            order = [second, first] if scene["seed"] % 2 else [first, second]
            candidates["spatial"].append({"kinds": order})

    questions = []
    for category, options in candidates.items():
        order = scene["seed"] % len(options) if options else 0
        for option in options[order:] + options[:order]:
            program = {"category": category, **option}
            try:
                expected, references = answer(program, visibility, scene["width"])
            except InvalidQuestion:
                continue
            questions.append(
                {
                    "id": f"{scene_id}-{category}",
                    "category": category,
                    "program": program,
                    "text": wording(program),
                    "expected": expected,
                    "references": references,
                    "difficulty": scene["difficulty"],
                }
            )
            break
    return questions
