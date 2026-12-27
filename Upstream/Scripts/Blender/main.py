#!/usr/bin/env python3
"""Headless Blender runner. Zero-config for game dev.

Config (low → high): DEFAULTS → Script.conf → [Global] → [Script.Blender] → CLI.
"""
import argparse
import json
import math
import os
import pathlib
import shutil
import sys
import tempfile
import traceback
import bmesh

import bpy
import mathutils
import numpy as np

HERE = pathlib.Path(__file__).resolve().parent
SCRIPTS_DIR = HERE.parent
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from Core import config, io, paths, report


NAME = "Blender"
GROUP = "Blender"

DEFAULTS = {
    "output_mode": "sibling",
    "output_group": "Blender",
    "resolution": "640x360",
    "outline": False,
    "bbox": False,
    "bbox_margin": 1.1,
    "anim": 0,
    "model_format": "glb",
    "no_blend": False,
    "no_model": False,
    "no_preview": False,
}


def resolve_output_dir(cfg, script: pathlib.Path) -> pathlib.Path:
    mode = cfg.get("output_mode", "sibling")
    stem = script.stem
    if mode == "sibling":
        return script.parent
    if mode == "created":
        root = paths.find_root(script)
        return paths.output_dir(
            stem,
            group=cfg.get("output_group", "Blender"),
            root=root,
            base=cfg.get("output_root", "dev/Created"),
            create=True,
        )
    raise ValueError(f"unknown output_mode: {mode!r} (expected 'sibling' or 'created')")


def pick(cli, cfg, key, default):
    """CLI (if not None) wins; otherwise cfg; otherwise default."""
    return cli if cli is not None else cfg.get(key, default)


# --- scene helpers ------------------------------------------------------------

def current_scene():
    return bpy.context.scene if bpy.context.scene else bpy.data.scenes[0]

def reset_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)

def ensure_camera(scene):
    if scene.camera: return scene.camera
    data = bpy.data.cameras.new("Camera")
    obj = bpy.data.objects.new("Camera", data)
    scene.collection.objects.link(obj)
    scene.camera = obj
    return obj

def ensure_light(scene):
    for obj in scene.objects:
        if obj.type == "LIGHT": return obj
    data = bpy.data.lights.new("Light", type="SUN")
    data.energy = 4.0
    obj = bpy.data.objects.new("Light", data)
    obj.location = (3.0, -3.0, 5.0)
    obj.rotation_euler = (0.5, 0.0, 0.7)
    scene.collection.objects.link(obj)
    return obj

def set_frame(scene, frame):
    scene.frame_set(frame)
    bpy.context.view_layer.update()


# --- model info & automation --------------------------------------------------

def calc_solid_com(obj):
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    bmesh.ops.triangulate(bm, faces=bm.faces[:])
    total_volume = 0.0
    com_accum = mathutils.Vector((0.0, 0.0, 0.0))
    for face in bm.faces:
        v0, v1, v2 = [v.co for v in face.verts]
        vol = v0.cross(v1).dot(v2) / 6.0
        centroid = (v0 + v1 + v2) / 4.0
        total_volume += vol
        com_accum += centroid * vol
    bm.free()
    if abs(total_volume) < 1e-9:
        return 0.0, obj.matrix_world @ obj.data.calc_center_median()
    com_local = com_accum / total_volume
    com_world = obj.matrix_world @ com_local
    return abs(total_volume), com_world

