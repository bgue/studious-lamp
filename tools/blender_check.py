#!/usr/bin/env python3
"""Checks the "Export to Blender" scripts in a real Blender (the bpy module). NOT part of vitest: run it by hand.

    python3 -m venv bpyenv && bpyenv/bin/pip install bpy          # Blender 5.x needs Python 3.11+, 4.2 LTS needs 3.11
    bpyenv/bin/python tools/blender_check.py --glb plant.glb --out /tmp/blender-check [--render] [--looks solid,glow]

For every look it generates the script with the CLI (node web/tools/xray.mjs run view.exportBlender), imports the GLB into an empty scene, runs the script
twice and asserts: no exception, XRAY_ materials / world / camera / compositor exist, the element match counts are what the GLB holds, and a second run
leaves exactly the same XRAY_ data (idempotent). One more case is a saved style: the glow script with listed GlobalIds, tints, hidden elements, a section
box and a camera patched in. With --render each look is rendered at 640x400 to <out>/blender-<look>.png.

Four more cases test what "export what you see" promises (they need the case the viewer smoke writes: BLENDER_OCC_OUT=<dir> SMOKE_PORT=.. node web/bench/smoke-blender-export.mjs,
pass that folder as --occluder):
  colours   two pipes of different services keep the viewer colour on obj.color (Object Info) and their rendered pixels have that hue (solid look);
  occluder  the plant seen from the viewer's camera with the fire-water pipes behind the pump house wall: the exported opacities equal the viewer's, the wall is
            ghosted, a clear wall is not; "recompute" ghosts the same elements (Jaccard) with close opacities; focus in front shows the focus colour through the wall;
  glass     an element with two material slots (frame and glass) keeps the glass transparent and the frame opaque.
Exit code 0: all passed.
"""
import argparse
import ast
import json
import math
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
EXTRA = ("colours", "occluder", "glass")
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
    for attr in ("materials", "node_groups", "collections", "worlds", "cameras", "lights", "scenes"):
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
    elements["look"] = None  # the saved-style case is the older path: role_ids, hidden_ids and tints
    elements["role_ids"] = {"focus": gids[:20], "context": gids[20:40], "other": []}
    elements["hidden_ids"] = gids[40:44]
    elements["tints"] = {g: [0.9, 0.15, 0.15] for g in gids[44:50]}
    elements["tints"]["NOT-A-GLOBALID-IN-THIS-SCENE"] = [0, 1, 0]
    style["clip"]["planes"] = [{"point": [0, 0, 6], "normal": [0, 0, -1]}, {"point": [-8, 0, 0], "normal": [1, 0, 0]}]
    mb = scene["model_bounds"]
    mid = [(mb[i] + mb[i + 3]) / 2 for i in range(3)]
    scene["camera"] = {"location": [mid[0] + 110, mid[1] - 110, mid[2] + 95], "target": [mid[0], mid[1], mid[2] - 12], "fov_y_deg": 40, "aspect": 1.6, "ortho_height": None}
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


# ---------------------------------------------------------------------------------------------------------------- the "what you see" cases
def gid_objects(bpy):
    return {o.name: o for o in bpy.data.objects if o.type == "MESH" and len(o.name) == 22}


def set_percentage(sc, width=640):
    sc.render.resolution_percentage = max(1, int(round(100 * width / sc.render.resolution_x)))
    for attr, v in (("samples", 16), ("taa_render_samples", 16)):
        for obj in (sc.eevee, sc.cycles):
            if hasattr(obj, attr):
                setattr(obj, attr, v)


def render_to(bpy, sc, png):
    sc.render.filepath = png
    bpy.ops.render.render(write_still=True)
    return os.path.exists(png) and os.path.getsize(png) > 2000


def load_px(bpy, png):
    """The picture as it is stored (sRGB numbers), rows bottom to top like the camera view."""
    import numpy as np  # noqa: PLC0415

    img = bpy.data.images.load(png)
    img.colorspace_settings.name = "Non-Color"
    w, h = img.size
    px = np.array(img.pixels[:], dtype=np.float32).reshape(h, w, 4)
    bpy.data.images.remove(img)
    return px


def project(bpy, sc, obj):
    from bpy_extras.object_utils import world_to_camera_view  # noqa: PLC0415
    from mathutils import Vector  # noqa: PLC0415

    bpy.context.view_layer.update()
    pts = [obj.matrix_world @ Vector(c) for c in obj.bound_box]
    centre = sum(pts, Vector()) / len(pts)
    p = world_to_camera_view(sc, sc.camera, centre)
    return p.x, p.y, centre


