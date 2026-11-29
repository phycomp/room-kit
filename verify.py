#!/usr/bin/env python3
"""驗證模組化家庭空間套件的交付完整性。Stdlib + Blender CLI + Pillow。

用法：python3 verify.py OUTDIR
"""

import hashlib
import itertools
import json
import os
import struct
import subprocess
import sys

BLENDER = os.environ.get("BLENDER_BIN", "/usr/sbin/blender")


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def check_glb(path):
    with open(path, "rb") as fh:
        head = fh.read(20)
    if len(head) < 20:
        raise AssertionError("GLB too short: " + path)
    magic, version, length = struct.unpack("<4sII", head[:12])
    if magic != b"glTF" or version != 2:
        raise AssertionError("bad GLB magic/version: %r %s" % (magic, version))
    if length != os.path.getsize(path):
        raise AssertionError("GLB length mismatch: " + path)
    chunk_len, chunk_type = struct.unpack("<I4s", head[12:20])
    if chunk_type != b"JSON":
        raise AssertionError("first GLB chunk is not JSON: " + path)
    with open(path, "rb") as fh:
        fh.seek(20)
        doc = json.loads(fh.read(chunk_len).decode("utf-8").rstrip("\0 "))
    if not doc.get("meshes") or not doc.get("buffers"):
        raise AssertionError("GLB has no meshes/buffers: " + path)
    return len(doc["meshes"])


def blender_expr(code, blend=None):
    cmd = [BLENDER, "-b"]
    if blend:
        cmd.append(blend)
    cmd += ["--python-expr", code]
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=240)
    if proc.returncode != 0:
        raise AssertionError("blender failed: %s" % proc.stderr[-1200:])
    return proc.stdout


def find_value(text, key):
    for line in text.splitlines():
        if line.startswith(key):
            return line[len(key):].strip()
    raise AssertionError("missing %s in blender output" % key)


def check_pngs(paths):
    from PIL import Image, ImageChops, ImageStat

    report = {}
    for path in paths:
        img = Image.open(path).convert("RGB")
        stat = ImageStat.Stat(img)
        ext = img.getextrema()
        rng = max(hi - lo for lo, hi in ext)
        if rng < 8:
            raise AssertionError("flat PNG: %s (range=%s)" % (path, rng))
        colors = len(img.getcolors(maxcolors=10 ** 7) or [])
        if colors < 32:
            raise AssertionError("too few colours: %s (%d)" % (path, colors))
        report[os.path.basename(path)] = {
            "size": list(img.size),
            "channel_range": [hi - lo for lo, hi in ext],
            "mean": [round(v, 2) for v in stat.mean],
            "unique_colours": colors,
        }

    diffs = {}
    for a, b in itertools.combinations(paths, 2):
        ia = Image.open(a).convert("RGB")
        ib = Image.open(b).convert("RGB")
        if ia.size != ib.size:
            raise AssertionError("size mismatch: %s vs %s" % (a, b))
        diff = ImageChops.difference(ia, ib)
        if diff.getbbox() is None:
            raise AssertionError("identical views: %s vs %s" % (a, b))
        mean = sum(ImageStat.Stat(diff).mean) / 3.0
        if mean < 1.0:
            raise AssertionError("views nearly identical: %s vs %s (%.3f)" % (a, b, mean))
        diffs["%s|%s" % (os.path.basename(a), os.path.basename(b))] = round(mean, 3)
    return report, diffs


def main():
    outdir = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else ".")
    mp = os.path.join(outdir, "modular-home-kit.manifest.json")
    with open(mp, encoding="utf-8") as fh:
        manifest = json.load(fh)

    assert manifest["total_vertices"] > 0, "manifest reports zero vertices"
    assert manifest["total_polygons"] > 0, "manifest reports zero polygons"
    assert manifest["module_count"] >= 10, "too few modules"
    assert manifest["shared_mesh_datablocks"] < (
        manifest["library_instances"] + manifest["sample_instances"]
    ), "instances do not share mesh data"
    lo, hi = manifest["world_bbox_min"], manifest["world_bbox_max"]
    assert any(hi[i] - lo[i] > 0.5 for i in range(3)), "degenerate bounding box"

    paths = {}
    for entry in manifest["files"]:
        path = os.path.join(outdir, entry["name"])
        assert os.path.isfile(path) and os.path.getsize(path) > 0, path
        assert os.path.getsize(path) == entry["bytes"], "byte mismatch: " + path
        assert sha256(path) == entry["sha256"], "sha256 mismatch: " + path
        paths[entry["name"]] = path

    glbs = [n for n in paths if n.endswith(".glb")]
    assert len(glbs) >= 2, "expected library and sample GLB"
    glb_meshes = {}
    for name in glbs:
        glb_meshes[name] = check_glb(paths[name])

    blend_out = blender_expr(
        "import bpy;print('VERIFY_BLEND_SUM',"
        "sum(len(o.data.vertices) for o in bpy.data.objects "
        "if o.type=='MESH' and not o.name.startswith('STAGE_')))",
        paths["modular-home-kit.blend"])
    blend_sum = int(find_value(blend_out, "VERIFY_BLEND_SUM "))
    assert blend_sum >= manifest["total_vertices"], "reloaded .blend lost vertices"

    glb_vertices = {}
    for name in glbs:
        out = blender_expr(
            "import bpy;bpy.ops.object.select_all(action='SELECT');"
            "bpy.ops.object.delete(use_global=False);"
            "bpy.ops.import_scene.gltf(filepath=%r);"
            "print('VERIFY_GLB_SUM',"
            "sum(len(o.data.vertices) for o in bpy.data.objects if o.type=='MESH'))"
            % paths[name])
        glb_vertices[name] = int(find_value(out, "VERIFY_GLB_SUM "))
        assert glb_vertices[name] > 0, "re-imported GLB has zero vertices: " + name

    pngs = [paths[n] for n in manifest["views"] if n in paths]
    assert len(pngs) >= 3, "expected at least 3 views"
    png_report, diffs = check_pngs(pngs)

    result = {
        "verdict": "PASS",
        "manifest": mp,
        "modules": manifest["module_count"],
        "library_instances": manifest["library_instances"],
        "sample_instances": manifest["sample_instances"],
        "shared_mesh_datablocks": manifest["shared_mesh_datablocks"],
        "total_vertices": manifest["total_vertices"],
        "total_polygons": manifest["total_polygons"],
        "reloaded_blend_vertices": blend_sum,
        "glb_meshes": glb_meshes,
        "glb_reimport_vertices": glb_vertices,
        "renders": png_report,
        "view_differences": diffs,
    }
    out = os.path.join(outdir, "modular-home-verify-report.json")
    with open(out, "w", encoding="utf-8") as fh:
        json.dump(result, fh, indent=2, ensure_ascii=False)
    print("VERIFY_OK modules=%d lib=%d sample=%d shared=%d vertices=%d "
          "reloaded=%d glbs=%s views=%d" %
          (result["modules"], result["library_instances"], result["sample_instances"],
           result["shared_mesh_datablocks"], result["total_vertices"],
           result["reloaded_blend_vertices"],
           {k: v for k, v in glb_vertices.items()}, len(pngs)))
    print("VERIFY_REPORT " + out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