def calculate_model_info(scene):
    mesh_objs = [o for o in scene.objects
                 if o.type == 'MESH'
                 and not o.name.startswith("_")
                 and not o.name.endswith("-col")]
    rig_objs = [o for o in scene.objects if o.type == 'ARMATURE']
    info = {
        "mesh": {"objects": 0, "vertices": 0, "tris": 0, "quads": 0, "ngons": 0, "has_uv": False, "materials": set()},
        "rig": {"armatures": 0, "bones": 0, "has_weights": False, "roots": []},
    }
    corners = []
    total_vol = 0.0
    com_accum = mathutils.Vector((0, 0, 0))
    for obj in mesh_objs:
        info["mesh"]["objects"] += 1
        info["mesh"]["vertices"] += len(obj.data.vertices)
        for poly in obj.data.polygons:
            if poly.loop_total == 3: info["mesh"]["tris"] += 1
            elif poly.loop_total == 4: info["mesh"]["quads"] += 1
            else: info["mesh"]["ngons"] += 1
        if obj.data.uv_layers:
            info["mesh"]["has_uv"] = True
        for mat in obj.data.materials:
            if mat: info["mesh"]["materials"].add(mat.name)
        for c in obj.bound_box:
            corners.append(obj.matrix_world @ mathutils.Vector(c))
        vol, com_world = calc_solid_com(obj)
        if vol > 0:
            com_accum += com_world * vol
            total_vol += vol
    info["mesh"]["materials"] = sorted(list(info["mesh"]["materials"]))
    if corners:
        xs = [c.x for c in corners]; ys = [c.y for c in corners]; zs = [c.z for c in corners]
        center = mathutils.Vector(((min(xs)+max(xs))/2, (min(ys)+max(ys))/2, (min(zs)+max(zs))/2))
        dims = (max(xs)-min(xs), max(ys)-min(ys), max(zs)-min(zs))
    else:
        center, dims = mathutils.Vector((0, 0, 0)), (1.0, 1.0, 1.0)
    com = (com_accum / total_vol) if total_vol > 0 else center
    for arm in rig_objs:
        info["rig"]["armatures"] += 1
        info["rig"]["bones"] += len(arm.data.bones)
        for bone in arm.data.bones:
            if bone.parent is None: info["rig"]["roots"].append(bone.name)
    for obj in mesh_objs:
        if obj.vertex_groups:
            info["rig"]["has_weights"] = True
            break
    info["bounds"] = {"size": [round(d, 3) for d in dims], "center": [round(c, 3) for c in center]}
    info["center_of_mass"] = [round(c, 3) for c in com]
    return center, dims, info

def sync_materials_for_gltf(scene):
    for mat in bpy.data.materials:
        if not mat.use_nodes:
            mat.use_nodes = True
            bsdf = mat.node_tree.nodes.new('ShaderNodeBsdfPrincipled')
            out = mat.node_tree.nodes.get('Material Output')
            if out: mat.node_tree.links.new(bsdf.outputs['BSDF'], out.inputs['Surface'])
        bsdf = mat.node_tree.nodes.get("Principled BSDF")
        if bsdf:
            bsdf.inputs['Base Color'].default_value = mat.diffuse_color

def generate_collision(scene):
    mesh_objs = [o for o in scene.objects if o.type == 'MESH' and not o.name.startswith("_") and "-col" not in o.name]
    for obj in mesh_objs:
        bpy.ops.object.select_all(action='DESELECT')
        obj.select_set(True)
        bpy.context.view_layer.objects.active = obj
        bpy.ops.object.duplicate()
        col = bpy.context.active_object
        col.name = f"{obj.name}-col"
        mod = col.modifiers.new(name="Decimate", type='DECIMATE')
        mod.ratio = 0.1
        bpy.ops.object.modifier_apply(modifier=mod.name)
        col.display_type = 'WIRE'
        col.hide_render = True

def add_bounding_box_visual(scene, center, dims):
    bpy.ops.mesh.primitive_cube_add(size=1, location=center)
    bbox = bpy.context.active_object
    bbox.name = "_bbox"
    bbox.scale = dims
    bbox.display_type = 'WIRE'
    mat = bpy.data.materials.new("BBoxMat")
    mat.diffuse_color = (0.0, 1.0, 1.0, 1.0)
    bbox.data.materials.append(mat)
    bbox.hide_render = False


# --- rig proxies --------------------------------------------------------------

def bone_octahedron(head, tail, width_ratio=0.1):
    head, tail = mathutils.Vector(head), mathutils.Vector(tail)
    d = tail - head; L = d.length
    if L < 1e-6: return [], []
    d_n = d.normalized()
    up = mathutils.Vector((0, 0, 1))
    if abs(d_n.dot(up)) > 0.99: up = mathutils.Vector((0, 1, 0))
    right = d_n.cross(up).normalized(); up = right.cross(d_n).normalized()
    w = width_ratio * L
    p0, p3 = head, tail
    p1 = head + d_n * (L * 0.15); p2 = head + d_n * (L * 0.85)
    ring1 = [p1 + right * w, p1 + up * w, p1 - right * w, p1 - up * w]
    ring2 = [p2 + right * w, p2 + up * w, p2 - right * w, p2 - up * w]
    verts = [p0, p3] + ring1 + ring2
    faces = [
        (0, 2, 3), (0, 3, 4), (0, 4, 5), (0, 5, 2),
        (1, 6, 7), (1, 7, 8), (1, 8, 9), (1, 9, 6),
        (2, 3, 7, 6), (3, 4, 8, 7), (4, 5, 9, 8), (5, 2, 6, 9),
    ]
    return verts, faces

