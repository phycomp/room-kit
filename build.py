#!/usr/bin/env python3
"""無頭 Blender：可重組的「家庭空間環境」模組化 3D 套件。

用法：
  blender -b --factory-startup --python-exit-code 1 \
    --python build.py -- OUTDIR

設計原則：
  - 所有幾何由 bpy 產生，不呼叫任何外部 3D API、不用 Docker、不接金流。
  - 每個模組只建立一次原型（PROTOTYPES/MOD_*），樣品與模組庫都用「連結複製」
    共用同一份 mesh data，證明确實可重用。
  - 原型物件隱藏且不被選取，故不會進入 GLB / 算圖。
  - 單位為公尺；模組原點在地面中心。

交付宣告：本模型為視覺化/模擬用，非建築師簽證圖，不可施工。
"""

import bpy
import hashlib
import json
import math
import os
import sys
from mathutils import Matrix, Vector

NAME = "modular-home-kit"


# ---------------------------------------------------------------------------
# 基本工具
# ---------------------------------------------------------------------------

def outdir_from_argv():
    if "--" not in sys.argv:
        raise SystemExit("usage: blender -b -P build.py -- OUTDIR")
    tail = sys.argv[sys.argv.index("--") + 1:]
    if not tail:
        raise SystemExit("usage: blender -b -P build.py -- OUTDIR")
    return os.path.abspath(tail[0])


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def clear_scene():
    bpy.ops.object.select_all(action="SELECT")
    bpy.ops.object.delete(use_global=False)
    for blocks in (bpy.data.meshes, bpy.data.materials, bpy.data.curves,
                   bpy.data.cameras, bpy.data.lights, bpy.data.collections):
        for block in list(blocks):
            if block.users == 0:
                blocks.remove(block)


def ensure_collection(name, parent=None):
    col = bpy.data.collections.get(name)
    if col is None:
        col = bpy.data.collections.new(name)
        (parent or bpy.context.scene.collection).children.link(col)
    return col


def move_to(obj, col):
    for old in list(obj.users_collection):
        old.objects.unlink(obj)
    col.objects.link(obj)
    return obj