def pixel_at(px, ux, uy, r=1):
    import numpy as np  # noqa: PLC0415

    h, w = px.shape[:2]
    x, y = int(ux * w), int(uy * h)
    blk = px[max(0, y - r):y + r + 1, max(0, x - r):x + r + 1, :3]
    return [float(v) for v in np.median(blk.reshape(-1, 3), axis=0)]


def hue_of(c):
    import colorsys  # noqa: PLC0415

    return colorsys.rgb_to_hsv(*c)[0]


def hue_diff(a, b):
    d = abs(a - b) % 1.0
    return min(d, 1.0 - d)


def visible_from(sc, dg, cam_pos, target_obj, centre):
    """True when the first thing a ray from the camera position toward the centre hits is the object itself."""
    d = (centre - cam_pos)
    dist = d.length
    d.normalize()
    hit, _loc, _n, _i, obj, _m = sc.ray_cast(dg, cam_pos, d, distance=dist * 1.5)
    return bool(hit and getattr(obj, "original", obj).name == target_obj.name)


def aim_camera(bpy, sc, centre, target_obj, dist=4.0):
    """Put the scene camera `dist` metres from the centre, where the object can be seen (first of a ring of directions)."""
    from mathutils import Vector  # noqa: PLC0415

    bpy.context.view_layer.update()
    dg = bpy.context.evaluated_depsgraph_get()
    for up in (0.8, 1.6, 0.3):
        for k in range(12):
            ang = k * math.pi / 6
            pos = centre + Vector((math.cos(ang) * dist, math.sin(ang) * dist, up * dist))
            if visible_from(sc, dg, pos, target_obj, centre):
                cam = sc.camera
                cam.location = pos
                cam.rotation_euler = (centre - pos).to_track_quat("-Z", "Y").to_euler()
                cam.data.clip_start = 0.05
                bpy.context.view_layer.update()
                return True
    return False


def case_colours(bpy, glb, out_dir, ifc, occ_dir, render):
    print("== colours")
    case = json.load(open(os.path.join(occ_dir, "occluder-case.json")))
    path = os.path.join(out_dir, "colours.py")
    generate("solid;target=gltf", ifc, path)
    fresh(bpy, glb)
    g = run_script(path)
    sc = bpy.context.scene
    objs = gid_objects(bpy)
    worst = 0.0
    for name, p in case["pipes"].items():
        o = objs.get(p["gid"])
        if not check(o is not None, "colours: the %s pipe %s is in the scene" % (name, p["gid"])):
            continue
        col = [float(v) for v in o.color[:3]]
        err = max(abs(a - b) for a, b in zip(col, p["color"]))
        worst = max(worst, err)
        check(err <= 1e-3, "colours: %s pipe obj.color %s equals the viewer colour %s (error %.5f)" % (name, [round(v, 4) for v in col], p["color"], err))
        check(abs(o.color[3] - 1.0) < 1e-6, "colours: %s pipe is opaque on the solid look (alpha %.3f)" % (name, o.color[3]))
        mats = [s.material for s in o.material_slots]
        has_oi = bool(mats) and mats[0] is not None and any(n.bl_idname == "ShaderNodeObjectInfo" for n in mats[0].node_tree.nodes)
        check(has_oi, "colours: %s pipe's material reads its colour through an Object Info node" % name)
    used = {s.material.name for o in objs.values() for s in o.material_slots if s.material}
    check(len(used) <= 3, "colours: one material per shader serves all %d objects (%d materials: %s)" % (len(objs), len(used), sorted(used)))
    print("  colour error (obj.color against the viewer, both pipes): %.5f; materials in use: %s" % (worst, sorted(used)))
    if not render:
        return
    set_percentage(sc, 480)
    for name, p in case["pipes"].items():
        o = objs[p["gid"]]
        _x, _y, centre = project(bpy, sc, o)
        if not check(aim_camera(bpy, sc, centre, o), "colours: a view of the %s pipe was found" % name):
            continue
        png = os.path.join(out_dir, "blender-colour-%s.png" % name)
        if not check(render_to(bpy, sc, png), "colours: rendered %s" % png):
            continue
        ux, uy, _c = project(bpy, sc, o)
        pix = pixel_at(load_px(bpy, png), ux, uy)
        dh = hue_diff(hue_of(pix), hue_of(p["color"]))
        print("  %s pipe: pixel %s, hue %.3f against %.3f (difference %.3f)" % (name, [round(v, 3) for v in pix], hue_of(pix), hue_of(p["color"]), dh))
        check(dh <= 0.05, "colours: the rendered %s pipe has the hue of its colour (hue difference %.3f, limit 0.05)" % (name, dh))


