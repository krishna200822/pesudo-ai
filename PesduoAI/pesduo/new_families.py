"""Fast-mode kitchen layouts and coordinate-based pattern boards."""

import random
from collections import Counter

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from .truth import InvalidQuestion
from .warehouse import PALETTE

KITCHEN = "kitchen_household"
BOARD = "board_games_patterns"
CATALOG = {
    KITCHEN: {
        "name": "Kitchen & Household",
        "description": "Countertop layouts for inventory and spatial reasoning.",
        "classes": {
            "mug": ("mug", "mugs"),
            "spoon": ("spoon", "spoons"),
            "apple": ("apple", "apples"),
            "bowl": ("bowl", "bowls"),
            "bottle": ("bottle", "bottles"),
        },
        "categories": {
            "counting": "Counting",
            "attributes": "Color identification",
            "spatial": "Spatial reasoning",
            "containment": "Tray containment",
        },
    },
    BOARD: {
        "name": "Board Games & Patterns",
        "description": "Labeled grids for occupancy, neighbors and alignment.",
        "classes": {
            "circle": ("circle", "circles"),
            "square": ("square", "squares"),
            "triangle": ("triangle", "triangles"),
        },
        "categories": {
            "counting": "Counting",
            "attributes": "Color identification",
            "occupancy": "Cell occupancy",
            "neighbor": "Grid neighbors",
            "alignment": "Pattern alignment",
        },
    },
}
GRID_X, GRID_Y, CELL = 199, 51, 66
TRAY = (109, 92, 389, 407)


def generate(seed, config):
    family = config.family
    rng = random.Random(seed)
    density = ("sparse", "standard", "dense").index(config.density)
    objects = []
    if family == KITCHEN:
        kinds = list(CATALOG[family]["classes"])
        positions = [(x, y) for y in (163, 337) for x in (165, 322, 482, 638)]
        chosen = rng.sample(positions, (5, 7, 8)[density])
        labels = kinds + rng.sample(kinds, len(chosen) - len(kinds))
        rng.shuffle(labels)
        for (x, y), kind in zip(chosen, labels, strict=True):
            objects.append(
                {
                    "id": len(objects) + 1,
                    "kind": kind,
                    "color": rng.choice(list(PALETTE)),
                    "px": x + rng.randint(-10, 10),
                    "py": y + rng.randint(-10, 10),
                    "size": rng.randint(37, 43),
                }
            )
    else:
        axis = rng.randrange(2)
        fixed = rng.randrange(1, 5)
        start = rng.randrange(4)
        shape = rng.choice(list(CATALOG[family]["classes"]))
        color = rng.choice(list(PALETTE))
        run = [(fixed, start + i) if axis else (start + i, fixed) for i in range(3)]
        # In half the boards a single token steps perpendicular to the row.
        straight = rng.choice((True, False))
        if not straight:
            c, r = run[1]
            run[1] = (c + 1, r) if axis else (c, r + 1)
        available = [(c, r) for r in range(6) for c in range(6) if (c, r) not in run]
        extras = rng.sample(available, (5, 8, 12)[density])
        for col, row in run + extras:
            is_run = (col, row) in run
            token = shape if is_run else rng.choice(list(CATALOG[family]["classes"]))
            choices = [c for c in PALETTE if c != color] if token == shape else list(PALETTE)
            objects.append(
                {
                    "id": len(objects) + 1,
                    "kind": token,
                    "color": color if is_run else rng.choice(choices),
                    "px": GRID_X + col * CELL + CELL // 2,
                    "py": GRID_Y + row * CELL + CELL // 2,
                    "size": rng.randint(20, 23),
                }
            )
    scene = {
        "family": family,
        "version": family + "-1",
        "seed": seed,
        "width": 800,
        "height": 500,
        "difficulty": ("easy", "medium", "hard")[density],
        "objects": objects,
    }
    return scene


