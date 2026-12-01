import random
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

FAMILY = "warehouse_logistics"
GENERATOR_VERSION = "warehouse-1"
CLASSES = {
    "carton": ("cardboard carton", "cardboard cartons"),
    "crate": ("braced crate", "braced crates"),
    "barrel": ("barrel", "barrels"),
    "cone": ("safety cone", "safety cones"),
    "pallet": ("pallet", "pallets"),
}
PALETTE = {
    "red": (184, 57, 44),
    "blue": (49, 111, 189),
    "green": (57, 149, 87),
    "orange": (229, 129, 36),
    "yellow": (230, 185, 60),
    "gray": (155, 163, 173),
}
SHELVES = (0.63, 1.76, 2.89)


class DatasetConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(min_length=1, max_length=80)
    family: Literal["warehouse_logistics", "kitchen_household", "board_games_patterns"] = FAMILY
    mode: str = Field(default="fast", pattern="^(fast|realistic)$")
    seed: int = Field(default=42, ge=0, le=2_147_483_647)
    scenes: int = Field(default=4, ge=1, le=12)
    density: str = Field(default="standard", pattern="^(sparse|standard|dense)$")
    occlusion: bool = False

    @field_validator("name")
    @classmethod
    def clean_name(cls, value):
        value = value.strip()
        if not value or any(ord(char) < 32 for char in value):
            raise ValueError("Enter a dataset name without control characters.")
        return value


def generate_scene(seed: int, config: DatasetConfig):
    rng = random.Random(seed)
    objects = []
    for row, z in enumerate(SHELVES):
        slots = rng.sample(range(5), {"sparse": 2, "standard": 3, "dense": 4}[config.density])
        kinds = list(CLASSES)
        for slot in sorted(slots):
            kind = rng.choice(kinds)
            kinds.remove(kind)
            width = rng.uniform(0.57, 0.73)
            height = rng.uniform(0.51, 0.75)
            if kind == "pallet":
                width, height = 0.86, 0.25
            if kind == "cone":
                height = 0.72
            objects.append(
                {
                    "id": len(objects) + 1,
                    "kind": kind,
                    "color": rng.choice(list(PALETTE)),
                    "row": row + 1,
                    "x": round((slot - 2) * 1.28 + rng.uniform(-0.10, 0.10), 4),
                    "y": round(rng.uniform(-0.10, 0.12), 4),
                    "z": z,
                    "width": round(width, 4),
                    "height": round(height, 4),
                    "depth": 0.53,
                    "rotation": round(rng.uniform(-0.13, 0.13), 4),
                }
            )
    if config.occlusion:
        target = rng.choice(objects)
        objects.append(
            {
                **target,
                "id": len(objects) + 1,
                "x": round(target["x"] + 0.28, 4),
                "y": -0.67,
                "height": round(target["height"] * 0.82, 4),
                "color": rng.choice([color for color in PALETTE if color != target["color"]]),
            }
        )
    width, height = (800, 500) if config.mode == "fast" else (640, 400)
    return {
        "family": FAMILY,
        "version": GENERATOR_VERSION,
        "seed": seed,
        "width": width,
        "height": height,
        "objects": objects,
        "camera_x": round(rng.uniform(-0.75, 0.75), 4),
        "camera_z": round(rng.uniform(2.8, 3.05), 4),
        "light_shift": round(rng.uniform(-1.2, 1.2), 4),
        "difficulty": "hard"
        if config.occlusion
        else {
            "sparse": "easy",
            "standard": "medium",
            "dense": "hard",
        }[config.density],
    }


def crate_move_scene(seed, config, index):
    scene = generate_scene(seed, config)
    scene["objects"] = [
        {
            "id": ident,
            "kind": kind,
            "color": color,
            "x": x,
            "y": 0.0,
            "row": row,
            "z": SHELVES[row - 1],
            "width": width,
            "height": height,
            "depth": 0.53,
            "rotation": 0.0,
        }
        for ident, kind, color, x, row, width, height in (
            (1, "crate", "blue", -2.1 if index == 0 else 2.1, 2, 0.73, 0.72),
            (2, "cone", "orange", 0, 2, 0.65, 0.72),
            (3, "barrel", "red", -1.5, 1, 0.65, 0.66),
            (4, "carton", "yellow", 1.3, 3, 0.70, 0.65),
        )
    ]
    return {**scene, "condition": "before" if index == 0 else "after"}