def lum_of(px):
    return 0.2126 * px[..., 0] + 0.7152 * px[..., 1] + 0.0722 * px[..., 2]


def resize_nearest(a, h, w):
    """Nearest-neighbour resample of an (H, W, ...) array to (h, w, ...): the viewer canvas and the Blender still show the same frustum at different sizes."""
    import numpy as np  # noqa: PLC0415

    ys = np.minimum((np.arange(h) * a.shape[0] / h).astype(int), a.shape[0] - 1)
    xs = np.minimum((np.arange(w) * a.shape[1] / w).astype(int), a.shape[1] - 1)
    return a[ys][:, xs]


def focus_region(viewer_front, h, w):
    """The pixels the focus covers: saturated red or orange in the viewer's own picture with the focus in front (nothing else on the plant is that colour
    in this view), resampled to the Blender still. Rows bottom to top, like load_px."""
    r, g, b = viewer_front[..., 0], viewer_front[..., 1], viewer_front[..., 2]
    m = (r > 1.5 * g) & (r > 1.5 * b) & (r > 0.25)
    vh, vw = m.shape
    m[: int(vh * 0.04), :] = False  # the page's own bars around the canvas
    m[int(vh * 0.97):, :] = False
    m[:, : int(vw * 0.07)] = False
    m[: int(vh * 0.30), int(vw * 0.62):] = False
    m[int(vh * 0.70):, int(vw * 0.67):] = False  # the view-cube widgets
    return resize_nearest(m, h, w)


def np_flip(a):
    return a[::-1]


def alphas_of(objs):
    return {gid: float(o.color[3]) for gid, o in objs.items()}


def patched(src, old, new):
    assert old in src, old
    return src.replace(old, new, 1)