def glyph(obj):
    x, y, r = obj["px"], obj["py"], obj["size"]
    color = PALETTE[obj["color"]]
    light = tuple(min(255, round(v * 1.21 + 9)) for v in color)
    dark = tuple(round(v * 0.59) for v in color)
    kind = obj["kind"]
    # The mask and RGB canvas use exactly the same painted geometry.
    parts = []

    def ellipse(x1, y1, x2, y2, fill=color):
        parts.append(("ellipse", (x + x1, y + y1, x + x2, y + y2), fill))

    def rect(x1, y1, x2, y2, fill=color):
        parts.append(("rectangle", (x + x1, y + y1, x + x2, y + y2), fill))

    if kind == "triangle":
        parts = [("polygon", [(x, y - r), (x - r, y + r), (x + r, y + r)], color)]
    elif kind == "square":
        rect(-r, -r, r, r)
    elif kind == "circle":
        ellipse(-r, -r, r, r)
    elif kind == "apple":
        rect(-3, -r - 10, 3, -r + 5, (98, 78, 48))
        ellipse(-r, -r, r, r)
        ellipse(-r + 9, -r + 10, -r + 23, -r + 20, light)
    elif kind == "spoon":
        rect(-6, -5, 6, r + 9, dark)
        ellipse(-19, -r - 7, 19, 7)
        ellipse(-13, -r, 13, 1, light)
    elif kind == "mug":
        rect(25, -22, 53, -13, dark)
        rect(25, 13, 53, 22, dark)
        rect(44, -22, 53, 22, dark)
        ellipse(-r, -r, r, r)
        ellipse(-r + 5, -r + 5, r - 5, r - 5, light)
        ellipse(-r + 11, -r + 11, r - 11, r - 11, dark)
    elif kind == "bowl":
        ellipse(-r - 7, -r - 7, r + 7, r + 7, dark)
        ellipse(-r - 2, -r - 2, r + 2, r + 2)
        ellipse(-r + 9, -r + 9, r - 9, r - 9, light)
    elif kind == "bottle":
        rect(-11, -r - 8, 11, -r + 8, dark)
        parts.append(
            (
                "polygon",
                [
                    (x - 10, y - r + 4),
                    (x - 24, y - r + 20),
                    (x - 24, y + r),
                    (x + 24, y + r),
                    (x + 24, y - r + 20),
                    (x + 10, y - r + 4),
                ],
                color,
            )
        )
        rect(-22, -7, 22, 9, light)
    return parts


