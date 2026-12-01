"""Run inside Blender 4.5. The reusable warehouse geometry is original to Pesduo."""

import json
import math
import sys
from pathlib import Path

import bpy
import numpy as np
from bpy_extras.object_utils import world_to_camera_view
from mathutils import Vector
from mathutils.bvhtree import BVHTree

BASE = {
    "red": (0.51, 0.035, 0.025),
    "blue": (0.023, 0.14, 0.52),
    "green": (0.027, 0.32, 0.076),
    "orange": (0.78, 0.19, 0.012),
    "yellow": (0.80, 0.49, 0.025),
    "gray": (0.31, 0.32, 0.34),
}
SHELVES = (0.63, 1.76, 2.89)


def material(name, color, rough=0.53, metal=0, texture=0):
    value = bpy.data.materials.new(name)
    value.diffuse_color = (*color, 1)
    value.use_nodes = True
    nodes = value.node_tree.nodes
    principled = nodes.get("Principled BSDF")
    principled.inputs["Base Color"].default_value = (*color, 1)
    principled.inputs["Roughness"].default_value = rough
    principled.inputs["Metallic"].default_value = metal
    if texture:
        noise = nodes.new("ShaderNodeTexNoise")
        noise.inputs["Scale"].default_value = 39
        bump = nodes.new("ShaderNodeBump")
        bump.inputs["Strength"].default_value = texture
        bump.inputs["Distance"].default_value = 0.025
        value.node_tree.links.new(noise.outputs["Fac"], bump.inputs["Height"])
        value.node_tree.links.new(bump.outputs["Normal"], principled.inputs["Normal"])
    return value


def finish(obj, surface, bevel, instance=0):
    obj.data.materials.append(surface)
    if bevel:
        modifier = obj.modifiers.new("Rounded edges", "BEVEL")
        modifier.width = bevel
        modifier.segments = 2
        obj.modifiers.new("Face normals", "WEIGHTED_NORMAL")
    obj["instance"] = instance
    return obj


def block(pos, size, surface, bevel=0.018, instance=0, angle=0):
    bpy.ops.mesh.primitive_cube_add(size=1, location=pos)
    obj = bpy.context.object
    obj.dimensions = size
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    obj.rotation_euler.z = angle
    return finish(obj, surface, bevel, instance)


def round_mesh(pos, radius, top, depth, surface, instance):
    bpy.ops.mesh.primitive_cone_add(
        vertices=32,
        radius1=radius,
        radius2=top,
        depth=depth,
        location=pos,
    )
    return finish(bpy.context.object, surface, 0.012, instance)


def make_asset(item, surface, steel, tape):
    i = item["id"]
    x, y, z = item["x"], item["y"], item["z"]
    w, d, h = item["width"], item["depth"], item["height"]
    theta = item["rotation"]
    s, c = math.sin(theta), math.cos(theta)
    parts = []

    def solid(dx, dy, dz, dims, mat, bevel=0.012):
        obj = block((x + dx * c - dy * s, y + dx * s + dy * c, z + dz), dims, mat, bevel, i, theta)
        parts.append(obj)
        return obj

    def ring(z_center, radius, top, thick, mat):
        parts.append(round_mesh((x, y, z + z_center), radius, top, thick, mat, i))

    kind = item["kind"]
    if kind == "carton":
        solid(0, 0, h / 2, (w, d, h), surface, 0.026)
        solid(0, -0.005, h + 0.002, (0.061, d, 0.004), tape, 0.002)
        solid(0, -d / 2, h * 0.91, (0.060, 0.006, h * 0.17), tape, 0.001)
    elif kind == "crate":
        solid(0, 0, h / 2, (w, d, h), surface, 0.022)
        for sz in (0.05, h - 0.05):
            solid(0, -d / 2, sz, (w, 0.048, 0.085), surface)
        for sx in (-w / 2 + 0.043, w / 2 - 0.043):
            solid(sx, -d / 2, h / 2, (0.084, 0.05, h), surface)
        for sign in (-1, 1):
            brace = solid(
                0,
                -d / 2 - 0.033 * sign,
                h / 2,
                (w * 0.085, 0.033, math.hypot(w, h) * 0.85),
                surface,
            )
            brace.rotation_euler.y = sign * math.atan2(w, h)
    elif kind == "barrel":
        ring(h / 2, w * 0.44, w * 0.44, h, surface)
        for layer in (0.17, 0.36, 0.66, 0.87):
            ring(h * layer, w * 0.46, w * 0.46, 0.035, surface)
        ring(h - 0.017, w * 0.454, w * 0.454, 0.033, steel)
    elif kind == "cone":
        solid(0, 0, 0.035, (w, w, 0.07), surface, 0.027)
        ring(h * 0.5 + 0.035, w * 0.43, w * 0.068, h - 0.07, surface)
        ring(h * 0.43, w * 0.314, w * 0.26, h * 0.125, tape)
    elif kind == "pallet":
        for k in (-1, 0, 1):
            solid(k * w * 0.39, 0, 0.035, (w * 0.18, d, 0.07), surface)
            for j in (-1, 1):
                solid(k * w * 0.39, j * d * 0.32, h * 0.5, (w * 0.15, d * 0.21, h * 0.62), surface)
        for k in (-2, -1, 0, 1, 2):
            solid(0, k * d * 0.218, h - 0.024, (w, d * 0.165, 0.048), surface)
    return parts