def pbr(name, color, metallic=0.0, roughness=0.65):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    bsdf = next(n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    bsdf.inputs["Base Color"].default_value = (
        float(color[0]), float(color[1]), float(color[2]), 1.0)
    bsdf.inputs["Metallic"].default_value = float(metallic)
    bsdf.inputs["Roughness"].default_value = float(roughness)
    mat.diffuse_color = (float(color[0]), float(color[1]), float(color[2]), 1.0)
    return mat


MATS = {}


def build_materials():
    palette = {
        "oak":        ((0.66, 0.48, 0.31), 0.0, 0.72),
        "oak_light":  ((0.79, 0.65, 0.45), 0.0, 0.70),
        "wall":       ((0.91, 0.89, 0.84), 0.0, 0.88),
        "white":      ((0.95, 0.95, 0.93), 0.0, 0.80),
        "sage":       ((0.56, 0.64, 0.56), 0.0, 0.82),
        "charcoal":   ((0.15, 0.16, 0.18), 0.1, 0.55),
        "metal":      ((0.11, 0.11, 0.12), 0.72, 0.34),
        "steel":      ((0.63, 0.66, 0.69), 0.78, 0.30),
        "glass":      ((0.68, 0.82, 0.90), 0.0, 0.12),
        "beige":      ((0.79, 0.73, 0.63), 0.0, 0.90),
        "grey":       ((0.55, 0.57, 0.59), 0.0, 0.92),
        "linen":      ((0.86, 0.82, 0.73), 0.0, 0.94),
        "green":      ((0.29, 0.46, 0.26), 0.0, 0.85),
        "terracotta": ((0.69, 0.39, 0.27), 0.0, 0.80),
        "stone":      ((0.72, 0.72, 0.70), 0.0, 0.60),
        "stage":      ((0.20, 0.22, 0.26), 0.0, 0.95),
    }
    for key, (color, metallic, rough) in palette.items():
        MATS[key] = pbr("MAT_" + key, color, metallic, rough)


# ---------------------------------------------------------------------------
# 模組登錄 / 原型建構
# ---------------------------------------------------------------------------

CATALOG = {}
PROTOS = {}
CURRENT = None
PROTOS_COL = None


def module(key, category, label, size):
    def deco(fn):
        CATALOG[key] = {
            "key": key, "category": category, "label": label,
            "size_m": list(size), "builder": fn,
        }
        return fn
    return deco


def begin(key):
    global CURRENT
    CURRENT = ensure_collection("MOD_" + key, PROTOS_COL)
    return CURRENT


def _hide_prototype(obj):
    obj.hide_render = True
    obj.hide_viewport = True
    return obj


def add_box(name, center, size, mat, bevel=0.0, hide=True):
    """以中心點建立長方體；bevel 用在硬表面，數值為公尺。"""
    hx, hy, hz = (float(v) / 2.0 for v in size)
    verts = [
        (-hx, -hy, -hz), (-hx, -hy, hz), (-hx, hy, -hz), (-hx, hy, hz),
        (hx, -hy, -hz), (hx, -hy, hz), (hx, hy, -hz), (hx, hy, hz),
    ]
    faces = [
        (0, 2, 6, 4), (1, 5, 7, 3), (0, 4, 5, 1),
        (2, 3, 7, 6), (0, 1, 3, 2), (4, 6, 7, 5),
    ]
    mesh = bpy.data.meshes.new(name + "_MESH")
    mesh.from_pydata(verts, [], faces)
    mesh.update()
    mesh.materials.append(MATS[mat])
    obj = bpy.data.objects.new(name, mesh)
    CURRENT.objects.link(obj)
    obj.location = center
    if bevel > 0.0:
        mod = obj.modifiers.new("Bevel", "BEVEL")
        mod.width = bevel
        mod.segments = 2
        mod.limit_method = "ANGLE"
    return _hide_prototype(obj) if hide else obj


def add_prim(kind, name, center, mat, smooth=False, hide=True, **kwargs):
    fn = getattr(bpy.ops.mesh, "primitive_%s_add" % kind)
    fn(location=center, **kwargs)
    obj = bpy.context.active_object
    obj.name = name
    obj.data.materials.append(MATS[mat])
    move_to(obj, CURRENT)
    if smooth:
        for poly in obj.data.polygons:
            poly.use_smooth = True
    return _hide_prototype(obj) if hide else obj


def add_text(name, body, location, size=0.22):
    curve = bpy.data.curves.new(name + "_FONT", type="FONT")
    curve.body = body
    curve.size = size
    curve.align_x = "CENTER"
    curve.materials.append(MATS["charcoal"])
    obj = bpy.data.objects.new(name, curve)
    CURRENT.objects.link(obj)
    obj.location = location
    return obj


# ----- 結構模組 -------------------------------------------------------------

@module("floor_tile", "structure", "木地板 1m²", (1.0, 1.0, 0.06))
def _floor_tile():
    for i in range(4):
        x = -0.375 + i * 0.25
        add_box("floor_plank_%d" % i, (x, 0, -0.03),
                (0.246, 1.0, 0.06), "oak", bevel=0.004)


@module("wall_plain", "structure", "實牆 1m", (1.0, 0.12, 2.7))
def _wall_plain():
    add_box("wall_body", (0, 0, 1.35), (1.0, 0.12, 2.7), "wall")
    add_box("wall_base", (0, -0.07, 0.055), (1.0, 0.03, 0.11), "white")


@module("wall_window", "structure", "開窗牆 1m", (1.0, 0.12, 2.7))
def _wall_window():
    add_box("win_pier_l", (-0.35, 0, 1.35), (0.30, 0.12, 2.7), "wall")
    add_box("win_pier_r", (0.35, 0, 1.35), (0.30, 0.12, 2.7), "wall")
    add_box("win_sill", (0, 0, 0.25), (0.40, 0.12, 0.50), "wall")
    add_box("win_head", (0, 0, 2.50), (0.40, 0.12, 0.40), "wall")
    add_box("win_glass", (0, 0, 1.40), (0.40, 0.02, 1.80), "glass")
    for x in (-0.20, 0.20):
        add_box("win_frame_v_%s" % x, (x, 0, 1.40), (0.025, 0.14, 1.85), "metal")
    for z in (0.50, 2.30):
        add_box("win_frame_h_%s" % z, (0, 0, z), (0.42, 0.14, 0.025), "metal")


@module("wall_door", "structure", "門洞牆 1m", (1.0, 0.12, 2.7))
def _wall_door():
    add_box("door_pier_l", (-0.475, 0, 1.35), (0.05, 0.12, 2.7), "wall")
    add_box("door_pier_r", (0.475, 0, 1.35), (0.05, 0.12, 2.7), "wall")
    add_box("door_lintel", (0, 0, 2.40), (0.90, 0.12, 0.60), "wall")
    add_box("door_leaf", (0, 0.065, 1.05), (0.86, 0.04, 2.10), "oak_light", bevel=0.008)
    add_prim("cylinder", "door_knob", (0.34, -0.02, 1.05), "metal",
             radius=0.035, depth=0.05, vertices=16)


@module("half_wall", "structure", "矮隔牆 1m", (1.0, 0.12, 1.2))
def _half_wall():
    add_box("half_body", (0, 0, 0.60), (1.0, 0.12, 1.2), "wall")
    add_box("half_cap", (0, 0, 1.215), (1.02, 0.14, 0.03), "oak_light")


@module("ceiling_tile", "structure", "天花板 1m²", (1.0, 1.0, 0.05))
def _ceiling_tile():
    add_box("ceil_body", (0, 0, 2.725), (1.0, 1.0, 0.05), "white")


# ----- 客餐廳模組 -----------------------------------------------------------

@module("sofa_3", "living", "三人沙發", (2.1, 0.9, 0.85))
def _sofa_3():
    add_box("sofa_base", (0, 0, 0.30), (2.10, 0.90, 0.24), "beige", bevel=0.04)
    add_box("sofa_back", (0, 0.36, 0.66), (2.10, 0.18, 0.56), "beige", bevel=0.04)
    for x in (-0.96, 0.96):
        add_box("sofa_arm_%s" % x, (x, 0, 0.58), (0.18, 0.90, 0.48), "beige", bevel=0.03)
    for i in range(3):
        x = -0.60 + i * 0.60
        add_box("sofa_cushion_%d" % i, (x, -0.06, 0.47),
                (0.56, 0.70, 0.12), "linen", bevel=0.03)
    for x in (-0.92, 0.92):
        for y in (-0.36, 0.36):
            add_prim("cylinder", "sofa_leg_%s_%s" % (x, y), (x, y, 0.06), "metal",
                     radius=0.025, depth=0.12, vertices=12)


@module("coffee_table", "living", "茶几", (1.1, 0.6, 0.42))
def _coffee_table():
    add_box("ct_top", (0, 0, 0.42), (1.10, 0.60, 0.055), "oak", bevel=0.012)
    add_box("ct_shelf", (0, 0, 0.14), (0.98, 0.50, 0.025), "oak_light")
    for x in (-0.49, 0.49):
        for y in (-0.24, 0.24):
            add_box("ct_leg_%s_%s" % (x, y), (x, y, 0.21), (0.045, 0.045, 0.42), "metal")


@module("tv_console", "living", "電視櫃＋電視", (1.8, 0.4, 1.55))
def _tv_console():
    add_box("tv_cab", (0, 0, 0.25), (1.80, 0.40, 0.48), "oak_light", bevel=0.01)
    add_box("tv_screen", (0, -0.06, 1.16), (1.34, 0.055, 0.76), "charcoal", bevel=0.012)
    add_box("tv_bezel", (0, -0.03, 1.16), (1.20, 0.02, 0.64), "steel")
    add_box("tv_stand", (0, 0, 0.54), (0.32, 0.20, 0.06), "metal")
    add_box("tv_neck", (0, 0, 0.78), (0.06, 0.06, 0.48), "metal")


@module("dining_set", "living", "餐桌＋四椅", (1.4, 1.9, 0.78))
def _dining_set():
    add_box("dt_top", (0, 0, 0.76), (1.40, 0.80, 0.055), "oak", bevel=0.014)
    for x in (-0.62, 0.62):
        for y in (-0.32, 0.32):
            add_box("dt_leg_%s_%s" % (x, y), (x, y, 0.38), (0.05, 0.05, 0.76), "oak")
    for i, x in enumerate((-0.36, 0.36)):
        for j, y in enumerate((-0.66, 0.66)):
            add_box("chair_seat_%d_%d" % (i, j), (x, y, 0.45),
                    (0.42, 0.42, 0.05), "beige", bevel=0.012)
            add_box("chair_back_%d_%d" % (i, j),
                    (x, y + (0.21 if y > 0 else -0.21), 0.70),
                    (0.42, 0.05, 0.46), "beige", bevel=0.012)
            for cx in (x - 0.17, x + 0.17):
                for cy in (y - 0.17, y + 0.17):
                    add_box("chair_leg_%d_%d_%s_%s" % (i, j, cx, cy),
                            (cx, cy, 0.22), (0.035, 0.035, 0.44), "oak")


@module("bookshelf", "living", "書架", (0.9, 0.35, 1.8))
def _bookshelf():
    for x in (-0.43, 0.43):
        add_box("bs_side_%s" % x, (x, 0, 0.90), (0.04, 0.34, 1.80), "oak_light")
    add_box("bs_back", (0, 0.15, 0.90), (0.90, 0.02, 1.80), "oak")
    for z in (0.30, 0.75, 1.20, 1.65):
        add_box("bs_shelf_%s" % z, (0, 0, z), (0.86, 0.32, 0.03), "oak_light")
    for i, x in enumerate((-0.30, -0.18, -0.06, 0.12, 0.28)):
        add_box("bs_book_%d" % i, (x, 0, 0.42 + (i % 2) * 0.01),
                (0.075, 0.22, 0.22 + (i % 3) * 0.04),
                ("sage" if i % 2 else "terracotta"))


@module("plant", "living", "室內植栽", (0.5, 0.5, 1.3))
def _plant():
    add_prim("cylinder", "plant_pot", (0, 0, 0.15), "terracotta",
             radius=0.19, depth=0.30, vertices=24)
    add_prim("cylinder", "plant_soil", (0, 0, 0.30), "charcoal",
             radius=0.17, depth=0.02, vertices=24)
    add_prim("cylinder", "plant_stem", (0, 0, 0.62), "green",
             radius=0.02, depth=0.64, vertices=12)
    for i, (z, s) in enumerate(((0.72, 0.34), (0.96, 0.30), (1.16, 0.23))):
        obj = add_prim("ico_sphere", "plant_leaf_%d" % i, (0, 0, z), "green",
                       smooth=True, radius=1.0, subdivisions=2)
        obj.scale = (s, s * 0.85, s * 0.72)


@module("rug", "living", "地毯", (1.8, 1.2, 0.02))
def _rug():
    add_box("rug_body", (0, 0, 0.012), (1.80, 1.20, 0.024), "grey", bevel=0.006)
    add_box("rug_inner", (0, 0, 0.026), (1.56, 0.96, 0.006), "linen")


# ----- 臥室 / 廚浴模組 -------------------------------------------------------

@module("bed_queen", "private", "雙人床", (1.6, 2.0, 1.1))
def _bed_queen():
    add_box("bed_frame", (0, 0, 0.20), (1.60, 2.00, 0.30), "oak", bevel=0.02)
    add_box("bed_mattress", (0, -0.02, 0.45), (1.55, 1.94, 0.20), "white", bevel=0.03)
    add_box("bed_duvet", (0, 0.24, 0.58), (1.50, 1.30, 0.08), "linen", bevel=0.02)
    for x in (-0.38, 0.38):
        add_box("bed_pillow_%s" % x, (x, -0.72, 0.60),
                (0.60, 0.36, 0.12), "white", bevel=0.03)
    add_box("bed_headboard", (0, 1.00, 0.66), (1.60, 0.10, 0.92), "oak_light", bevel=0.02)
    for x in (-0.70, 0.70):
        for y in (-0.85, 0.85):
            add_box("bed_leg_%s_%s" % (x, y), (x, y, 0.05), (0.06, 0.06, 0.10), "metal")


@module("nightstand", "private", "床頭櫃", (0.45, 0.4, 0.5))
def _nightstand():
    add_box("ns_body", (0, 0, 0.25), (0.45, 0.40, 0.50), "oak_light", bevel=0.008)
    add_box("ns_drawer", (0, -0.21, 0.33), (0.38, 0.02, 0.18), "oak")
    add_prim("cylinder", "ns_handle", (0, -0.23, 0.33), "metal",
             radius=0.018, depth=0.04, vertices=12)


@module("wardrobe", "private", "衣櫃", (1.2, 0.6, 2.2))
def _wardrobe():
    add_box("wd_body", (0, 0, 1.10), (1.20, 0.60, 2.20), "white", bevel=0.01)
    for x in (-0.30, 0.30):
        add_box("wd_door_%s" % x, (x, -0.31, 1.10), (0.58, 0.02, 2.10), "oak_light")
        add_box("wd_handle_%s" % x, (x + (0.24 if x > 0 else -0.24), -0.33, 1.10),
                (0.02, 0.03, 0.36), "metal")


@module("desk", "private", "書桌＋椅", (1.2, 1.0, 0.8))
def _desk():
    add_box("desk_top", (0, 0, 0.75), (1.20, 0.60, 0.05), "oak", bevel=0.01)
    for x in (-0.55, 0.55):
        add_box("desk_leg_%s" % x, (x, 0, 0.37), (0.05, 0.55, 0.74), "metal")
    add_box("desk_drawer", (0.38, 0, 0.55), (0.34, 0.52, 0.36), "white")
    add_box("chair2_seat", (0, 0.75, 0.46), (0.44, 0.44, 0.05), "grey", bevel=0.01)
    add_box("chair2_back", (0, 0.96, 0.72), (0.44, 0.05, 0.48), "grey", bevel=0.01)
    add_prim("cylinder", "chair2_base", (0, 0.75, 0.24), "metal",
             radius=0.22, depth=0.04, vertices=20)
    add_prim("cylinder", "chair2_post", (0, 0.75, 0.14), "metal",
             radius=0.03, depth=0.20, vertices=12)


@module("kitchen_counter", "kitchen", "廚房流理台", (1.6, 0.65, 2.3))
def _kitchen_counter():
    add_box("kc_base", (0, 0, 0.43), (1.60, 0.60, 0.86), "white")
    add_box("kc_top", (0, 0, 0.89), (1.66, 0.66, 0.055), "stone", bevel=0.008)
    add_box("kc_sink", (-0.42, 0, 0.92), (0.48, 0.36, 0.025), "steel")
    add_prim("cylinder", "kc_faucet", (-0.42, 0.22, 1.09), "steel",
             radius=0.018, depth=0.34, vertices=14)
    add_box("kc_splash", (0, 0.29, 1.16), (1.60, 0.02, 0.52), "white")
    add_box("kc_upper", (0, 0.20, 1.98), (1.30, 0.36, 0.70), "oak_light")
    for x in (-0.32, 0.32):
        add_box("kc_up_handle_%s" % x, (x, 0.01, 1.98), (0.02, 0.03, 0.28), "metal")


@module("bath_unit", "bath", "浴室設備組", (1.8, 1.6, 2.0))
def _bath_unit():
    # 馬桶
    add_prim("cylinder", "bt_bowl", (-0.55, -0.35, 0.22), "white",
             radius=0.21, depth=0.40, vertices=24)
    add_box("bt_tank", (-0.55, -0.55, 0.60), (0.40, 0.18, 0.42), "white", bevel=0.02)
    # 洗臉盆
    add_box("bt_vanity", (0.58, -0.35, 0.42), (0.62, 0.45, 0.84), "oak_light")
    add_prim("cylinder", "bt_basin", (0.58, -0.35, 0.88), "white",
             radius=0.22, depth=0.10, vertices=24)
    add_prim("cylinder", "bt_tap", (0.58, -0.55, 1.02), "steel",
             radius=0.015, depth=0.22, vertices=12)
    add_box("bt_mirror", (0.58, -0.62, 1.68), (0.58, 0.03, 0.72), "glass")
    # 淋浴玻璃
    add_box("bt_shower_glass", (-0.05, 0.62, 1.05), (1.65, 0.02, 2.00), "glass")
    for x in (-0.88, 0.78):
        add_box("bt_shower_frame_%s" % x, (x, 0.62, 1.05), (0.03, 0.05, 2.02), "metal")


# ---------------------------------------------------------------------------
# 原型 / 連結複製
# ---------------------------------------------------------------------------

def build_prototypes():
    global PROTOS_COL
    PROTOS_COL = ensure_collection("PROTOTYPES")
    bpy.context.view_layer.update()
    for key in sorted(CATALOG):
        begin(key)
        CATALOG[key]["builder"]()
        PROTOS[key] = list(CURRENT.objects)
    bpy.context.view_layer.update()


def instance(key, col, loc, yaw=0.0, prefix="INST"):
    """以共用 mesh data 的連結複製放置模組；loc 為模組原點，yaw 為水平旋轉。"""
    transform = (Matrix.Translation(Vector(loc))
                 @ Matrix.Rotation(math.radians(yaw), 4, "Z"))
    made = []
    for idx, src in enumerate(PROTOS[key]):
        dup = src.copy()
        dup.data = src.data
        dup.name = "%s_%s_%02d" % (prefix, key, idx)
        dup.hide_render = False
        dup.hide_viewport = False
        dup.hide_set(False)
        col.objects.link(dup)
        dup.matrix_world = transform @ src.matrix_world
        made.append(dup)
    return made


def build_library_layout():
    global CURRENT
    lib_col = ensure_collection("LIBRARY")
    labels_col = ensure_collection("LIBRARY_LABELS")
    keys = sorted(CATALOG)
    cols = 5
    rows = math.ceil(len(keys) / cols)
    sx, sy = 2.9, 2.7
    cx, cy = -13.0, 7.0
    for i, key in enumerate(keys):
        r, c = divmod(i, cols)
        x = cx + (c - (cols - 1) / 2.0) * sx
        y = cy + (r - (rows - 1) / 2.0) * sy
        instance(key, lib_col, (x, y, 0), prefix="LIB")
        CURRENT = labels_col
        add_text("LBL_" + key, CATALOG[key]["label"], (x, y - 0.85, 0.03))
    return lib_col, labels_col


def build_sample():
    col = ensure_collection("SAMPLE_HOME")
    inst = []

    # 地坪 6m x 5m
    for i in range(6):
        for j in range(5):
            inst += instance("floor_tile", col, (0.5 + i, 0.5 + j, 0), prefix="SAMPLE")

    # 外牆
    for i in range(6):
        kind = "wall_window" if i in (2, 3) else "wall_plain"
        inst += instance(kind, col, (0.5 + i, 0.0, 0), prefix="SAMPLE")
    for i in range(6):
        kind = "wall_window" if i in (1, 2, 4) else "wall_plain"
        inst += instance(kind, col, (0.5 + i, 5.0, 0), prefix="SAMPLE")
    for j in range(5):
        kind = "wall_window" if j == 2 else "wall_plain"
        inst += instance(kind, col, (0.0, 0.5 + j, 0), yaw=90, prefix="SAMPLE")
    for j in range(5):
        kind = "wall_window" if j in (1, 3) else "wall_plain"
        inst += instance(kind, col, (6.0, 0.5 + j, 0), yaw=90, prefix="SAMPLE")

    # 臥室與客廳的矮隔牆
    for y in (1.3, 2.2):
        inst += instance("half_wall", col, (3.3, y, 0), yaw=90, prefix="SAMPLE")

    # 客廳
    inst += instance("sofa_3", col, (1.7, 0.85, 0), yaw=180, prefix="SAMPLE")
    inst += instance("rug", col, (1.7, 1.75, 0), prefix="SAMPLE")
    inst += instance("coffee_table", col, (1.7, 1.85, 0), prefix="SAMPLE")
    inst += instance("tv_console", col, (1.7, 2.85, 0), prefix="SAMPLE")
    inst += instance("bookshelf", col, (0.35, 1.9, 0), yaw=90, prefix="SAMPLE")
    inst += instance("plant", col, (3.0, 0.6, 0), prefix="SAMPLE")

    # 餐廳 / 書房
    inst += instance("dining_set", col, (1.7, 4.05, 0), prefix="SAMPLE")
    inst += instance("desk", col, (0.55, 4.45, 0), yaw=90, prefix="SAMPLE")

    # 臥室
    inst += instance("bed_queen", col, (4.6, 1.35, 0), prefix="SAMPLE")
    inst += instance("nightstand", col, (3.62, 2.35, 0), prefix="SAMPLE")
    inst += instance("nightstand", col, (5.58, 2.35, 0), prefix="SAMPLE")
    inst += instance("wardrobe", col, (5.35, 0.65, 0), yaw=90, prefix="SAMPLE")

    # 廚房 / 浴室
    inst += instance("kitchen_counter", col, (4.7, 4.55, 0), yaw=180, prefix="SAMPLE")
    inst += instance("bath_unit", col, (5.0, 3.35, 0), prefix="SAMPLE")

    return col, inst


# ---------------------------------------------------------------------------
# 舞台 / 算圖
# ---------------------------------------------------------------------------

def choose_engine():
    scene = bpy.context.scene
    preferred = os.environ.get("MODEL_ENGINE", "CYCLES")
    order = [preferred] + [e for e in ("CYCLES", "BLENDER_EEVEE", "BLENDER_EEVEE_NEXT")
                           if e != preferred]
    for engine in order:
        try:
            scene.render.engine = engine
            return engine
        except (TypeError, ValueError):
            continue
    return scene.render.engine


def add_camera(name, loc, target, col, clip=200.0):
    bpy.ops.object.camera_add(location=loc)
    cam = bpy.context.active_object
    cam.name = name
    move_to(cam, col)
    cam.rotation_euler = (Vector(target) - cam.location).to_track_quat("-Z", "Y").to_euler()
    cam.data.clip_end = clip
    return cam


def setup_stage():
    global CURRENT
    CURRENT = ensure_collection("STAGE")
    add_box("STAGE_floor", (0, 0, -0.09), (80, 80, 0.06), "stage", hide=False)

    bpy.ops.object.light_add(type="AREA", location=(-6, -8, 16))
    key = bpy.context.active_object
    key.name = "LGT_key"
    move_to(key, CURRENT)
    key.data.energy = 2600
    key.data.shape = "DISK"
    key.data.size = 12

    bpy.ops.object.light_add(type="AREA", location=(12, 10, 12))
    fill = bpy.context.active_object
    fill.name = "LGT_fill"
    move_to(fill, CURRENT)
    fill.data.energy = 1500
    fill.data.color = (0.84, 0.90, 1.0)
    fill.data.shape = "DISK"
    fill.data.size = 10

    bpy.ops.object.light_add(type="SUN", location=(4, -6, 14))
    sun = bpy.context.active_object
    sun.name = "LGT_sun"
    move_to(sun, CURRENT)
    sun.data.energy = 1.3
    sun.data.angle = math.radians(10)
    sun.rotation_euler = (math.radians(32), 0, math.radians(-20))

    world = bpy.context.scene.world or bpy.data.worlds.new("WORLD")
    bpy.context.scene.world = world
    world.use_nodes = True
    bg = next((n for n in world.node_tree.nodes if n.type == "BACKGROUND"), None)
    if bg is None:
        bg = world.node_tree.nodes.new("ShaderNodeBackground")
    bg.inputs["Color"].default_value = (0.30, 0.34, 0.40, 1.0)
    bg.inputs["Strength"].default_value = 0.60

    cams = {
        "library": add_camera("CAM_library", (-13, -15, 19), (-13, 7, 1), CURRENT, 200),
        "sample-iso": add_camera("CAM_sample_iso", (11, -9, 9), (3, 2.5, 1), CURRENT, 120),
        "sample-top": add_camera("CAM_sample_top", (3, 2.5, 18), (3, 2.5, 0), CURRENT, 120),
        "sample-inside": add_camera("CAM_sample_inside", (1.7, 1.6, 1.6), (1.7, 2.9, 1.1), CURRENT, 120),
        "sample-living": add_camera("CAM_sample_living", (0.5, 0.4, 1.35), (1.8, 1.7, 0.8), CURRENT, 120),
    }
    return cams


def set_visibility(lib_col, labels_col, sample_col, library_on):
    lib_col.hide_render = not library_on
    labels_col.hide_render = not library_on
    sample_col.hide_render = library_on


def render_views(outdir, cams, lib_col, labels_col, sample_col):
    scene = bpy.context.scene
    engine = choose_engine()
    samples = int(os.environ.get("MODEL_SAMPLES", "24"))
    if engine == "CYCLES":
        scene.cycles.samples = samples
        scene.cycles.use_denoising = True
    elif hasattr(scene, "eevee") and hasattr(scene.eevee, "taa_render_samples"):
        scene.eevee.taa_render_samples = samples
    res = int(os.environ.get("MODEL_RES", "800"))
    scene.render.resolution_x = res
    scene.render.resolution_y = res
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.render.film_transparent = False

    renders_dir = os.path.join(outdir, "renders")
    os.makedirs(renders_dir, exist_ok=True)
    made = []
    for name, cam in cams.items():
        set_visibility(lib_col, labels_col, sample_col, name == "library")
        scene.camera = cam
        path = os.path.join(renders_dir, name + ".png")
        scene.render.filepath = path
        bpy.ops.render.render(write_still=True)
        made.append(path)
        print("RENDER_DONE %s" % name)
    return engine, made


def export_selection(objects, path):
    bpy.ops.object.select_all(action="DESELECT")
    for obj in objects:
        obj.select_set(True)
    bpy.context.view_layer.objects.active = objects[0]
    bpy.ops.export_scene.gltf(filepath=path, export_format="GLB", use_selection=True)
    bpy.ops.object.select_all(action="DESELECT")


def world_bounds(objects):
    low = [float("inf")] * 3
    high = [float("-inf")] * 3
    for obj in objects:
        for corner in obj.bound_box:
            p = obj.matrix_world @ Vector(corner)
            for i in range(3):
                low[i] = min(low[i], p[i])
                high[i] = max(high[i], p[i])
    return low, high


# ---------------------------------------------------------------------------
# 主流程
# ---------------------------------------------------------------------------

def main():
    outdir = outdir_from_argv()
    os.makedirs(outdir, exist_ok=True)
    bpy.context.preferences.filepaths.save_version = 0
    clear_scene()
    build_materials()
    build_prototypes()
    lib_col, labels_col = build_library_layout()
    sample_col, sample_instances = build_sample()
    cams = setup_stage()
    bpy.context.view_layer.update()

    engine, renders = render_views(outdir, cams, lib_col, labels_col, sample_col)

    # 匯出兩份 GLB：模組庫與樣品組裝
    lib_objects = [o for o in lib_col.objects if o.type == "MESH"]
    sample_objects = [o for o in sample_col.objects if o.type == "MESH"]
    library_glb = os.path.join(outdir, NAME + "-library.glb")
    sample_glb = os.path.join(outdir, NAME + "-sample.glb")
    set_visibility(lib_col, labels_col, sample_col, True)
    export_selection(lib_objects, library_glb)
    set_visibility(lib_col, labels_col, sample_col, False)
    export_selection(sample_objects, sample_glb)

    # 最終狀態：開啟 .blend 時看到樣品組裝
    set_visibility(lib_col, labels_col, sample_col, False)
    bpy.context.scene.camera = cams["sample-iso"]
    blend = os.path.join(outdir, NAME + ".blend")
    bpy.ops.wm.save_as_mainfile(filepath=blend, compress=True)

    model_objects = [o for o in bpy.context.scene.objects
                     if o.type == "MESH" and not o.name.startswith("STAGE_")]
    low, high = world_bounds(model_objects)

    manifest = {
        "name": NAME,
        "generator": "bpy only / headless / no external 3D API",
        "blender_version": bpy.app.version_string,
        "render_engine": engine,
        "units": "meter",
        "disclaimer": "視覺化／模擬用，非建築師簽證圖，不可施工。",
        "module_count": len(CATALOG),
        "modules": [
            {
                "key": key,
                "category": CATALOG[key]["category"],
                "label": CATALOG[key]["label"],
                "size_m": CATALOG[key]["size_m"],
                "prototype_vertices": sum(len(o.data.vertices) for o in PROTOS[key]),
                "prototype_polygons": sum(len(o.data.polygons) for o in PROTOS[key]),
            }
            for key in sorted(CATALOG)
        ],
        "library_instances": len(lib_objects),
        "sample_instances": len(sample_objects),
        "shared_mesh_datablocks": len({o.data.name for o in model_objects}),
        "total_vertices": sum(len(o.data.vertices) for o in model_objects),
        "total_polygons": sum(len(o.data.polygons) for o in model_objects),
        "world_bbox_min": low,
        "world_bbox_max": high,
        "views": ["renders/" + os.path.basename(p) for p in renders],
        "files": [
            {"name": rel, "bytes": os.path.getsize(p), "sha256": sha256(p)}
            for p, rel in (
                [(blend, os.path.basename(blend)),
                 (library_glb, os.path.basename(library_glb)),
                 (sample_glb, os.path.basename(sample_glb))]
                + [(p, "renders/" + os.path.basename(p)) for p in renders]
            )
        ],
    }
    mp = os.path.join(outdir, NAME + ".manifest.json")
    with open(mp, "w", encoding="utf-8") as fh:
        json.dump(manifest, fh, indent=2, ensure_ascii=False)

    print("MANIFEST %s" % mp)
    print("STATS modules=%d library_instances=%d sample_instances=%d "
          "vertices=%d polygons=%d shared_meshes=%d engine=%s" %
          (manifest["module_count"], manifest["library_instances"],
           manifest["sample_instances"], manifest["total_vertices"],
           manifest["total_polygons"], manifest["shared_mesh_datablocks"], engine))
    return 0


if __name__ == "__main__":
    sys.exit(main())