def render(scene, output):
    w, h = scene["width"], scene["height"]
    kitchen = scene["family"] == KITCHEN
    rng = np.random.default_rng(scene["seed"])
    base = np.array((48, 43, 37) if kitchen else (27, 29, 31))
    grain = rng.integers(-3, 4, (h, w, 1))
    canvas = Image.fromarray(np.clip(base + grain, 0, 255).astype(np.uint8))
    draw = ImageDraw.Draw(canvas)
    font = ImageFont.load_default(size=19)
    if kitchen:
        draw.rounded_rectangle(TRAY, radius=24, fill="#86715f", outline="#b29b83", width=4)
        draw.text((124, 61), "TRAY", fill="#ded4c8", font=font)
        draw.text((447, 61), "COUNTER", fill="#ded4c8", font=font)
    else:
        for r in range(6):
            for c in range(6):
                x, y = GRID_X + c * CELL, GRID_Y + r * CELL
                draw.rectangle(
                    (x, y, x + CELL - 1, y + CELL - 1),
                    fill=("#87857c" if (c + r) % 2 else "#a7a399"),
                    outline="#393939",
                )
        for i in range(6):
            draw.text(
                (GRID_X + i * CELL + CELL // 2 - 6, 21), "ABCDEF"[i], fill="#f0efe8", font=font
            )
            draw.text(
                (GRID_X - 31, GRID_Y + i * CELL + CELL // 2 - 9),
                str(i + 1),
                fill="#f0efe8",
                font=font,
            )
    mask = Image.new("I", canvas.size)
    paint_ids = ImageDraw.Draw(mask)
    totals = {}
    for obj in scene["objects"]:
        standalone = Image.new("L", canvas.size)
        paint_shape = ImageDraw.Draw(standalone)
        for shape, points, color in glyph(obj):
            getattr(draw, shape)(points, fill=color)
            getattr(paint_ids, shape)(points, fill=obj["id"])
            getattr(paint_shape, shape)(points, fill=1)
        totals[str(obj["id"])] = standalone.histogram()[1]
    canvas.save(output / "image.png")
    Image.fromarray(np.asarray(mask, dtype=np.uint16)).save(output / "mask.png")
    return totals


def cell(obj):
    left, top, right, bottom = obj["bbox"]
    return int((obj["center_x"] - GRID_X) // CELL), int(((top + bottom) / 2 - GRID_Y) // CELL)


def coordinate(col, row):
    return "ABCDEF"[col] + str(row + 1)


def answer(program, visibility, width):
    family, category = program["family"], program["category"]
    classes = CATALOG[family]["classes"]
    if category not in CATALOG[family]["categories"]:
        raise InvalidQuestion("Unsupported task for this family.")
    clear = [obj for obj in visibility if obj["clear"]]
    kind = program.get("kind")
    items = [obj for obj in clear if obj["kind"] == kind]
    if category == "counting":
        return str(len(items)), [obj["id"] for obj in items]
    if category == "containment":
        left, top, right, bottom = TRAY
        items = [
            obj
            for obj in clear
            if left < obj["bbox"][0]
            and top < obj["bbox"][1]
            and obj["bbox"][2] <= right
            and obj["bbox"][3] <= bottom
        ]
        return str(len(items)), [obj["id"] for obj in items]
    if family == KITCHEN:
        if len(items) != 1:
            raise InvalidQuestion("Kitchen object reference is ambiguous.")
        item = items[0]
        if category == "attributes":
            return item["color"], [item["id"]]
        other = [obj for obj in clear if obj["kind"] == program["other"]]
        if len(other) != 1 or abs(item["center_x"] - other[0]["center_x"]) < width * 0.12:
            raise InvalidQuestion("Kitchen spatial relationship is ambiguous.")
        return ("yes" if item["center_x"] < other[0]["center_x"] else "no"), [
            item["id"],
            other[0]["id"],
        ]
    if category == "alignment":
        tokens = [obj for obj in items if obj["color"] == program["color"]]
        if len(tokens) != 3:
            raise InvalidQuestion("Alignment requires exactly three matching tokens.")
        columns, rows = zip(*(cell(obj) for obj in tokens), strict=True)
        aligned = (
            len(set(rows)) == 1
            and max(columns) - min(columns) == 2
            or len(set(columns)) == 1
            and max(rows) - min(rows) == 2
        )
        return ("yes" if aligned else "no"), [obj["id"] for obj in tokens]
    col, row = program["col"], program["row"]
    if category == "neighbor":
        col += program["offset"]
    at_cell = [obj for obj in clear if cell(obj) == (col, row)]
    if len(at_cell) > 1:
        raise InvalidQuestion("Target cell overlaps.")
    if category == "occupancy":
        return ("yes" if at_cell else "no"), [obj["id"] for obj in at_cell]
    if not at_cell:
        if category == "neighbor":
            return "empty", []
        raise InvalidQuestion("Color requires an occupied cell.")
    return (at_cell[0]["color"] if category == "attributes" else classes[at_cell[0]["kind"]][0]), [
        at_cell[0]["id"]
    ]


def wording(program):
    family, category = program["family"], program["category"]
    classes = CATALOG[family]["classes"]
    kind = program.get("kind")
    if category == "counting":
        return f"How many {classes[kind][1]} are visible? Reply with one integer."
    if category == "containment":
        return "How many objects are entirely inside the outlined tray? Reply with one integer."
    if category == "spatial":
        return f"Is the only {classes[kind][0]} to the left of the only {classes[program['other']][0]}? Reply yes or no."
    if category == "alignment":
        return (
            f"Do the three {program['color']} {classes[kind][1]} occupy three consecutive cells "
            "in a single horizontal row or vertical column? Reply yes or no."
        )
    if family == KITCHEN:
        return f"What color is the only {classes[kind][0]}? Reply with one color word."
    anchor = coordinate(program["col"], program["row"])
    if category == "neighbor":
        direction = "right" if program["offset"] > 0 else "left"
        return f"What shape is in the cell immediately {direction} of {anchor}? Reply circle, square, triangle, or empty."
    if category == "attributes":
        return f"What color is the token in cell {anchor}? Reply with one color word."
    return f"Is there a token in cell {anchor}? Reply yes or no."


def questions(scene, visibility, scene_id):
    family = scene["family"]
    rng = random.Random(scene["seed"] + 1733)
    clear = [obj for obj in visibility if obj["clear"]]
    counts = Counter(obj["kind"] for obj in clear)
    candidates = [dict(category="counting", kind=rng.choice(list(counts)))]
    if family == KITCHEN:
        unique = [obj for obj in clear if counts[obj["kind"]] == 1]
        rng.shuffle(unique)
        if unique:
            candidates.append(dict(category="attributes", kind=unique[0]["kind"]))
        candidates.append(dict(category="containment"))
        pairs = [
            (a, b)
            for a in unique
            for b in unique
            if abs(a["center_x"] - b["center_x"]) >= scene["width"] * 0.12
        ]
        if pairs:
            first, second = rng.choice(pairs)
            candidates.append(dict(category="spatial", kind=first["kind"], other=second["kind"]))
    else:
        col, row = cell(rng.choice(clear))
        candidates.append(dict(category="attributes", col=col, row=row))
        candidates.append(dict(category="occupancy", col=rng.randrange(6), row=rng.randrange(6)))
        target_col, target_row = cell(rng.choice(clear))
        offset = 1 if target_col == 0 else -1 if target_col == 5 else rng.choice((1, -1))
        candidates.append(dict(category="neighbor", col=target_col, row=target_row, offset=offset))
        first = clear[0]
        candidates.append(dict(category="alignment", kind=first["kind"], color=first["color"]))
    results = []
    for step in candidates:
        program = {"family": family, **step}
        expected, refs = answer(program, visibility, scene["width"])
        category = program["category"]
        results.append(
            {
                "id": f"{scene_id}-{category}",
                "category": category,
                "program": program,
                "text": wording(program),
                "expected": expected,
                "references": refs,
                "difficulty": scene["difficulty"],
            }
        )
    return results