def shell(data):
    concrete = material("Textured concrete", (0.16, 0.15, 0.137), 0.84, texture=0.31)
    wall = material("Corrugated sheet", (0.11, 0.138, 0.16), 0.59, 0.27, 0.11)
    steel = material("Galvanized rack", (0.14, 0.20, 0.24), 0.38, 0.55, 0.12)
    rail = material("Rack safety orange", (0.51, 0.13, 0.023), 0.51, 0.20, 0.13)
    wood = material("Shelf composite", (0.23, 0.17, 0.104), 0.69, texture=0.27)
    tape = material("Packing tape and reflective stripes", (0.78, 0.72, 0.57), 0.52)

    block((0, 0, -0.12), (24, 22, 0.24), concrete)
    block((0, 2.0, 3), (22, 0.18, 6), wall)
    for idx in range(-24, 25):
        block((idx * 0.42, 1.87, 2.9), (0.06, 0.12, 5.8), wall, 0.008)
    for x in (-3.67, 3.67):
        for y in (-0.77, 0.67):
            block((x, y, 2.06), (0.13, 0.13, 4.12), steel)
        for z in (0.34, 1.5, 2.65, 3.82):
            block((x, -0.04, z), (0.085, 1.48, 0.080), steel)
        for z in np.arange(0.18, 4.03, 0.15):
            block((x, -0.84, float(z)), (0.044, 0.009, 0.018), concrete, 0)
    for z in SHELVES:
        block((0, -0.035, z - 0.075), (7.36, 1.42, 0.14), wood, 0.012)
        block((0, -0.761, z - 0.11), (7.36, 0.10, 0.17), rail)
        block((0, 0.717, z - 0.10), (7.36, 0.11, 0.15), steel)
    for x in (-5.8, 5.8):
        block((x, -0.22, 2.15), (0.30, 1.16, 4.30), steel)
    block((0, 1.47, 4.44), (19, 0.21, 0.19), steel)
    assets = {}
    for item in data["objects"]:
        key = item["color"], item["kind"]
        if key not in assets:
            assets[key] = material(
                "Stock " + " ".join(key),
                BASE[key[0]],
                rough=0.76 if key[1] in {"carton", "pallet"} else 0.45,
                metal=0.32 if key[1] == "barrel" else 0.01,
                texture=0.25,
            )
    return {
        item["id"]: make_asset(item, assets[item["color"], item["kind"]], steel, tape)
        for item in data["objects"]
    }


def aim(obj, point):
    obj.rotation_euler = (Vector(point) - obj.location).to_track_quat("-Z", "Y").to_euler()


def area(name, pos, power, size, color, point):
    bpy.ops.object.light_add(type="AREA", location=pos)
    lamp = bpy.context.object
    lamp.name = name
    lamp.data.energy = power
    lamp.data.shape = "DISK"
    lamp.data.size = size
    lamp.data.color = color
    aim(lamp, point)


