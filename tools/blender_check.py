#!/usr/bin/env python3
"""Checks the "Export to Blender" scripts in a real Blender (the bpy module). NOT part of vitest: run it by hand.

    python3 -m venv bpyenv && bpyenv/bin/pip install bpy          # Blender 5.x needs Python 3.11+, 4.2 LTS needs 3.11
    bpyenv/bin/python tools/blender_check.py --glb plant.glb --out /tmp/blender-check [--render] [--looks solid,glow]

For every look it generates the script with the CLI (node web/tools/xray.mjs run view.exportBlender), imports the GLB into an empty scene, runs the script
twice and asserts: no exception, XRAY_ materials / world / camera / compositor exist, the element match counts are what the GLB holds, and a second run
leaves exactly the same XRAY_ data (idempotent). One more case is a saved style: the glow script with listed GlobalIds, tints, hidden elements, a section
box and a camera patched in. With --render each look is rendered at 640x400 to <out>/blender-<look>.png.
Exit code 0: all passed.
"""
import argparse
import ast
import json
import os
import subprocess
import sys
import time
import warnings

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WEB = os.path.join(ROOT, "web")
LOOKS = {  # name -> preset the CLI exports
    "solid": "solid",
    "ghost": "coordination",
    "radiograph": "radiograph",
    "glow": "focus-glow",
    "cutaway": "peel-only",
    "mri": "mri-scan",
    "gltf": "coordination;target=gltf",  # made for the GLB side; the others use the CLI default (Bonsai) and test the script's own origin-shift fix
}
FAILS = []


def check(cond, msg):
    if not cond:
        FAILS.append(msg)
        print("  FAIL:", msg)
    return cond


def generate(preset, ifc, path):
    preset, *extra = preset.split(";")
    cmd = ["node", "tools/xray.mjs", "run", "view.exportBlender", "--param", "preset=" + preset]
    for e in extra:
        cmd += ["--param", e]
    cmd += ["--out", path, ifc]
    r = subprocess.run(cmd, cwd=WEB, capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError("generate %s failed: %s" % (preset, r.stderr[-400:]))


def xray_data(bpy):
    """Names of everything the scripts own, for the idempotence comparison."""
    out = {}
    for attr in ("materials", "node_groups", "collections", "worlds", "cameras", "lights"):
        out[attr] = sorted(i.name for i in getattr(bpy.data, attr) if i.name.startswith("XRAY_"))
    out["objects"] = sorted(o.name for o in bpy.data.objects if o.name.startswith("XRAY_"))
    return out


def fresh(bpy, glb):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=glb)


def run_script(path):
    g = {"__name__": "__main__"}
    with open(path, encoding="utf-8") as f:
        exec(compile(f.read(), path, "exec"), g)
    return g


def patch_saved_style(src, glb_objects):
    """The saved-style case: take a script and put GlobalIds, tints, a hidden element, a section box and a camera into its dicts."""
    tree = ast.parse(src)
    lines = src.split("\n")
    spans = {}
    for n in tree.body:
        if isinstance(n, ast.Assign) and isinstance(n.targets[0], ast.Name) and n.targets[0].id in ("STYLE", "ELEMENTS", "SCENE"):
            spans[n.targets[0].id] = (n, ast.literal_eval(n.value))
    style, elements, scene = spans["STYLE"][1], spans["ELEMENTS"][1], spans["SCENE"][1]
    gids = sorted(o.name for o in glb_objects if len(o.name) == 22)
    check(len(gids) > 60, "the GLB has GlobalId-named objects")
    elements["role_ids"] = {"focus": gids[:20], "context": gids[20:40], "other": []}
    elements["hidden_ids"] = gids[40:44]
    elements["tints"] = {g: [0.9, 0.15, 0.15] for g in gids[44:50]}
    elements["tints"]["NOT-A-GLOBALID-IN-THIS-SCENE"] = [0, 1, 0]
    style["clip"]["planes"] = [{"point": [0, 0, 6], "normal": [0, 0, -1]}, {"point": [-8, 0, 0], "normal": [1, 0, 0]}]
    scene["camera"] = {"location": [110, -110, 70], "target": [0, 0, -25], "fov_y_deg": 40, "aspect": 1.6, "ortho_height": None}
    out = src
    for name in ("STYLE", "ELEMENTS", "SCENE"):  # replace from the bottom up so line numbers stay right
        pass
    order = sorted(spans.items(), key=lambda kv: -kv[1][0].lineno)
    new_lines = list(lines)
    vals = {"STYLE": style, "ELEMENTS": elements, "SCENE": scene}
    for name, (node, _) in order:
        new_lines[node.lineno - 1:node.end_lineno] = ["%s = %s" % (name, json.dumps(vals[name], indent=2).replace("null", "None").replace("true", "True").replace("false", "False"))]
    return "\n".join(new_lines)