def generate_rig_proxies(scene):
    has_bones = False
    bone_mat = bpy.data.materials.get("BoneXRayMat") or bpy.data.materials.new("BoneXRayMat")
    bone_mat.diffuse_color = (1.0, 0.25, 0.0, 1.0)
    for obj in scene.objects:
        if obj.type == "ARMATURE":
            has_bones = True
            proxy_name = f"_rig_proxy_{obj.name}"
            if proxy_name in bpy.data.objects: continue
            verts, faces, offset = [], [], 0
            for bone in obj.data.bones:
                v, f = bone_octahedron(obj.matrix_world @ bone.head_local, obj.matrix_world @ bone.tail_local)
                verts.extend(v)
                for face in f: faces.append(tuple(i + offset for i in face))
                offset += len(v)
            if not verts: continue
            mesh = bpy.data.meshes.new(proxy_name)
            mesh.from_pydata(verts, [], faces); mesh.validate(); mesh.update()
            proxy_obj = bpy.data.objects.new(proxy_name, mesh)
            proxy_obj.data.materials.append(bone_mat)
            scene.collection.objects.link(proxy_obj)
    return has_bones


# --- rendering ----------------------------------------------------------------

def setup_stamp(scene, text):
    scene.render.use_stamp = True
    scene.render.use_stamp_note = True
    scene.render.stamp_note_text = text
    scene.render.stamp_font_size = 32
    for attr in ["labels", "camera", "date", "filename", "frame", "lens", "marker", "memory", "render_time", "scene", "time", "hostname"]:
        setattr(scene.render, f"use_stamp_{attr}", False)
    scene.render.stamp_foreground = (0.0, 0.0, 0.0, 1.0)
    scene.render.stamp_background = (1.0, 1.0, 1.0, 0.0)

def frame_camera_view(camera, center, dims, view_name, res_x, res_y):
    dx, dy, dz = dims
    aspect = res_x / res_y
    margin = 1.05 if view_name != "ISO" else 1.0
    camera.data.type = "ORTHO"
    dist = max(dx, dy, dz) * 4.0
    if view_name == "F": camera.rotation_euler = (math.radians(90), 0, 0); camera.location = center + mathutils.Vector((0, -dist, 0))
    elif view_name == "R": camera.rotation_euler = (math.radians(90), 0, math.radians(90)); camera.location = center + mathutils.Vector((dist, 0, 0))
    elif view_name == "T": camera.rotation_euler = (0, 0, 0); camera.location = center + mathutils.Vector((0, 0, dist))
    elif view_name == "ISO":
        direction = mathutils.Vector((1, -1, 1)).normalized()
        camera.location = center + direction * dist
        camera.rotation_euler = (center - camera.location).normalized().to_track_quat("-Z", "Y").to_euler()
    quat = camera.rotation_euler.to_quaternion()
    right, up = quat @ mathutils.Vector((1, 0, 0)), quat @ mathutils.Vector((0, 1, 0))
    hx, hy, hz = dx / 2.0, dy / 2.0, dz / 2.0
    corners = [mathutils.Vector((x, y, z)) for x in (-hx, hx) for y in (-hy, hy) for z in (-hz, hz)]
    min_r, max_r, min_u, max_u = float('inf'), float('-inf'), float('inf'), float('-inf')
    for c in corners:
        r, u = c.dot(right), c.dot(up)
        min_r, max_r, min_u, max_u = min(min_r, r), max(max_r, r), min(min_u, u), max(max_u, u)
    width, height = max_r - min_r, max_u - min_u
    required_scale = max(width, height * aspect) if aspect >= 1.0 else max(height, width / aspect)
    camera.data.ortho_scale = required_scale * margin
    camera.data.clip_start = 0.01
    camera.data.clip_end = dist * 4.0