def raster_mask(scene, camera, meshes, width, height):
    """Trace the same pixel-center camera rays through evaluated opaque render geometry."""
    depsgraph = bpy.context.evaluated_depsgraph_get()
    frame = camera.data.view_frame(scene=scene)
    x0 = min(v.x for v in frame)
    x1 = max(v.x for v in frame)
    y0 = min(v.y for v in frame)
    y1 = max(v.y for v in frame)
    depth = frame[0].z
    origin = camera.matrix_world.translation
    orientation = camera.matrix_world.to_quaternion()
    vectors = [
        orientation @ Vector((x0 + (x + 0.5) * (x1 - x0) / width, 0, depth)) for x in range(width)
    ]
    rows = [
        orientation @ Vector((0, y1 - (y + 0.5) * (y1 - y0) / height, 0)) for y in range(height)
    ]
    mask = np.zeros((height, width), dtype=np.uint16)
    for y, row in enumerate(rows):
        for x, vector in enumerate(vectors):
            hit = scene.ray_cast(depsgraph, origin, vector + row)
            if hit[0]:
                mask[y, x] = hit[4].get("instance", 0)

    totals = {}
    for key, objects in meshes.items():
        vertices, polygons = [], []
        for obj in objects:
            evaluated = obj.evaluated_get(depsgraph)
            mesh = evaluated.to_mesh()
            offset = len(vertices)
            vertices.extend(evaluated.matrix_world @ v.co for v in mesh.vertices)
            polygons.extend(tuple(offset + i for i in face.vertices) for face in mesh.polygons)
            evaluated.to_mesh_clear()
        tree = BVHTree.FromPolygons(vertices, polygons)
        projection = [world_to_camera_view(scene, camera, vertex) for vertex in vertices]
        left = max(0, int(min(v.x for v in projection) * width) - 1)
        right = min(width, int(max(v.x for v in projection) * width) + 2)
        top = max(0, int((1 - max(v.y for v in projection)) * height) - 1)
        bottom = min(height, int((1 - min(v.y for v in projection)) * height) + 2)
        totals[str(key)] = sum(
            tree.ray_cast(origin, vectors[x] + rows[y])[0] is not None
            for y in range(top, bottom)
            for x in range(left, right)
        )
    return mask, totals


def main():
    source, output, device = sys.argv[sys.argv.index("--") + 1 :]
    output = Path(output)
    data = json.loads(Path(source).read_text(encoding="utf-8"))
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    meshes = shell(data)
    bpy.ops.object.camera_add(location=(data["camera_x"], -10.7, data["camera_z"]))
    camera = bpy.context.object
    camera.data.lens = 44
    aim(camera, (0, -0.12, 2.05))
    scene.camera = camera
    area(
        "Main softbox",
        (-3.4 + data["light_shift"], -4.4, 5.8),
        1450,
        4.3,
        (1, 0.91, 0.82),
        (0, 0, 1.6),
    )
    area("Fill softbox", (4.1, -3, 4.8), 1000, 3.7, (0.80, 0.91, 1), (0, 0, 2))
    area("Rack rim", (0, 0.86, 5.4), 950, 3.2, (0.86, 0.91, 1), (0, 0, 1))
    world = bpy.data.worlds.new("Warehouse interior ambient")
    world.use_nodes = True
    world.node_tree.nodes["Background"].inputs["Strength"].default_value = 0.23
    scene.world = world
    scene.render.engine = "CYCLES"
    scene.cycles.samples = 16
    scene.cycles.use_denoising = True
    scene.cycles.max_bounces = 4
    scene.cycles.seed = data["seed"] % 2147483647
    scene.render.threads_mode = "FIXED"
    scene.render.threads = 6
    chosen = "CPU"
    if device in {"OPTIX", "CUDA"}:
        prefs = bpy.context.preferences.addons["cycles"].preferences
        prefs.compute_device_type = device
        prefs.refresh_devices()
        for entry in prefs.devices:
            entry.use = entry.type == device
        if not any(entry.use for entry in prefs.devices):
            raise RuntimeError("No compatible Cycles GPU was found.")
        scene.cycles.device = "GPU"
        chosen = device
    width, height = data["width"], data["height"]
    scene.render.resolution_x = width
    scene.render.resolution_y = height
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGB"
    scene.render.filepath = str(output / "image.png")
    scene.view_settings.view_transform = "AgX"
    bpy.ops.render.render(write_still=True)
    mask, totals = raster_mask(scene, camera, meshes, width, height)
    np.save(output / "mask.npy", mask, allow_pickle=False)
    (output / "render-result.json").write_text(
        json.dumps({"totals": totals, "engine": bpy.app.version_string, "device": chosen}),
        encoding="utf-8",
    )


if __name__ == "__main__":
    main()
