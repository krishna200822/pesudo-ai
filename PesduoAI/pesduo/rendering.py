import json
import os
import shutil
import subprocess
from pathlib import Path

import numpy as np
from PIL import Image

from . import fast_render, new_families
from .jobs import JobError

REALISTIC_VERSION = "blender-cycles-1"


def blender_path():
    explicit = os.getenv("PESDUO_BLENDER")
    located = explicit or shutil.which("blender")
    if located and Path(located).is_file():
        return str(Path(located).resolve())
    return None


def render(scene, mode, output):
    if mode == "fast":
        if scene["family"] in new_families.CATALOG:
            return new_families.render(scene, output), {
                "version": "top-down-fast-1",
                "device": "CPU",
            }
        totals = fast_render.render(scene, output)
        return totals, {"version": fast_render.VERSION, "device": "CPU"}

    executable = blender_path()
    if executable is None:
        raise JobError("Realistic mode requires Blender 4.5. Configure PESDUO_BLENDER.")
    device = os.getenv("PESDUO_RENDER_DEVICE", "CPU").upper()
    if device not in {"CPU", "OPTIX", "CUDA"}:
        raise JobError("Set PESDUO_RENDER_DEVICE to CPU, OPTIX or CUDA.")
    source = output / "render-input.json"
    result = output / "render-result.json"
    mask = output / "mask.npy"
    source.write_text(json.dumps(scene), encoding="utf-8")
    cache = output.parent.parent / ".blender-cache"
    cache.mkdir(exist_ok=True)
    environment = {**os.environ, "OPTIX_CACHE_PATH": str(cache.resolve())}
    try:
        with (output / "blender.log").open("wb") as log:
            subprocess.run(
                [
                    executable,
                    "--background",
                    "--factory-startup",
                    "--python-exit-code",
                    "2",
                    "--python",
                    str(Path(__file__).with_name("blender_scene.py")),
                    "--",
                    str(source.resolve()),
                    str(output.resolve()),
                    device,
                ],
                stdin=subprocess.DEVNULL,
                stdout=log,
                stderr=subprocess.STDOUT,
                timeout=240,
                check=True,
                cwd=output,
                env=environment,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
        payload = json.loads(result.read_text(encoding="utf-8"))
        Image.fromarray(np.load(mask, allow_pickle=False)).save(output / "mask.png")
    except subprocess.TimeoutExpired as exc:
        raise JobError("Blender exceeded the four-minute limit for a scene.") from exc
    except (OSError, subprocess.CalledProcessError, ValueError) as exc:
        raise JobError("Blender could not render the scene. Check the retained local log.") from exc
    for item in (source, result, mask):
        item.unlink()
    return payload["totals"], {
        "version": REALISTIC_VERSION,
        "engine": payload["engine"],
        "device": payload["device"],
    }