def render_single(scene, camera, center, dims, view_name, out_path, res_x, res_y, use_xray, has_bones, outline):
    frame_camera_view(camera, center, dims, view_name, res_x, res_y)
    setup_stamp(scene, f"{view_name} | Size: {dims[0]:.2f} x {dims[1]:.2f} x {dims[2]:.2f}")
    scene.display.shading.show_object_outline = outline
    if outline:
        scene.display.shading.object_outline_color = (0.0, 0.0, 0.0)
    if not use_xray or not has_bones:
        scene.render.filepath = str(out_path)
        bpy.ops.render.render(write_still=True)
        img = bpy.data.images.load(str(out_path))
        arr = np.empty(res_x * res_y * 4, dtype=np.float32)
        img.pixels.foreach_get(arr); arr = arr.reshape((res_y, res_x, 4))
        bpy.data.images.remove(img)
        a = arr[:, :, 3:4]
        rgb = arr[:, :, :3] * a + (1.0 - a)
        final = np.zeros((res_y, res_x, 4), dtype=np.float32)
        final[:, :, :3] = rgb
        final[:, :, 3] = 1.0
        img_out = bpy.data.images.new("flat", width=res_x, height=res_y, alpha=True)
        img_out.alpha_mode = 'STRAIGHT'; img_out.pixels.foreach_set(final.ravel())
        img_out.filepath_raw = str(out_path); img_out.file_format = 'PNG'; img_out.save()
        bpy.data.images.remove(img_out)
        return
    mesh_objs = [o for o in scene.objects if o.type == 'MESH' and not o.name.startswith("_rig_proxy_") and o.name != "_bbox" and not o.name.endswith("-col")]
    bone_objs = [o for o in scene.objects if o.name.startswith("_rig_proxy_")]
    tmp_mesh, tmp_bones = out_path.parent / f"{view_name}_m.png", out_path.parent / f"{view_name}_b.png"
    for o in mesh_objs: o.hide_render = False
    for o in bone_objs: o.hide_render = True
    scene.display.shading.color_type = 'MATERIAL'
    scene.render.filepath = str(tmp_mesh)
    bpy.ops.render.render(write_still=True)
    for o in mesh_objs: o.hide_render = True
    for o in bone_objs: o.hide_render = False
    scene.display.shading.light = 'FLAT'
    scene.render.filepath = str(tmp_bones)
    bpy.ops.render.render(write_still=True)
    for o in mesh_objs: o.hide_render = False
    for o in bone_objs: o.hide_render = False
    scene.display.shading.light = 'STUDIO'
    img_m = bpy.data.images.load(str(tmp_mesh)); arr_m = np.empty(res_x * res_y * 4, dtype=np.float32); img_m.pixels.foreach_get(arr_m); arr_m = arr_m.reshape((res_y, res_x, 4))
    img_b = bpy.data.images.load(str(tmp_bones)); arr_b = np.empty(res_x * res_y * 4, dtype=np.float32); img_b.pixels.foreach_get(arr_b); arr_b = arr_b.reshape((res_y, res_x, 4))
    bpy.data.images.remove(img_m); bpy.data.images.remove(img_b)
    arr_m[:, :, 3] *= 0.3
    a_m, a_b = arr_m[:, :, 3:4], arr_b[:, :, 3:4]
    a_out = a_b + a_m * (1.0 - a_b)
    safe = np.where(a_out > 0.0001, a_out, 1.0)
    rgb_out = (arr_b[:, :, :3] * a_b + arr_m[:, :, :3] * a_m * (1.0 - a_b)) / safe
    rgb_out = np.where(a_out > 0.0001, rgb_out, 0.0)
    rgb_final = rgb_out * a_out + (1.0 - a_out)
    final = np.zeros((res_y, res_x, 4), dtype=np.float32)
    final[:, :, :3] = rgb_final
    final[:, :, 3] = 1.0
    img_out = bpy.data.images.new(f"comp_{view_name}", width=res_x, height=res_y, alpha=True)
    img_out.alpha_mode = 'STRAIGHT'; img_out.pixels.foreach_set(final.ravel())
    img_out.filepath_raw = str(out_path); img_out.file_format = 'PNG'; img_out.save()
    bpy.data.images.remove(img_out)