def framing(bpy, sc):
    """Project the 8 corners of every visible mesh object's world bounding box through the scene camera: (centre x, centre y, width, height) in 0..1 image units."""
    from bpy_extras.object_utils import world_to_camera_view  # noqa: PLC0415
    from mathutils import Vector  # noqa: PLC0415

    bpy.context.view_layer.update()  # the camera's matrix is stale until the depsgraph runs
    xs, ys = [], []
    for o in bpy.data.objects:
        if o.type != "MESH" or o.hide_render:
            continue
        for c in o.bound_box:
            p = world_to_camera_view(sc, sc.camera, o.matrix_world @ Vector(c))
            xs.append(p.x)
            ys.append(p.y)
    return (min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2, max(xs) - min(xs), max(ys) - min(ys)


def check_pixels(bpy, png, label, box):
    """The lines must not black the model out: on light looks the share of near-black pixels in the model region stays small, on dark looks the model
    region is brighter than the background."""
    import numpy as np  # noqa: PLC0415 (ships with bpy)

    img = bpy.data.images.load(png)
    w, h = img.size
    px = np.array(img.pixels[:], dtype=np.float32).reshape(h, w, 4)
    bpy.data.images.remove(img)
    lum = 0.2126 * px[..., 0] + 0.7152 * px[..., 1] + 0.0722 * px[..., 2]
    cx, cy, bw, bh = box
    x0, x1 = max(0, int((cx - bw / 2) * w)), min(w, int((cx + bw / 2) * w))
    y0, y1 = max(0, int((cy - bh / 2) * h)), min(h, int((cy + bh / 2) * h))  # image rows run bottom to top, like the camera view
    region = lum[y0:y1, x0:x1]
    bg = float(np.mean([lum[:12, :12].mean(), lum[:12, -12:].mean()]))
    dark = float((region < 30 / 255.0).mean())
    mean = float(region.mean())
    print("  pixels: background %.3f, model region mean %.3f, near-black share %.1f %%" % (bg, mean, dark * 100))
    if bg > 0.5:
        check(dark < 0.15, "%s: near-black pixels in the model region %.1f %% (limit 15 %%): the lines are too heavy" % (label, dark * 100))
    else:
        check(mean > bg + 0.03, "%s: the model region (mean %.3f) is brighter than the background (%.3f)" % (label, mean, bg))


def check_script(bpy, glb, label, script, out_dir, render, expect):
    print("== %s" % label)
    fresh(bpy, glb)
    n_objects = sum(1 for o in bpy.data.objects if o.type == "MESH")
    t = time.time()
    try:
        g1 = run_script(script)
    except Exception as e:  # noqa: BLE001
        check(False, "%s: first run raised %r" % (label, e))
        return
    first = xray_data(bpy)
    stats = g1.get("RUN_STATS", {})
    sc = bpy.context.scene
    check(first["materials"], "%s: XRAY_ materials exist" % label)
    check(sc.world is not None and sc.world.name.startswith("XRAY_"), "%s: world is XRAY_" % label)
    check(sc.camera is not None and sc.camera.name.startswith("XRAY_"), "%s: scene camera is XRAY_" % label)
    five = bpy.app.version[0] >= 5
    has_comp = (getattr(sc, "compositing_node_group", None) is not None) if five else (sc.use_nodes and sc.node_tree is not None and any(n.name.startswith("XRAY_") for n in sc.node_tree.nodes))
    if expect.get("compositor", True):
        check(has_comp, "%s: compositor is set up" % label)
    check(stats.get("elements") == n_objects, "%s: matched %s of %s mesh objects" % (label, stats.get("elements"), n_objects))
    check(sum(stats.get("by_role", {}).values()) == n_objects, "%s: every object has a role" % label)
    if expect.get("clip"):
        check(any(n.startswith("XRAY_Clip") for n in first["node_groups"]), "%s: clip node group exists" % label)
    if "listed_unmatched" in expect:
        check(stats.get("listed_unmatched") == expect["listed_unmatched"], "%s: unmatched listed ids = %s (want %s)" % (label, stats.get("listed_unmatched"), expect["listed_unmatched"]))
    if "hidden" in expect:
        check(stats.get("hidden") == expect["hidden"], "%s: hidden = %s (want %s)" % (label, stats.get("hidden"), expect["hidden"]))
    if expect.get("framing", True):
        cx, cy, w, h = framing(bpy, sc)
        print("  framing: centre (%.2f, %.2f), size %.2f x %.2f of the frame" % (cx, cy, w, h))
        check(abs(cx - 0.5) <= 0.1 and abs(cy - 0.5) <= 0.1, "%s: the model is centred in the frame (centre %.2f, %.2f)" % (label, cx, cy))
        check(max(w, h) >= 0.6, "%s: the model fills at least 60%% of the width or height (%.2f x %.2f)" % (label, w, h))
    try:
        g2 = run_script(script)
    except Exception as e:  # noqa: BLE001
        check(False, "%s: second run raised %r" % (label, e))
        return
    second = xray_data(bpy)
    check(first == second, "%s: second run leaves the same XRAY_ data (%s)" % (label, {k: (len(first[k]), len(second[k])) for k in first if first[k] != second[k]}))
    check(not any(n.endswith(".001") for k in second for n in second[k]), "%s: no duplicate .001 names after a second run" % label)
    check(g2.get("RUN_STATS", {}).get("elements") == n_objects, "%s: matched all objects again" % label)
    print("  ran twice in %.1fs; stats %s" % (time.time() - t, json.dumps({k: stats[k] for k in ("elements", "by_role", "materials", "hidden", "resolved_by") if k in stats})))
    if render:
        sc.render.resolution_percentage = max(1, int(round(100 * 640 / sc.render.resolution_x)))  # 640 wide; lines scale with the percentage like the picture
        for attr, v in (("samples", 16), ("taa_render_samples", 16)):
            for obj in (sc.eevee, sc.cycles):
                if hasattr(obj, attr):
                    setattr(obj, attr, v)
        png = os.path.join(out_dir, "blender-%s.png" % label)
        sc.render.filepath = png
        t = time.time()
        try:
            bpy.ops.render.render(write_still=True)
        except Exception as e:  # noqa: BLE001
            check(False, "%s: render raised %r" % (label, e))
            return
        check(os.path.exists(png) and os.path.getsize(png) > 2000, "%s: rendered %s" % (label, png))
        if os.path.exists(png) and expect.get("framing", True):
            check_pixels(bpy, png, label, framing(bpy, sc))
        print("  rendered %s in %.0fs" % (png, time.time() - t))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--glb", required=True, help="the GLB of the model (tools/ifc2glb.py)")
    ap.add_argument("--ifc", default=os.path.join(ROOT, "models", "Process-Plant.ifc"), help="the IFC the CLI exports from")
    ap.add_argument("--out", required=True, help="folder for the scripts and the renders")
    ap.add_argument("--render", action="store_true", help="render 640x400 stills (about a minute each on the plant)")
    ap.add_argument("--looks", default=",".join(list(LOOKS) + ["saved"]), help="comma list of: " + ", ".join(list(LOOKS) + ["saved"]))
    a = ap.parse_args()
    looks = [x for x in a.looks.split(",") if x]
    if len(looks) > 1:
        # one process per look: a headless EEVEE that renders, then loads another scene, can crash (seen on Blender 5.3 with software Vulkan)
        bad = []
        for look in looks:
            cmd = [sys.executable, os.path.abspath(__file__), "--glb", a.glb, "--ifc", a.ifc, "--out", a.out, "--looks", look] + (["--render"] if a.render else [])
            rc = subprocess.run(cmd).returncode
            print("-- %s: exit %d" % (look, rc))
            if rc:
                bad.append(look)
        print("\nlooks failed: %s" % (", ".join(bad) or "none"))
        sys.exit(1 if bad else 0)
    import bpy  # noqa: PLC0415
    warnings.filterwarnings("ignore", category=DeprecationWarning)

    os.makedirs(a.out, exist_ok=True)
    print("Blender", bpy.app.version_string)
    for look in looks:
        path = os.path.join(a.out, "%s.py" % look)
        if look == "saved":
            base = os.path.join(a.out, "glow.py")
            if not os.path.exists(base):
                generate(LOOKS["glow"], a.ifc, base)
            fresh(bpy, a.glb)
            src = patch_saved_style(open(base, encoding="utf-8").read(), [o for o in bpy.data.objects if o.type == "MESH"])
            open(path, "w", encoding="utf-8").write(src)
            check_script(bpy, a.glb, look, path, a.out, a.render, {"clip": True, "listed_unmatched": 1, "hidden": 4})
        else:
            generate(LOOKS[look], a.ifc, path)
            check_script(bpy, a.glb, look, path, a.out, a.render, {"clip": look in ("cutaway", "mri"), "compositor": look not in ("solid", "ghost", "cutaway", "gltf")})  # no bloom or vignette in those styles
    print("\n%d failure(s)" % len(FAILS))
    for f in FAILS:
        print(" -", f)
    sys.stdout.flush()
    sys.stderr.flush()
    os._exit(1 if FAILS else 0)  # the bpy module can crash while Python shuts down (seen on 4.2); the checks are done


if __name__ == "__main__":
    main()