def case_occluder(bpy, glb, out_dir, occ_dir, render):
    print("== occluder")
    case = json.load(open(os.path.join(occ_dir, "occluder-case.json")))
    base = open(os.path.join(occ_dir, case["script"]), encoding="utf-8").read()
    viewer = case["alphas"]
    results = {}

    def run(label, src, do_render=False):
        path = os.path.join(out_dir, "occluder-%s.py" % label)
        open(path, "w", encoding="utf-8").write(src)
        fresh(bpy, glb)
        t = time.time()
        g = run_script(path)
        sc = bpy.context.scene
        objs = gid_objects(bpy)
        print("  %s: ran in %.1fs, stats %s" % (label, time.time() - t, json.dumps({k: g["RUN_STATS"].get(k) for k in ("occluders", "recomputed", "rays", "samples", "ghosted", "by_role", "focus_front", "materials")})))
        return g, sc, objs

    # 1. exported: the opacities are the viewer's
    g, sc, objs = run("exported", base)
    al = alphas_of(objs)
    diffs = [abs(al[k] - v) for k, v in viewer.items() if k in al]
    check(len(diffs) >= 0.99 * len(viewer), "occluder: %d of %d viewer elements found in Blender" % (len(diffs), len(viewer)))
    worst = max(diffs) if diffs else 1.0
    wall_err = abs(al[case["blocker"]] - case["blockerAlpha"])
    print("  exported: blocker opacity %.3f (viewer %.3f, error %.3f); clear context %.3f; worst error over %d elements %.4f" % (al[case["blocker"]], case["blockerAlpha"], wall_err, al[case["clearContext"]], len(diffs), worst))
    check(wall_err <= 0.05, "occluder: the blocking wall's opacity %.3f is the viewer's %.3f within 0.05" % (al[case["blocker"]], case["blockerAlpha"]))
    check(al[case["clearContext"]] >= 0.95, "occluder: a context element that does not block stays opaque (%.3f)" % al[case["clearContext"]])
    check(worst <= 0.011, "occluder: every exported opacity is the viewer's within 0.01 (worst %.4f)" % worst)
    check(all(objs[k].hide_render for k in case["hidden"] if k in objs), "occluder: the viewer's hidden elements are hidden")
    wall = objs[case["blocker"]]
    wm = wall.material_slots[0].material
    ghost_links = [l for l in wm.node_tree.links if l.from_node.bl_idname == "ShaderNodeObjectInfo" and l.from_socket.name == "Alpha"]
    check(wm.name.startswith("XRAY_Ghost") and ghost_links, "occluder: the wall uses the ghost material, whose opacity comes from the Object Info alpha")
    check(not wall.visible_shadow, "occluder: a ghosted wall casts no shadow")
    check(g["RUN_STATS"].get("focus_front") is True and any(s.name == "XRAY_FocusScene" for s in bpy.data.scenes), "occluder: the focus in front scene exists")
    focus = objs[case["selGid"]]
    if render:
        set_percentage(sc, 640)
        png = os.path.join(out_dir, "blender-occluder.png")
        t = time.time()
        check(render_to(bpy, sc, png), "occluder: rendered %s" % png)
        print("  rendered in %.0fs" % (time.time() - t))
        fx, fy, _c = project(bpy, sc, focus)
        front = pixel_at(load_px(bpy, png), fx, fy, 1)
        results["front"] = front
    # 2. focus in front off
    off = patched(base, '"focus_front": True', '"focus_front": False')
    g2, sc2, objs2 = run("nofront", off)
    viewer_front = viewer_nofront = None
    if render:
        vf = os.path.join(occ_dir, "viewer-canvas-front.png")
        vn = os.path.join(occ_dir, "viewer-canvas-nofront.png")
        if os.path.exists(vf) and os.path.exists(vn):
            viewer_front, viewer_nofront = load_px(bpy, vf)[::-1, :, :3], load_px(bpy, vn)[::-1, :, :3]  # top to bottom
        set_percentage(sc2, 640)
        png2 = os.path.join(out_dir, "blender-occluder-nofront.png")
        check(render_to(bpy, sc2, png2), "occluder: rendered %s" % png2)
        fx, fy, _c = project(bpy, sc2, objs2[case["selGid"]])
        px_off = load_px(bpy, png2)
        nofront = pixel_at(px_off, fx, fy, 1)
        want = case["selColor"]
        sat = lambda c: (max(c) - min(c)) / (max(c) or 1)  # noqa: E731
        d_off = hue_diff(hue_of(nofront), hue_of(want))
        d_front0 = hue_diff(hue_of(results["front"]), hue_of(want))
        print("  focus pixel: with focus in front %s, without %s; colour of the focus %s; hue distance %.3f against %.3f; saturation %.2f against %.2f" % (
            [round(v, 3) for v in results["front"]], [round(v, 3) for v in nofront], want, d_front0, d_off, sat(results["front"]), sat(nofront)))
        check(sat(results["front"]) > 0.4 and sat(results["front"]) > sat(nofront) + 0.2, "occluder: with focus in front the focus pixel shows a saturated colour (%.2f) and not without (%.2f)" % (sat(results["front"]), sat(nofront)))
        if viewer_front is not None:
            # the selection highlight: the selected element's pixel in the viewer and in Blender have the same hue
            vh, vw = viewer_front.shape[:2]
            vpix = pixel_at(np_flip(viewer_front), fx, fy, 2)
            d_hl = hue_diff(hue_of(results["front"]), hue_of(vpix))
            print("  highlight: viewer pixel %s hue %.3f, Blender pixel %s hue %.3f (difference %.3f); the element's own colour has hue %.3f" % (
                [round(v, 3) for v in vpix], hue_of(vpix), [round(v, 3) for v in results["front"]], hue_of(results["front"]), d_hl, hue_of(want)))
            check(d_hl < 0.03, "occluder: the selected element has the viewer's highlighted hue in Blender (difference %.3f, limit 0.03)" % d_hl)
            check(hue_diff(hue_of(vpix), hue_of(want)) > 0.03 and d_hl < hue_diff(hue_of(results["front"]), hue_of(want)) + 1e-9, "occluder: the highlight moved the hue away from the element's own colour, in the viewer and in Blender")
            # ghost stacking with the focus not in front: the focus region is as bright as the viewer's
            h, w = px_off.shape[:2]
            mask = focus_region(viewer_front, h, w)
            lb = float(lum_of(px_off[::-1, :, :3])[mask].mean())
            lv = float(lum_of(resize_nearest(viewer_nofront, h, w))[mask].mean())
            lf = float(lum_of(resize_nearest(viewer_front, h, w))[mask].mean())
            print("  haze: mean luminance of the focus region (%d px): viewer without focus in front %.3f, Blender without %.3f (%+.0f%%); viewer with focus in front %.3f" % (
                int(mask.sum()), lv, lb, 100 * (lb - lv) / lv, lf))
            check(mask.sum() > 500 and abs(lb - lv) <= 0.15 * lv, "occluder: ghosts stacked over the focus (focus not in front) are as bright as the viewer's (%.3f against %.3f, limit 15%%)" % (lb, lv))
    # highlight off: no highlight material, the element keeps its colour
    offhl = patched(base, '"enabled": True, "color"', '"enabled": False, "color"') if '"enabled": True, "color"' in base else None
    if offhl:
        _g, _sc, _o = run("nohighlight", offhl)
        check(not any(m.name.endswith("_Sel") for m in bpy.data.materials if m.name.startswith("XRAY_")), "occluder: with the highlight off no highlight material is made")
    # 3. recompute
    rec = patched(base, '"occluders": "exported"', '"occluders": "recompute"')
    g3, sc3, objs3 = run("recompute", rec)
    al3 = alphas_of(objs3)
    ghosted_v = {k for k, v in viewer.items() if v < 0.95}
    ghosted_b = {k for k in viewer if k in al3 and al3[k] < 0.95}
    union = ghosted_v | ghosted_b
    jac = len(ghosted_v & ghosted_b) / max(1, len(union))
    d = sorted(abs(al3[k] - viewer[k]) for k in union if k in al3)
    med = d[len(d) // 2] if d else 0
    p95 = d[int(len(d) * 0.95)] if d else 0
    print("  recompute: ghosted viewer %d, Blender %d, Jaccard %.3f; opacity difference median %.3f, 95th percentile %.3f, max %.3f; blocker %.3f (viewer %.3f); clear context %.3f" % (
        len(ghosted_v), len(ghosted_b), jac, med, p95, max(d) if d else 0, al3[case["blocker"]], case["blockerAlpha"], al3[case["clearContext"]]))
    check(jac >= 0.8, "occluder: recompute ghosts the same set of elements (Jaccard %.3f, limit 0.8: the ghosted set is small once the tank is hidden and its edge is the 0.95 threshold)" % jac)
    check(abs(al3[case["blocker"]] - case["blockerAlpha"]) <= 0.1, "occluder: recompute gives the blocking wall %.3f (viewer %.3f) within 0.1" % (al3[case["blocker"]], case["blockerAlpha"]))
    check(p95 <= 0.1, "occluder: recomputed opacities are within 0.1 of the viewer's (95th percentile %.3f, median %.3f)" % (p95, med))
    check(al3[case["clearContext"]] >= 0.95, "occluder: recompute keeps the clear context element opaque (%.3f)" % al3[case["clearContext"]])


def two_slots(bpy, obj, tag):
    """Give an element a frame slot (opaque) and a glass slot (alpha 0.25) on the two halves of its faces."""
    frame = bpy.data.materials.new("test-frame-" + tag)
    frame.use_nodes = True
    frame.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (0.05, 0.05, 0.06, 1)
    glass = bpy.data.materials.new("test-glass-" + tag)
    glass.use_nodes = True
    glass.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (0.4, 0.7, 0.9, 1)
    glass.node_tree.nodes["Principled BSDF"].inputs["Alpha"].default_value = 0.25
    obj.data.materials.append(frame)
    obj.data.materials.append(glass)
    n = len(obj.data.polygons)
    for i, poly in enumerate(obj.data.polygons):
        poly.material_index = 0 if i < n // 2 else 1


def case_glass(bpy, glb, out_dir, ifc):
    print("== glass")
    for preset, cls in (("solid;target=gltf", "IfcWindow"), ("coordination;target=gltf", "IfcWall")):
        label = preset.split(";")[0]
        fresh(bpy, glb)
        objs = gid_objects(bpy)
        win = next((o for o in objs.values() if o.get("ifcClass") == cls), None)
        if not check(win is not None, "glass %s: the plant has an %s" % (label, cls)):
            continue
        two_slots(bpy, win, label)
        path = os.path.join(out_dir, "glass-%s.py" % label)
        generate(preset, ifc, path)
        run_script(path)
        g = run_script(path)  # twice: the originals must come back before the variants are made again
        mats = [s.material for s in win.material_slots]
        print("  %s (%s): slots %s, object alpha %.2f" % (label, cls, [m.name if m else None for m in mats], win.color[3]))
        check(len(mats) == 2 and all(m is not None and m.name.startswith("XRAY_") for m in mats), "glass %s: both slots hold variants of their own material" % label)
        check(g["RUN_STATS"].get("variants") == 2, "glass %s: two variants made (%s)" % (label, g["RUN_STATS"].get("variants")))
        check(not any(m.name.endswith(".001") for m in bpy.data.materials), "glass %s: no .001 duplicates after two runs" % label)

        def principled(m):
            return next(n for n in m.node_tree.nodes if n.bl_idname == "ShaderNodeBsdfPrincipled")

        a_frame, a_glass = principled(mats[0]).inputs["Alpha"], principled(mats[1]).inputs["Alpha"]
        blended = lambda m: (getattr(m, "surface_render_method", None) == "BLENDED") if hasattr(m, "surface_render_method") else (getattr(m, "blend_method", "") == "BLEND")  # noqa: E731
        if label == "solid":
            check(a_glass.default_value < 0.5 and not a_glass.is_linked, "glass solid: the glass keeps its transparency (alpha %.2f)" % a_glass.default_value)
            check(abs(a_frame.default_value - 1.0) < 1e-6 and not a_frame.is_linked, "glass solid: the frame is opaque (alpha %.2f)" % a_frame.default_value)
            check(blended(mats[1]) and not blended(mats[0]), "glass solid: the glass material is blended, the frame is not")
            check(mats[0].name != mats[1].name and "Solid" in mats[0].name, "glass solid: the role shader (solid) is applied on top of each")
            print("  glass alpha %.2f, frame alpha %.2f" % (a_glass.default_value, a_frame.default_value))
        else:
            mul = [n for n in mats[1].node_tree.nodes if n.bl_idname == "ShaderNodeMath" and n.operation == "MULTIPLY"]
            check(a_glass.is_linked and mats[1].name.startswith("XRAY_Ghost"), "glass ghost: the glass variant is a ghost shader whose alpha is the object alpha times the glass alpha")
            check(blended(mats[1]) and blended(mats[0]), "glass ghost: both variants are blended")
            check(bool(mul), "glass ghost: the glass opacity is multiplied by the object's ghost opacity")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--glb", required=True, help="the GLB of the model (tools/ifc2glb.py)")
    ap.add_argument("--ifc", default=os.path.join(ROOT, "models", "Process-Plant.ifc"), help="the IFC the CLI exports from")
    ap.add_argument("--out", required=True, help="folder for the scripts and the renders")
    ap.add_argument("--render", action="store_true", help="render 640x400 stills (about a minute each on the plant)")
    ap.add_argument("--looks", default=",".join(list(LOOKS) + ["saved"] + list(EXTRA)), help="comma list of: " + ", ".join(list(LOOKS) + ["saved"] + list(EXTRA)))
    ap.add_argument("--occluder", default=None, help="the folder the viewer smoke wrote (BLENDER_OCC_OUT): occluder.py, occluder-case.json, blender-occluder-viewer.png")
    a = ap.parse_args()
    looks = [x for x in a.looks.split(",") if x]
    if len(looks) > 1:
        # one process per look: a headless EEVEE that renders, then loads another scene, can crash (seen on Blender 5.3 with software Vulkan)
        bad = []
        for look in looks:
            cmd = [sys.executable, os.path.abspath(__file__), "--glb", a.glb, "--ifc", a.ifc, "--out", a.out, "--looks", look] + (["--occluder", a.occluder] if a.occluder else []) + (["--render"] if a.render else [])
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
        elif look in EXTRA:
            if look == "glass":
                case_glass(bpy, a.glb, a.out, a.ifc)
            else:
                occ = a.occluder
                if not occ or not os.path.exists(os.path.join(occ, "occluder-case.json")):
                    check(False, "%s: needs --occluder <folder written by the viewer smoke (BLENDER_OCC_OUT)>" % look)
                elif look == "colours":
                    case_colours(bpy, a.glb, a.out, a.ifc, occ, a.render)
                else:
                    case_occluder(bpy, a.glb, a.out, occ, a.render)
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