def setup_engine(scene):
    scene.render.engine = "BLENDER_WORKBENCH"
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.compression = 50
    scene.render.image_settings.color_mode = 'RGBA'
    scene.display.render_aa = 'FXAA'
    scene.display.shading.light = 'STUDIO'
    scene.display.shading.background_type = 'VIEWPORT'
    scene.display.shading.background_color = (1.0, 1.0, 1.0)
    scene.display.shading.color_type = 'MATERIAL'
    scene.render.film_transparent = True

def make_grid(images, cols, rows, gap, out_path, res_x, res_y):
    img_w, img_h = cols * res_x + (cols - 1) * gap, rows * res_y + (rows - 1) * gap
    pixels_out = np.ones((img_h, img_w, 4), dtype=np.float32)
    for i, path in enumerate(images):
        img = bpy.data.images.load(str(path))
        arr = np.empty(res_x * res_y * 4, dtype=np.float32)
        img.pixels.foreach_get(arr); arr = arr.reshape((res_y, res_x, 4))
        y_off, x_off = (rows - 1 - i // cols) * (res_y + gap), (i % cols) * (res_x + gap)
        pixels_out[y_off:y_off+res_y, x_off:x_off+res_x, :] = arr
        bpy.data.images.remove(img)
    img_out = bpy.data.images.new("grid", width=img_w, height=img_h, alpha=True)
    img_out.alpha_mode = 'STRAIGHT'; img_out.pixels.foreach_set(pixels_out.ravel())
    img_out.filepath_raw = str(out_path); img_out.file_format = 'PNG'; img_out.save()
    bpy.data.images.remove(img_out)

def render_previews(scene, has_bones, temp_dir, stem, center, dims,
                    res_x, res_y, outline, bbox, bbox_margin, anim):
    setup_engine(scene)
    camera = ensure_camera(scene)
    scene.render.resolution_x = res_x
    scene.render.resolution_y = res_y
    scene.render.resolution_percentage = 100
    views_tmp = temp_dir / "views"; views_tmp.mkdir(exist_ok=True)

    cam_dims = tuple(d * bbox_margin for d in dims) if bbox else dims
    if bbox:
        add_bounding_box_visual(scene, center, cam_dims)

    try:
        views = ["F", "R", "T", "ISO"]
        tmp_paths = [views_tmp / f"{v}.png" for v in views]
        for view, out_path in zip(views, tmp_paths):
            render_single(scene, camera, center, cam_dims, view, out_path, res_x, res_y, True, has_bones, outline)
        make_grid(tmp_paths, 2, 2, 2, temp_dir / f"{stem}.png", res_x, res_y)

        if anim > 0:
            anim_paths = []
            total_frames = scene.frame_end - scene.frame_start + 1
            step = max(1, total_frames // anim)
            for i in range(anim):
                f = scene.frame_start + i * step
                set_frame(scene, f)
                for o in list(scene.objects):
                    if o.name.startswith("_rig_proxy_"): bpy.data.objects.remove(o, do_unlink=True)
                generate_rig_proxies(scene)
                p = views_tmp / f"anim_{i}.png"
                render_single(scene, camera, center, cam_dims, "ISO", p, res_x, res_y, True, has_bones, outline)
                anim_paths.append(p)
            cols = math.ceil(math.sqrt(anim))
            rows = math.ceil(anim / cols)
            make_grid(anim_paths, cols, rows, 2, temp_dir / f"{stem}_anim.png", res_x, res_y)
    finally:
        shutil.rmtree(views_tmp, ignore_errors=True)


# --- main ---------------------------------------------------------------------

def save_blend(path): bpy.ops.wm.save_as_mainfile(filepath=str(path))
def export_model(path, fmt):
    if fmt == "glb": bpy.ops.export_scene.gltf(filepath=str(path), export_format="GLB")
    elif fmt == "gltf": bpy.ops.export_scene.gltf(filepath=str(path), export_format="GLTF_SEPARATE")
    elif fmt == "fbx": bpy.ops.export_scene.fbx(filepath=str(path))
    elif fmt == "obj": bpy.ops.wm.obj_export(filepath=str(path)) if hasattr(bpy.ops.wm, "obj_export") else bpy.ops.export_scene.obj(filepath=str(path))

def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    p = argparse.ArgumentParser(prog="blender.sh")
    p.add_argument("script")
    p.add_argument("--config", metavar="PATH", help="override Script.conf")
    p.add_argument("--root", metavar="PATH", help="override project root")
    p.add_argument("--out", metavar="DIR", help="override output directory")
    p.add_argument("--frame", type=int, default=None)
    p.add_argument("--anim", type=int, default=None)
    p.add_argument("--outline", action="store_true", default=None)
    p.add_argument("--bbox", action="store_true", default=None)
    p.add_argument("--model", dest="model_format", choices=["glb", "gltf", "fbx", "obj"], default=None)
    p.add_argument("--no-blend", dest="no_blend", action="store_true", default=None)
    p.add_argument("--no-model", dest="no_model", action="store_true", default=None)
    p.add_argument("--no-preview", dest="no_preview", action="store_true", default=None)
    args = p.parse_args(argv)

    script = pathlib.Path(args.script).resolve()
    if not script.is_file():
        report.fail(f"script not found: {script}")
        return 2

    root = pathlib.Path(args.root).resolve() if args.root else paths.find_root(script)
    cfg = config.load(
        HERE, NAME,
        defaults=DEFAULTS,
        group=GROUP,
        root=root,
        config_path=args.config,
    )

    outline = pick(args.outline, cfg, "outline", False)
    bbox = pick(args.bbox, cfg, "bbox", False)
    bbox_margin = float(cfg.get("bbox_margin", 1.1))
    anim = pick(args.anim, cfg, "anim", 0)
    model_format = pick(args.model_format, cfg, "model_format", "glb")
    no_blend = pick(args.no_blend, cfg, "no_blend", False)
    no_model = pick(args.no_model, cfg, "no_model", False)
    no_preview = pick(args.no_preview, cfg, "no_preview", False)

    res_str = str(cfg.get("resolution", "640x360")).lower()
    try:
        res_x, res_y = (int(v) for v in res_str.split("x"))
    except ValueError:
        report.fail(f"invalid resolution: {res_str!r} (expected WxH)")
        return 2

    if args.out:
        out_dir = pathlib.Path(args.out).resolve()
        out_dir.mkdir(parents=True, exist_ok=True)
    else:
        out_dir = resolve_output_dir(cfg, script)

    stem = script.stem
    temp_dir = pathlib.Path(tempfile.mkdtemp(prefix=".blender_tmp_", dir=out_dir))

    try:
        reset_scene()
        exec(compile(script.read_text(encoding="utf-8"), str(script), "exec"), {"__name__": "__main__", "__file__": str(script)})
        scene = current_scene()
        if args.frame is not None:
            set_frame(scene, args.frame)

        center, dims, model_info = calculate_model_info(scene)
        sync_materials_for_gltf(scene)
        generate_collision(scene)

        if not no_blend:
            save_blend(temp_dir / f"{stem}.blend")
        if not no_model:
            export_model(temp_dir / f"{stem}.{model_format}", model_format)

        if not no_preview:
            has_bones = generate_rig_proxies(scene)
            render_previews(scene, has_bones, temp_dir, stem, center, dims,
                            res_x, res_y, outline, bbox, bbox_margin, anim)

        artifacts = {}
        if not no_blend:
            dest = out_dir / f"{stem}.blend"; os.replace(temp_dir / f"{stem}.blend", dest); artifacts["blend"] = str(dest)
        if not no_model:
            dest = out_dir / f"{stem}.{model_format}"; os.replace(temp_dir / f"{stem}.{model_format}", dest); artifacts["model"] = str(dest)
        if not no_preview:
            dest = out_dir / f"{stem}.png"; os.replace(temp_dir / f"{stem}.png", dest); artifacts["preview"] = str(dest)
            if anim > 0:
                dest = out_dir / f"{stem}_anim.png"; os.replace(temp_dir / f"{stem}_anim.png", dest); artifacts["anim"] = str(dest)

        stats_path = out_dir / f"{stem}.json"
        io.write_atomic(stats_path, json.dumps(model_info, indent=2, ensure_ascii=False))
        artifacts["stats"] = str(stats_path)

        report.ok(frame=scene.frame_current, artifacts=artifacts, model_info=model_info)
        return 0
    except Exception as e:
        report.fail(f"{type(e).__name__}: {e}", traceback=traceback.format_exc())
        return 1
    finally:
        shutil.rmtree(temp_dir, ignore_errors=True)

if __name__ == "__main__":
    sys.exit(main())
