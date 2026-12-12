# ---------------------------------------------------------------------------------------------------------------
# Runtime part of the X-ray viewer "Export to Blender" script. The data above (STYLE, ELEMENTS, SCENE) is the
# look; everything below applies it. Nothing here reads the network or writes a file, except RENDER_OUTPUT
# when you set it. Written for Blender 4.2 LTS to 5.x; steps that differ between versions are guarded, and a
# step that cannot run is listed under "not mapped here" at the end instead of stopping the script.
# ---------------------------------------------------------------------------------------------------------------
import math
import re
import warnings

import bpy
from mathutils import Vector

PREFIX = "XRAY_"
if "GROUPS" not in globals():
    GROUPS = []   # the settings groups (set above by the exporter)
RUN_NOTES = []      # what this run could not do (printed at the end)
RUN_STATS = {}      # counts printed at the end (and read by the test harness)


def note(msg):
    if msg not in RUN_NOTES:
        RUN_NOTES.append(msg)


def quiet(fn, *args, **kwargs):
    """Call fn with deprecation warnings muted (use_nodes is on its way out in Blender 6)."""
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        return fn(*args, **kwargs)


def set_attr(obj, name, value, what=None):
    """obj.name = value when the property exists in this Blender version; else remember it as not mapped."""
    try:
        if hasattr(obj, name):
            setattr(obj, name, value)
            return True
    except Exception as exc:  # a property that exists but refuses the value
        note("%s: %s" % (what or name, exc))
        return False
    if what:
        note("%s: not available in Blender %s" % (what, bpy.app.version_string))
    return False


def lin(c):
    """sRGB 0..1 (what the viewer draws) to the linear value Blender's colour inputs expect."""
    out = []
    for v in c[:3]:
        v = max(0.0, min(1.0, float(v)))
        out.append(v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4)
    return out


def rgba(c, a=1.0):
    return tuple(lin(c)) + (a,)


def mixc(a, b, t):
    return [a[i] + (b[i] - a[i]) * t for i in range(3)]


def hexkey(c):
    return "%02x%02x%02x" % tuple(int(round(max(0.0, min(1.0, v)) * 255)) for v in c[:3])


def srgb_of(v):
    """The inverse of lin: a linear value to the sRGB number the viewer draws."""
    v = max(0.0, min(1.0, float(v)))
    return v * 12.92 if v <= 0.0031308 else 1.055 * (v ** (1.0 / 2.4)) - 0.055


# ==== PURE MATH BEGIN: the viewer's ghosting formula, no Blender in it (the unit tests run this part with plain python) ====
def _js_round(x):
    return int(math.floor(x + 0.5))


def layer_credit(cfg, k):
    """Hit credit of the k-th occluder on a ray (k = 0 nearest the camera): the viewer's layerCredit."""
    mode = cfg.get("layer_weighting") or "front"
    if mode == "uniform":
        return 1.0
    if mode == "budget":
        return 1.0 if k < max(0, _js_round(cfg.get("layer_budget", 2))) else 0.0
    return float(cfg.get("layer_falloff", 0.5)) ** k


def occluder_alphas(cfg, sample_ranks, rays, elems):
    """The settled opacity of every occluder, as the viewer works it out (sightlines / sightlinesTiered, then the floor and the cap).
    cfg: STYLE["occ"]. sample_ranks: the tier rank of the owner of each sample (all 0 without tiers). rays[i]: the keys of the candidates the ray of
    sample i crosses, in order from the sample toward the camera. elems: key -> {"kind": "h" host | "n" near | "f" far, "w": proximity weight,
    "rank": tier rank, "floor": lowest opacity (-1 hidden), "cap": highest opacity}. Returns key -> opacity (None: hidden)."""
    a_min, a_max, gamma, far_w = cfg["alpha_min"], cfg["alpha_max"], cfg["gamma"], cfg["far_weight"]
    scope_all = (cfg.get("scope") or "all") == "all"
    tiers = bool(cfg.get("tiers_mode"))
    n = len(sample_ranks)
    hit = {}

    def usable(k):
        e = elems.get(k)
        return e is not None and (e["kind"] != "f" or scope_all)

    if tiers:
        tier_n = len(cfg["tiers"])
        tw, tam = cfg["tier_weight"], cfg["tier_alpha_min"]

        def weight_of(r):
            return tw[r] if r < len(tw) else 1.0

        mass = [0.0] * (max(tier_n, max(sample_ranks) + 1 if sample_ranks else 0) + 1)
        for r in sample_ranks:
            mass[r] += weight_of(r)
        eligible = [0.0] * len(mass)
        for r in range(1, len(mass)):
            eligible[r] = eligible[r - 1] + mass[r - 1]
        for s, ray in enumerate(rays):
            sr = sample_ranks[s]
            keys = [k for k in ray if usable(k) and sr < elems[k]["rank"]]
            last = len(keys) - 1
            for j, k in enumerate(keys):
                credit = layer_credit(cfg, last - j)
                if credit > 0:
                    hit[k] = hit.get(k, 0.0) + weight_of(sr) * credit
    else:
        for ray in rays:
            keys = [k for k in ray if usable(k)]
            last = len(keys) - 1
            for j, k in enumerate(keys):
                credit = layer_credit(cfg, last - j)
                if credit > 0:
                    hit[k] = hit.get(k, 0.0) + credit
    out = {}
    for key, e in elems.items():
        kind = e["kind"]
        if kind == "f" and not scope_all:
            out[key] = min(e["cap"], 1.0)  # not an occluder under scope "near": opaque, but a class cap still applies
            continue
        amin = a_min
        if tiers:
            r = e["rank"]
            if kind != "f" and r < 1:
                continue
            denom = eligible[r] if r < len(eligible) else 0.0
            occl = min(1.0, hit.get(key, 0.0) / denom) if denom > 0 else 0.0
            amin = tam[r] if r < len(tam) else a_min
        else:
            occl = min(1.0, hit.get(key, 0.0) / n) if n > 0 else 0.0
        if kind == "f":
            target = 1.0 + (amin - 1.0) * (occl ** gamma) * far_w
        else:
            target = a_max + (amin - a_max) * (occl ** gamma) * e["w"]
        out[key] = None if e["floor"] < 0 else min(e["cap"], max(target, e["floor"]))
    return out
# ==== PURE MATH END ====


# ---------------------------------------------------------------------------------------------------------------
# 1. clean up what an earlier run made, so running the script twice leaves one copy
# ---------------------------------------------------------------------------------------------------------------
# Custom properties the script writes on every object it matched (namespace "xray."): usable in drivers and in Geometry Nodes (Object Info, Attribute).
ORIG_KEY = "xray._orig"   # the script's own bookkeeping (what to put back); older runs wrote "xray_orig", which is still read
OBJECT_KEYS = ("xray._orig", "xray.gid", "xray.class", "xray.role", "xray.group", "xray.alpha", "xray_root")
OLD_OBJECT_KEYS = ("xray_orig", "xray_role", "xray_opacity")


def role_name(it, context_ids):
    """The role for xray.role: focus, occluder (ghosted in the way of the focus), context, normal or hidden."""
    if it.get("hide"):
        return "hidden"
    if it["role"] == "focus":
        return "focus"
    if it["role"] == "context":
        return "occluder" if it["alpha"] < float(STYLE["occ"].get("ghost_below", 0.995)) else "context"
    return "context" if it["el"]["gid"] in context_ids else "normal"


def clear_previous(scene):
    n_obj = 0
    drop_sync_handler()
    keep_cam = bool(SCENE.get("keep_camera")) and scene.camera is not None
    for obj in list(bpy.data.objects):
        if obj.name.startswith(PREFIX) and obj.type in ("CAMERA", "LIGHT") and not (keep_cam and obj.type == "CAMERA"):
            bpy.data.objects.remove(obj, do_unlink=True)
    remove_compositor_nodes(scene)
    fl = scene.view_layers.get(PREFIX + "FocusLayer")
    if fl is not None and len(scene.view_layers) > 1:
        scene.view_layers.remove(fl)
    for fs in list(bpy.data.scenes):
        if fs.name.startswith(PREFIX) and fs is not scene:
            bpy.data.scenes.remove(fs)
    for obj in list(scene.objects):
        orig = obj.get(ORIG_KEY)
        if orig is None:
            orig = obj.get("xray_orig")   # objects of a run of an older script
        if orig is None:
            continue
        n_obj += 1
        try:
            restore_object(obj, orig)
        except Exception as exc:
            note("could not restore %s: %s" % (obj.name, exc))
        if obj.get("xray_root") and obj.name not in scene.collection.objects:
            scene.collection.objects.link(obj)
        for key in OBJECT_KEYS + OLD_OBJECT_KEYS:
            if key in obj:
                del obj[key]
    for key in scene.get("xray_linesets_off", []):
        vl_name, _, ls_name = key.partition("/")
        vl = scene.view_layers.get(vl_name)
        if vl is not None and ls_name in vl.freestyle_settings.linesets:
            vl.freestyle_settings.linesets[ls_name].show_render = True
    if "xray_linesets_off" in scene:
        del scene["xray_linesets_off"]
    for ls in list(bpy.data.linestyles):
        if ls.name.startswith(PREFIX):
            bpy.data.linestyles.remove(ls)
    for vl in scene.view_layers:
        fs = vl.freestyle_settings
        for lset in list(fs.linesets):
            if lset.name.startswith(PREFIX):
                try:
                    lset.select_by_collection = False
                    lset.collection = None
                except Exception:
                    pass
                fs.linesets.remove(lset)
    for coll in list(bpy.data.collections):
        if coll.name.startswith(PREFIX) or coll.get("xray_group"):
            bpy.data.collections.remove(coll)
    for mat in list(bpy.data.materials):
        if mat.name.startswith(PREFIX):
            bpy.data.materials.remove(mat)
    for ng in list(bpy.data.node_groups):
        if ng.name.startswith(PREFIX):
            if scene_compositor_group(scene) is ng:
                try:
                    quiet(setattr, scene, "compositing_node_group", None)
                except Exception:
                    pass
            bpy.data.node_groups.remove(ng)
    for world in list(bpy.data.worlds):
        if world.name.startswith(PREFIX):
            if scene.world is world:
                scene.world = None
            bpy.data.worlds.remove(world)
    for cam in list(bpy.data.cameras):
        if cam.name.startswith(PREFIX) and cam.users == 0:
            bpy.data.cameras.remove(cam)
    for lamp in list(bpy.data.lights):
        if lamp.name.startswith(PREFIX) and lamp.users == 0:
            bpy.data.lights.remove(lamp)
    remove_compositor_nodes(scene)
    RUN_STATS["restored_objects"] = n_obj


def restore_object(obj, orig):
    """orig = {"slots": [[link, material name or ""], ...], "added": bool, "hide_render": b, "hide_viewport": b, "hide": b, "shadow": b}"""
    if obj.type == "MESH" and obj.data is not None:
        if orig.get("added"):
            obj.data.materials.clear()
        else:
            for i, (link, mname) in enumerate(orig.get("slots", [])):
                if i >= len(obj.material_slots):
                    break
                slot = obj.material_slots[i]
                slot.link = link
                slot.material = bpy.data.materials.get(mname) if mname else None
                if link == "OBJECT" and not mname:
                    slot.material = None
    for key in ("hide_render", "hide_viewport"):
        if key in orig:
            setattr(obj, key, bool(orig[key]))
    if "hide" in orig:
        try:
            obj.hide_set(bool(orig["hide"]))
        except Exception:
            pass
    if "shadow" in orig and hasattr(obj, "visible_shadow"):
        obj.visible_shadow = bool(orig["shadow"])
    for key, attr in (("in_front", "show_in_front"), ("display", "display_type"), ("holdout", "is_holdout"), ("pass_index", "pass_index"), ("wire", "show_wire")):
        if key in orig and hasattr(obj, attr):
            try:
                setattr(obj, attr, orig[key])
            except Exception:
                pass
    if "color" in orig:
        obj.color = tuple(orig["color"])


# ---------------------------------------------------------------------------------------------------------------
# 2. find the elements: Bonsai API, then custom properties (glTF extras), then names
# ---------------------------------------------------------------------------------------------------------------
GID_RE = re.compile(r"^([0-9A-Za-z_$]{22})(?:~\d+)?(?:\.\d{3})?$")
CLASS_RE = re.compile(r"^(Ifc[A-Za-z0-9]+)")
GID_KEYS = ("GlobalId", "globalId", "globalid", "ifc_globalid", "IfcGlobalId", "ifc_guid", "guid")
CLASS_KEYS = ("ifcClass", "IfcClass", "ifc_class", "class", "type")


def bonsai_tool():
    for mod in ("bonsai.tool", "blenderbim.tool"):
        try:
            return __import__(mod, fromlist=["Ifc"])
        except Exception:
            continue
    return None


def find_elements(scene):
    """Return a list of {"obj", "gid", "cls", "how"} for the mesh objects that are IFC elements."""
    tool = bonsai_tool()
    ifc_file = None
    if tool is not None:
        try:
            ifc_file = tool.Ifc.get()
        except Exception:
            ifc_file = None
    found = []
    how_count = {"bonsai": 0, "property": 0, "name": 0}
    for obj in scene.objects:
        if obj.type != "MESH":
            continue
        gid, cls, how = None, None, None
        if tool is not None and ifc_file is not None:
            try:
                ent = tool.Ifc.get_entity(obj)
            except Exception:
                ent = None
            if ent is not None:
                try:
                    gid = ent.GlobalId
                    cls = ent.is_a()
                    how = "bonsai"
                except Exception:
                    gid = cls = None
        if gid is None:
            for holder in (obj, obj.data):
                if holder is None:
                    continue
                for key in GID_KEYS:
                    v = holder.get(key) if hasattr(holder, "get") else None
                    if isinstance(v, str) and v:
                        gid, how = v, "property"
                        break
                if gid:
                    break
            if gid:
                for holder in (obj, obj.data):
                    for key in CLASS_KEYS:
                        v = holder.get(key) if holder is not None and hasattr(holder, "get") else None
                        if isinstance(v, str) and v.startswith("Ifc"):
                            cls = v
                            break
                    if cls:
                        break
        if gid is None:
            m = GID_RE.match(obj.name) or (GID_RE.match(obj.data.name) if obj.data else None)
            if m:
                gid, how = m.group(1), "name"
        if cls is None:
            m = CLASS_RE.match(obj.name)
            if m:
                cls = m.group(1)
            else:
                for key in CLASS_KEYS:
                    v = obj.get(key)
                    if isinstance(v, str) and v.startswith("Ifc"):
                        cls = v
                        break
        if gid is None and cls is None:
            continue
        if how:
            how_count[how] += 1
        found.append({"obj": obj, "gid": gid, "cls": cls, "how": how or "class only"})
    RUN_STATS["resolved_by"] = how_count
    RUN_STATS["bonsai_available"] = bool(tool is not None and ifc_file is not None)
    return found


def class_info(cls):
    return ELEMENTS["classes"].get(cls) if cls else None


def role_of(el, id_roles):
    gid = el["gid"]
    if gid and gid in id_roles:
        return id_roles[gid]
    info = class_info(el["cls"])
    if info:
        return info["role"]
    return "other"


# ---------------------------------------------------------------------------------------------------------------
# 3. nodes
# ---------------------------------------------------------------------------------------------------------------
def new_tree_material(name):
    old = bpy.data.materials.get(name)
    if old is not None:
        bpy.data.materials.remove(old)
    mat = bpy.data.materials.new(name)
    quiet(setattr, mat, "use_nodes", True)
    nt = mat.node_tree
    nt.nodes.clear()
    return mat, nt


def nd(nt, kind, x=0, y=0, label=None):
    node = nt.nodes.new(kind)
    node.location = (x, y)
    if label:
        node.label = label
    return node


def link(nt, a, b):
    nt.links.new(a, b)


def sock(node, *names):
    for n in names:
        if n in node.inputs:
            return node.inputs[n]
    raise KeyError("%s has none of %s" % (node.bl_idname, names))


def math_node(nt, op, a=None, b=None, x=0, y=0, clamp=False):
    n = nd(nt, "ShaderNodeMath", x, y)
    n.operation = op
    n.use_clamp = clamp
    for i, v in enumerate((a, b)):
        if v is None:
            continue
        if isinstance(v, (int, float)):
            n.inputs[i].default_value = v
        else:
            link(nt, v, n.inputs[i])
    return n


def set_render_method(mat, blended):
    """EEVEE Next uses surface_render_method; the older blend_method is the fallback."""
    if hasattr(mat, "surface_render_method"):
        try:
            mat.surface_render_method = "BLENDED" if blended else "DITHERED"
            return
        except Exception:
            pass
    if hasattr(mat, "blend_method"):
        try:
            mat.blend_method = "BLEND" if blended else "HASHED"
        except Exception:
            pass


def clip_group():
    """Node group XRAY_Clip: Keep = 1 where a fragment survives the section planes, the cone peel and the slab."""
    spec = STYLE["clip"]
    if not spec or not (spec["planes"] or spec["peel"] or spec["slab"]):
        return None
    ng = bpy.data.node_groups.new(PREFIX + "Clip", "ShaderNodeTree")
    iface = ng.interface
    iface.new_socket(name="Keep", in_out="OUTPUT", socket_type="NodeSocketFloat")
    iface.new_socket(name="Inside", in_out="OUTPUT", socket_type="NodeSocketFloat")
    out = nd(ng, "NodeGroupOutput", 1400, 0)
    geo = nd(ng, "ShaderNodeNewGeometry", -800, 0)
    P = geo.outputs["Position"]
    U = unit_scale()
    keep = None
    x = -500

    def vec(op, a, b, y):
        v = nd(ng, "ShaderNodeVectorMath", x, y)
        v.operation = op
        link(ng, a, v.inputs[0])
        if isinstance(b, (tuple, list)):
            v.inputs[1].default_value = b
        else:
            link(ng, b, v.inputs[1])
        return v

    y = 300
    for pl in spec["planes"]:
        pt = [c * U for c in pl["point"]]
        d = vec("DOT_PRODUCT", vec("SUBTRACT", P, pt, y).outputs[0], pl["normal"], y)
        ok = math_node(ng, "GREATER_THAN", d.outputs["Value"], 0.0, x + 300, y)
        keep = ok.outputs[0] if keep is None else math_node(ng, "MULTIPLY", keep, ok.outputs[0], x + 500, y).outputs[0]
        y -= 160
    peel = spec["peel"]
    if peel:
        o = [c * U for c in peel["origin"]]
        rel = vec("SUBTRACT", P, o, y)
        t = vec("DOT_PRODUCT", rel.outputs[0], peel["dir"], y)
        along = nd(ng, "ShaderNodeVectorMath", x, y)
        along.operation = "SCALE"
        along.inputs[0].default_value = peel["dir"]
        link(ng, t.outputs["Value"], along.inputs["Scale"])
        perp = vec("SUBTRACT", rel.outputs[0], along.outputs[0], y)
        r = vec("LENGTH", perp.outputs[0], (0, 0, 0), y)
        radius_t = math_node(ng, "ADD", math_node(ng, "MULTIPLY", t.outputs["Value"], peel["slope"], x + 300, y).outputs[0], peel["radius"] * U, x + 450, y)
        in_r = math_node(ng, "LESS_THAN", r.outputs["Value"], radius_t.outputs[0], x + 600, y)
        in_a = math_node(ng, "MULTIPLY", math_node(ng, "GREATER_THAN", t.outputs["Value"], 0.0, x + 600, y - 80).outputs[0],
                         math_node(ng, "LESS_THAN", t.outputs["Value"], peel["length"] * U, x + 600, y - 160).outputs[0], x + 750, y - 120)
        gone = math_node(ng, "MULTIPLY", in_r.outputs[0], in_a.outputs[0], x + 900, y)
        stay = math_node(ng, "SUBTRACT", 1.0, gone.outputs[0], x + 1050, y)
        keep = stay.outputs[0] if keep is None else math_node(ng, "MULTIPLY", keep, stay.outputs[0], x + 1200, y).outputs[0]
        y -= 300
    inside = None
    slab = spec["slab"]
    if slab:
        s = math_node(ng, "SUBTRACT", vec("DOT_PRODUCT", P, slab["normal"], y).outputs["Value"], slab["centre"] * U, x + 300, y)
        a = math_node(ng, "ABSOLUTE", s.outputs[0], None, x + 450, y)
        inside = math_node(ng, "LESS_THAN", a.outputs[0], slab["half"] * U, x + 600, y).outputs[0]
    if keep is None:
        one = math_node(ng, "ADD", 1.0, 0.0, x, y)
        keep = one.outputs[0]
    link(ng, keep, out.inputs["Keep"])
    if inside is None:
        inside = math_node(ng, "ADD", 1.0, 0.0, x, y - 100).outputs[0]
    link(ng, inside, out.inputs["Inside"])
    return ng


def nd_const(nt, v, x, y):
    n = nd(nt, "ShaderNodeCombineXYZ", x, y)
    for i in range(3):
        n.inputs[i].default_value = v[i]
    return n


_UNIT = [1.0]


def unit_scale():
    return _UNIT[0]


# ---------------------------------------------------------------------------------------------------------------
# 4. materials
# ---------------------------------------------------------------------------------------------------------------
_GROUPS = {}


def srgb_group():
    """Node group XRAY_SRGB2Linear: the viewer's colours are sRGB numbers (kept that way on obj.color); the shader needs linear values."""
    ng = _GROUPS.get("srgb")
    if ng is not None and ng.name in bpy.data.node_groups:
        return ng
    ng = bpy.data.node_groups.new(PREFIX + "SRGB2Linear", "ShaderNodeTree")
    ng.interface.new_socket(name="Color", in_out="INPUT", socket_type="NodeSocketColor")
    ng.interface.new_socket(name="Color", in_out="OUTPUT", socket_type="NodeSocketColor")
    gi = nd(ng, "NodeGroupInput", -900, 0)
    go = nd(ng, "NodeGroupOutput", 1100, 0)
    sep = nd(ng, "ShaderNodeSeparateColor", -700, 0)
    com = nd(ng, "ShaderNodeCombineColor", 900, 0)
    link(ng, gi.outputs[0], sep.inputs[0])
    for i, ch in enumerate(("Red", "Green", "Blue")):
        y = 300 - i * 300
        c = sep.outputs[ch]
        lo = math_node(ng, "DIVIDE", c, 12.92, -450, y)
        hi_in = math_node(ng, "MULTIPLY_ADD", c, 1.0 / 1.055, -450, y - 100)
        hi_in.inputs[2].default_value = 0.055 / 1.055
        hi = math_node(ng, "POWER", hi_in.outputs[0], 2.4, -250, y - 100)
        sel = math_node(ng, "GREATER_THAN", c, 0.04045, -250, y + 80)
        diff = math_node(ng, "SUBTRACT", hi.outputs[0], lo.outputs[0], -50, y)
        res = math_node(ng, "MULTIPLY_ADD", sel.outputs[0], diff.outputs[0], 150, y)
        link(ng, lo.outputs[0], res.inputs[2])
        link(ng, res.outputs[0], com.inputs[ch])
    link(ng, com.outputs[0], go.inputs[0])
    _GROUPS["srgb"] = ng
    return ng


def to_linear(nt, color_socket, x=0, y=0):
    grp = nd(nt, "ShaderNodeGroup", x, y)
    grp.node_tree = srgb_group()
    link(nt, color_socket, grp.inputs[0])
    return grp.outputs[0]


def mix_rgb(nt, fac, a, b, x=0, y=0):
    """ShaderNodeMix in colour mode: fac may be a number or a socket; a and b a socket or an (r, g, b) tuple."""
    m = nd(nt, "ShaderNodeMix", x, y)
    m.data_type = "RGBA"
    if isinstance(fac, (int, float)):
        m.inputs[0].default_value = fac
    else:
        link(nt, fac, m.inputs[0])
    for idx, v in ((6, a), (7, b)):
        if isinstance(v, (tuple, list)):
            m.inputs[idx].default_value = tuple(v[:3]) + (1.0,)
        else:
            link(nt, v, m.inputs[idx])
    return m.outputs[2]


def colour_source(nt, src, x=-1000, y=0):
    """(colour socket in sRGB numbers, object alpha socket or None, constant alpha). From the Object Info node (obj.color), or, for the variant of one
    of an object's own materials, constants read from that material."""
    if src is None:
        oi = nd(nt, "ShaderNodeObjectInfo", x, y)
        return oi.outputs["Color"], oi.outputs["Alpha"], 1.0
    rgb = nd(nt, "ShaderNodeRGB", x, y)
    rgb.outputs[0].default_value = tuple(src["color"][:3]) + (1.0,)
    oi = nd(nt, "ShaderNodeObjectInfo", x, y - 250)
    return rgb.outputs[0], oi.outputs["Alpha"], float(src.get("alpha", 1.0))


def finish_material(mat, nt, surface, translucent, clip, viewport=(0.8, 0.8, 0.8), cull_back=False):
    """Wire the surface through the clip (transparent outside the section) to the output; set the render method."""
    out = nd(nt, "ShaderNodeOutputMaterial", 900, 0)
    shader = surface
    if clip is not None:
        grp = nd(nt, "ShaderNodeGroup", 300, -300)
        grp.node_tree = clip
        transp = nd(nt, "ShaderNodeBsdfTransparent", 300, -150)
        mix = nd(nt, "ShaderNodeMixShader", 650, 0)
        link(nt, grp.outputs["Keep"], mix.inputs[0])
        link(nt, transp.outputs[0], mix.inputs[1])
        link(nt, surface, mix.inputs[2])
        shader = mix.outputs[0]
    link(nt, shader, out.inputs["Surface"])
    set_render_method(mat, blended=translucent)
    set_attr(mat, "use_backface_culling", bool(STYLE.get("ghost_cull_back", True) and cull_back))
    if translucent:
        set_attr(mat, "show_transparent_back", not (STYLE.get("ghost_cull_back", True) and cull_back))
    mat.diffuse_color = rgba(viewport)


def principled_node(nt, base, roughness, metallic, alpha=1.0, emission=None, emission_strength=0.0, x=0, y=0, ao=None):
    """A Principled BSDF whose base colour is a (linear) socket; alpha a number or a socket."""
    bsdf = nd(nt, "ShaderNodeBsdfPrincipled", x, y)
    if ao:
        aon = nd(nt, "ShaderNodeAmbientOcclusion", x - 250, y + 100)
        aon.inputs["Distance"].default_value = ao["radius"] * unit_scale()
        link(nt, base, aon.inputs["Color"])
        link(nt, aon.outputs["Color"], sock(bsdf, "Base Color"))
    else:
        link(nt, base, sock(bsdf, "Base Color"))
    sock(bsdf, "Roughness").default_value = roughness
    spec = bsdf.inputs.get("Specular IOR Level") or bsdf.inputs.get("Specular")
    if spec is not None and not spec.is_linked:
        spec.default_value = 0.0  # the viewer's shading is diffuse only (hemisphere + sun lambert): no specular sheen or sun glints
    sock(bsdf, "Metallic").default_value = metallic
    if isinstance(alpha, (int, float)):
        sock(bsdf, "Alpha").default_value = alpha
    else:
        link(nt, alpha, sock(bsdf, "Alpha"))
    if emission is not None:
        link(nt, emission, sock(bsdf, "Emission Color", "Emission"))
        sock(bsdf, "Emission Strength").default_value = emission_strength
    return bsdf


def path_length_factor(nt, x, y):
    """1 / max(|N . V|, 0.25): a grazing view crosses more material, which is how a radiograph gets its density."""
    geo = nd(nt, "ShaderNodeNewGeometry", x, y)
    dot = nd(nt, "ShaderNodeVectorMath", x + 200, y)
    dot.operation = "DOT_PRODUCT"
    link(nt, geo.outputs["Normal"], dot.inputs[0])
    link(nt, geo.outputs["Incoming"], dot.inputs[1])
    a = math_node(nt, "ABSOLUTE", dot.outputs["Value"], None, x + 400, y)
    m = math_node(nt, "MAXIMUM", a.outputs[0], 0.25, x + 550, y)
    return math_node(nt, "DIVIDE", 1.0, m.outputs[0], x + 700, y).outputs[0]


def build_material(name, shader_spec, role, density, clip, src=None, hl=None):
    """One material per shader (and per density for the radiograph): the colour and the opacity come from the object (Object Info node).
    With `src` (the constants of an object's own material, for one slot of a multi-material object) the colour and the transparency of that material
    are kept and the shader of the role is applied on top."""
    spec = shader_spec
    shader = spec["shader"]
    mat, nt = new_tree_material(name)
    ao = STYLE["post"]["ao"] if STYLE["post"]["ao"] and shader in ("principled", "ghost", "glow") else None
    translucent = False
    viewport = (0.8, 0.8, 0.8)
    if shader in ("principled", "glow", "ghost"):
        col_s, obj_a, base_a = colour_source(nt, src)
        if hl is not None:
            # The renderer does col = mix(shaded colour, highlight, mix) in display (sRGB) numbers. Blender lights in linear light, where the same
            # mix would turn out yellower, so the tint goes into the colour the BSDF is lit from, mixed in sRGB numbers like the viewer does.
            col_s = mix_rgb(nt, hl[1], col_s, tuple(hl[0]), -900, 0)
        if src is not None:
            viewport = src["color"]
        if shader == "ghost":
            ink = STYLE["ink"]
            t = math_node(nt, "SUBTRACT", 1.0, obj_a, -700, -200)
            lum = nd(nt, "ShaderNodeVectorMath", -800, 250)
            lum.operation = "DOT_PRODUCT"
            link(nt, col_s, lum.inputs[0])
            lum.inputs[1].default_value = (0.299, 0.587, 0.114)
            lv = lum.outputs["Value"]
            cr = math_node(nt, "MULTIPLY", lv, 0.92, -600, 300, clamp=True)
            cg = math_node(nt, "MULTIPLY_ADD", lv, 0.97, -600, 200, clamp=True)
            cg.inputs[2].default_value = 0.01
            cb = math_node(nt, "MULTIPLY_ADD", lv, 1.06, -600, 100, clamp=True)
            cb.inputs[2].default_value = 0.03
            cool = nd(nt, "ShaderNodeCombineColor", -450, 200)
            link(nt, cr.outputs[0], cool.inputs["Red"])
            link(nt, cg.outputs[0], cool.inputs["Green"])
            link(nt, cb.outputs[0], cool.inputs["Blue"])
            k1 = math_node(nt, "MULTIPLY", t.outputs[0], spec["desaturate"], -450, -50)
            base = mix_rgb(nt, k1.outputs[0], col_s, cool.outputs[0], -300, 100)
            k2 = math_node(nt, "MULTIPLY", t.outputs[0], STYLE["ghost_fill_ink"], -300, -150)
            k3 = math_node(nt, "MULTIPLY", t.outputs[0], STYLE["ghost_fill_ink"] + STYLE["ghost_rim_ink"], -300, -250)
            fill = mix_rgb(nt, k2.outputs[0], base, tuple(ink), -150, 100)
            rim_c = mix_rgb(nt, k3.outputs[0], base, tuple(ink), -150, -50)
            fres = nd(nt, "ShaderNodeFresnel", -150, 250)
            fres.inputs["IOR"].default_value = 1.6
            shaded = mix_rgb(nt, fres.outputs[0], fill, rim_c, 0, 100)
            lin_c = to_linear(nt, shaded, 150, 100)
            alpha = obj_a
            if base_a < 0.999:
                alpha = math_node(nt, "MULTIPLY", obj_a, base_a, 150, -200).outputs[0]
            if STYLE.get("ghost_cull_back", True):
                # The viewer's ghost pass draws front faces only, so a closed ghost is ONE layer. Without this a closed solid
                # (a tank, a column) counts twice in a stack (front and back wall) and the haze goes near-opaque. Cycles ignores the
                # material's culling flag, so the back faces are also made transparent here.
                geo = nd(nt, "ShaderNodeNewGeometry", 0, -350)
                keep = math_node(nt, "SUBTRACT", 1.0, geo.outputs["Backfacing"], 150, -350)
                alpha = math_node(nt, "MULTIPLY", alpha, keep.outputs[0], 300, -250).outputs[0]
            surf = principled_node(nt, lin_c, spec["roughness"], spec["metallic"], alpha, x=350)
            translucent = True
        else:
            lin_c = to_linear(nt, col_s, -700, 0)
            if shader == "glow":
                surf = principled_node(nt, lin_c, spec["roughness"], spec["metallic"], base_a, emission=lin_c, emission_strength=spec["emission"], ao=ao)
            else:
                surf = principled_node(nt, lin_c, spec["roughness"], spec["metallic"], base_a, ao=ao)
            translucent = base_a < 0.999
    elif shader in ("radiograph_tissue", "radiograph_bone", "mri"):
        surf = imaging_surface(nt, shader, spec, density, role, clip)
        translucent = True
    else:
        surf = principled_node(nt, colour_source(nt, src)[0], 0.5, 0.0)
    if hasattr(surf, "outputs"):
        surf = surf.outputs[0]
    finish_material(mat, nt, surf, translucent, clip, viewport, cull_back=(shader == "ghost"))
    return mat


def imaging_surface(nt, shader, spec, density, role, clip):
    """Radiograph: alpha = 1 - exp(-exposure * k * density * thickness * path factor); mix(Transparent, Emission, alpha).
    Layers of that alpha composite like Beer-Lambert absorption, which is the viewer's attenuation.
    MRI: a flat grey set by the material density inside the slab, a faint picture outside it."""
    img = STYLE["imaging"]
    pal = img["palette"]
    emit = nd(nt, "ShaderNodeEmission", 400, 120)
    transp = nd(nt, "ShaderNodeBsdfTransparent", 400, -120)
    mix = nd(nt, "ShaderNodeMixShader", 700, 0)
    link(nt, transp.outputs[0], mix.inputs[1])
    link(nt, emit.outputs[0], mix.inputs[2])
    if shader == "mri":
        m = img["mri"]
        grey = 1.0 if role == "focus" else m["grey0"] + m["grey1"] * (1.0 - math.exp(-m["k"] * max(density, 0.0)))
        emit.inputs["Color"].default_value = rgba([grey] * 3)
        emit.inputs["Strength"].default_value = max(img["exposure"], 0.0)
        if clip is not None:
            grp = nd(nt, "ShaderNodeGroup", 100, -300)
            grp.node_tree = clip
            # alpha = faint + inside * (1 - faint)
            a = math_node(nt, "MULTIPLY_ADD", grp.outputs["Inside"], 1.0 - m["faint"], 300, -300)
            a.inputs[2].default_value = m["faint"]
            link(nt, a.outputs[0], mix.inputs[0])
        else:
            mix.inputs[0].default_value = 1.0
        return mix.outputs[0]
    bone = shader == "radiograph_bone"
    k = img["k_bone"] if bone else img["k_tissue"]
    d = img["bone_density"] if bone else density
    s = max(0.0, img["exposure"]) * k * d * img["thickness_m"]
    f = path_length_factor(nt, -900, 0)
    x = math_node(nt, "MULTIPLY", f, -s, -250, 0)
    e = math_node(nt, "EXPONENT", x.outputs[0], None, -100, 0)
    a = math_node(nt, "SUBTRACT", 1.0, e.outputs[0], 50, 0)
    if abs(img["contrast"] - 1.0) > 1e-6:
        a = math_node(nt, "SUBTRACT", a.outputs[0], 0.35, 200, 0)
        a = math_node(nt, "MULTIPLY", a.outputs[0], img["contrast"], 350, 0)
        a = math_node(nt, "ADD", a.outputs[0], 0.35, 500, 0, clamp=True)
    emit.inputs["Color"].default_value = rgba(pal["bone"] if bone else pal["tissue"])
    emit.inputs["Strength"].default_value = 1.0 + (img["bone_glow"] * 0.5 if bone else 0.0)
    link(nt, a.outputs[0], mix.inputs[0])
    return mix.outputs[0]


# ---------------------------------------------------------------------------------------------------------------
# 5. apply to objects
# ---------------------------------------------------------------------------------------------------------------
def remember_object(obj, added):
    slots = []
    for slot in obj.material_slots:
        slots.append([slot.link, slot.material.name if slot.material else ""])
    orig = {"slots": slots, "added": added, "color": list(obj.color),
            "hide_render": obj.hide_render, "hide_viewport": obj.hide_viewport, "hide": obj.hide_get() if obj.name in bpy.context.view_layer.objects else False}
    if hasattr(obj, "visible_shadow"):
        orig["shadow"] = obj.visible_shadow
    for key, attr in (("in_front", "show_in_front"), ("display", "display_type"), ("holdout", "is_holdout"), ("pass_index", "pass_index"), ("wire", "show_wire")):
        if hasattr(obj, attr):
            orig[key] = getattr(obj, attr)
    obj[ORIG_KEY] = orig


SOLID_SPEC = {"shader": "principled", "opacity": 1.0, "desaturate": 0.0, "emission": 0.0, "roughness": 0.55, "metallic": 0.0, "shadows": True, "hide": False}
SHADER_NAMES = {"principled": "Solid", "glow": "Glow", "ghost": "Ghost", "radiograph_tissue": "Tissue", "radiograph_bone": "Bone", "mri": "MRI"}
ROLE_OF_CODE = {"f": "focus", "g": "context", "n": "other", "h": "other"}


def is_imaging():
    return STYLE["look"] in ("radiograph", "mri")


def read_look():
    """ELEMENTS["look"]: the palette and the groups unpacked to gid -> (colour, opacity, role code), and the occluder info to gid -> dict."""
    lk = ELEMENTS.get("look")
    if not lk:
        return None
    pal = lk["palette"]
    by = {}
    for g in lk["groups"]:
        col = pal[g["c"]]
        for gid in g["ids"]:
            by[gid] = (col, g["a"], g["r"], bool(g.get("s")))
    occ = {}
    for g in lk.get("occ") or []:
        for gid in g["ids"]:
            occ[gid] = {"kind": g["k"], "w": g["w"], "rank": g["rank"], "floor": g["floor"], "cap": g["cap"]}
    return {"by": by, "occ": occ if lk.get("occ") is not None else None, "opacity": bool(lk.get("opacity")), "source": lk.get("source")}


def highlight_on():
    hl = STYLE.get("highlight")
    return bool(hl and hl.get("enabled") and hl.get("mix", 0) > 0)


def highlight_of(item):
    """(colour in sRGB numbers, mix) of the selection highlight for a selected element, else None."""
    if not item.get("sel") or not highlight_on():
        return None
    hl = STYLE["highlight"]
    return (tuple(hl["color"]), float(hl["mix"]))


def build_plan(elements, look):
    """One entry per element object: role, colour (sRGB, what the viewer drew), opacity, density, hidden."""
    roles = STYLE["roles"]
    id_roles = {}
    for rname, ids in ELEMENTS["role_ids"].items():
        for gid in ids:
            id_roles[gid] = rname
    hidden_ids = set(ELEMENTS["hidden_ids"])
    tints = ELEMENTS["tints"]
    items = []
    for el in elements:
        gid = el["gid"]
        info = class_info(el["cls"]) or {}
        density = info.get("density", 0.7)
        item = {"el": el, "density": density, "from_look": False}
        if look is not None and gid in look["by"]:
            col, alpha, code, sel = look["by"][gid]
            item.update(sel=sel and highlight_on(), role=ROLE_OF_CODE[code], color=list(col), alpha=float(alpha), hide=(code == "h") or bool(info.get("hidden")) or gid in hidden_ids, from_look=True)
        else:
            role = role_of(el, id_roles)
            spec = roles[role]
            color = tints.get(gid) if gid in tints else info.get("color", [0.75, 0.75, 0.78])
            alpha = spec["opacity"] if spec["shader"] == "ghost" else 1.0
            item.update(role=role, color=list(color), alpha=float(alpha), hide=(gid in hidden_ids) or bool(info.get("hidden")) or bool(spec.get("hide")))
        items.append(item)
    return items


def occluder_info(items, look):
    """The context elements the formula works on: what the viewer exported, else (no live classification) a guess from the IFC classes:
    the elements of the context classes are host elements with proximity weight 1, every other element is far."""
    cfg = STYLE["occ"]
    if look is not None and look["occ"] is not None:
        return {gid: dict(v) for gid, v in look["occ"].items()}, "exported"
    tiers = cfg.get("tiers") or []
    floors = cfg.get("category_floors") or {}
    rank_of = {}
    for t, classes in enumerate(tiers):
        for c in classes:
            rank_of.setdefault(c, t)
    out = {}
    for it in items:
        el = it["el"]
        gid = el["gid"]
        if not gid or it["role"] == "focus":
            continue
        cls = el["cls"] or ""
        info = class_info(cls) or {}
        ctx = info.get("role") == "context" or (it["role"] == "context")
        if cfg.get("tiers_mode"):
            r = rank_of.get(cls)
            if r is None or r < 1:
                out[gid] = {"kind": "f", "w": 0.0, "rank": 1, "floor": floors.get(cls, 0.0), "cap": 1.0}
                continue
        else:
            r = 0
        out[gid] = {"kind": "h" if ctx else "f", "w": 1.0 if ctx else 0.0, "rank": r, "floor": floors.get(cls, 0.0), "cap": 1.0}
    return out, "classes"


# ---- recompute: rays from the focus to the camera, the viewer's formula ---------------------------------------------------------------
def sample_points(obj, count):
    """Up to `count` points on an object: its vertices, evenly strided, in world space."""
    me = obj.data
    nv = len(me.vertices) if me is not None and hasattr(me, "vertices") else 0
    if nv == 0 or count <= 0:
        return []
    m = min(count, nv)
    mw = obj.matrix_world
    return [mw @ me.vertices[int(i * nv / m)].co for i in range(m)]


def cast_hits(scene, dg, start, end, candidates, eps):
    """The candidates a ray from `start` to `end` crosses, in order from the start. Anything that is not a candidate (the focus itself, solid
    elements the formula does not look at) is stepped over; an object counts once however many faces the ray crosses."""
    d = end - start
    remaining = d.length
    if remaining < 1e-9:
        return []
    d.normalize()
    pos = start.copy()
    keys, seen = [], set()
    for _ in range(64):
        hit, loc, _n, _i, obj, _m = scene.ray_cast(dg, pos, d, distance=remaining)
        if not hit:
            break
        step = (loc - pos).length
        o = getattr(obj, "original", obj)
        gid = candidates.get(o.name)
        if gid is not None and gid not in seen:
            seen.add(gid)
            keys.append(gid)
        pos = loc + d * eps
        remaining -= step + eps
        if remaining <= 0:
            break
    return keys


def recompute_occluders(scene, items, look):
    """Replace the opacity of the context elements by what the viewer's formula gives for the scene camera. Returns the number ghosted."""
    cfg = STYLE["occ"]
    cam = scene.camera
    if cam is None:
        note("occluders: there is no scene camera to cast rays toward; the opacities were left as they are")
        return None
    infos, how = occluder_info(items, look)
    by_gid = {}
    for it in items:
        if it["el"]["gid"]:
            by_gid.setdefault(it["el"]["gid"], []).append(it)
    scope_all = (cfg.get("scope") or "all") == "all"
    far_hidden = cfg.get("far_mode") == "hidden"
    elems = {}
    for gid, e in infos.items():
        its = by_gid.get(gid)
        if not its or its[0]["role"] == "focus" or its[0]["hide"]:
            continue
        if e["kind"] == "f" and (not scope_all or far_hidden):
            continue
        elems[gid] = e
    focus = sorted(it["el"]["gid"] for it in items if it["role"] == "focus" and it["el"]["gid"] and not it["hide"])
    if not focus or not elems:
        note("occluders: no focus elements or no context elements to work with; nothing was ghosted")
        return 0
    tier_n = len(cfg.get("tiers") or [])
    samplers = [(0, g) for g in focus]
    if cfg.get("tiers_mode"):
        samplers += [(e["rank"], g) for g, e in elems.items() if e["kind"] != "f" and e["rank"] < tier_n - 1]
    samplers.sort(key=lambda t: t[1])
    n_s = len(samplers)
    max_s = int(cfg.get("max_samples", 500))
    per = int(cfg.get("samples_per_object", 64))
    U = unit_scale()
    bpy.context.view_layer.update()
    dg = bpy.context.evaluated_depsgraph_get()
    camp = cam.matrix_world.translation.copy()
    candidates = {}
    for gid in elems:
        for it in by_gid.get(gid, []):
            candidates[it["el"]["obj"].name] = gid
    ranks, rays = [], []
    eps = 1e-4 * U
    for i, (rank, gid) in enumerate(samplers):
        share = ((i + 1) * max_s) // n_s - (i * max_s) // n_s
        count = min(per, share)
        if count <= 0:
            continue
        for it in by_gid.get(gid, [])[:1]:
            for p in sample_points(it["el"]["obj"], count):
                ranks.append(rank)
                rays.append(cast_hits(scene, dg, p, camp, candidates, eps))
    alphas = occluder_alphas(cfg, ranks, rays, elems)
    ghosted = 0
    below = float(cfg.get("ghost_below", 0.995))
    for gid, a in alphas.items():
        if a is None:
            continue
        for it in by_gid.get(gid, []):
            it["alpha"] = float(round(a, 4))
            if a < below:
                it["role"] = "context"
                ghosted += 1
            elif it["role"] == "context":
                it["role"] = "other"
    for gid, e in infos.items():  # far elements with the far mode "hidden" go away
        if e["kind"] == "f" and far_hidden:
            for it in by_gid.get(gid, []):
                if it["role"] != "focus":
                    it["hide"] = True
    RUN_STATS["rays"] = len(rays)
    RUN_STATS["samples"] = len(ranks)
    RUN_STATS["occluder_info"] = how
    return ghosted


# ---- apply to objects -------------------------------------------------------------------------------------------------------------------
def pick_spec(item):
    """The shader of an object: by role, and (x-ray looks) a ghost shader for anything with an opacity below 1."""
    roles = STYLE["roles"]
    if is_imaging():
        return roles[item["role"]]
    if item["role"] == "focus":
        return roles["focus"]
    if roles["context"]["shader"] == "ghost" and item["alpha"] < float(STYLE["occ"].get("ghost_below", 0.995)):
        return roles["context"]
    spec = roles[item["role"]]
    return spec if spec["shader"] != "ghost" else SOLID_SPEC


def spec_key(spec, role, density, hl=None):
    imaging = spec["shader"] in ("radiograph_tissue", "radiograph_bone", "mri")
    return (spec["shader"], round(spec["roughness"], 3), round(spec["metallic"], 3), round(spec["emission"], 3), round(spec["desaturate"], 3),
            (role, round(density * 20)) if imaging else None, hl)


def shared_material(cache, spec, role, density, clip, hl=None):
    key = spec_key(spec, role, density, hl)
    mat = cache.get(key)
    if mat is None:
        base = PREFIX + SHADER_NAMES.get(spec["shader"], "Solid")
        if key[5] is not None:
            base += "_%s_d%02d" % (role, key[5][1])
        if hl is not None:
            base += "_Sel"
        name, n = base, 2
        while any(m.name == name for m in cache.values()):
            name = "%s_%d" % (base, n)
            n += 1
        mat = build_material(name, spec, role, density, clip, hl=hl)
        cache[key] = mat
    return mat


def read_original(mat):
    """Colour (sRGB numbers) and opacity of one of the object's own materials: the Principled BSDF values, else the viewport colour."""
    col, alpha, glass = None, None, False
    if mat is not None and getattr(mat, "node_tree", None) is not None:
        for n in mat.node_tree.nodes:
            if n.bl_idname == "ShaderNodeBsdfPrincipled":
                bc = n.inputs["Base Color"]
                if not bc.is_linked:
                    col = [srgb_of(v) for v in bc.default_value[:3]]
                al = n.inputs["Alpha"]
                if not al.is_linked:
                    alpha = float(al.default_value)
                tr = n.inputs.get("Transmission Weight") or n.inputs.get("Transmission")
                if tr is not None and not tr.is_linked and tr.default_value >= 0.5:
                    glass = True
                break
    if col is None:
        col = [srgb_of(v) for v in (mat.diffuse_color[:3] if mat is not None else (0.8, 0.8, 0.8))]
    if alpha is None:
        alpha = float(mat.diffuse_color[3]) if mat is not None else 1.0
    if glass:
        alpha = min(alpha, 0.35)
    return {"color": col, "alpha": alpha}


def variant_material(cache, orig, spec, role, density, clip, hl=None):
    key = ("variant", orig.name) + spec_key(spec, role, density, hl)
    mat = cache.get(key)
    if mat is None:
        src = read_original(orig)
        name = (PREFIX + SHADER_NAMES.get(spec["shader"], "Solid") + "_" + orig.name)[:60]
        base, n = name, 2
        while bpy.data.materials.get(name) is not None:
            name = "%s_%d" % (base[:56], n)
            n += 1
        mat = build_material(name, spec, role, density, clip, src=src, hl=hl)
        cache[key] = mat
    return mat


def apply_plan(scene, items):
    roles = STYLE["roles"]
    clip = clip_group()
    _GROUPS["clip"] = clip
    RUN_STATS["clip_group"] = clip.name if clip else None
    cache = {}
    counts = {"focus": 0, "context": 0, "other": 0}
    hidden = 0
    ghosted = 0
    variants = 0
    colls = {r: bpy.data.collections.new(PREFIX + r.capitalize()) for r in roles}
    for coll in colls.values():
        scene.collection.children.link(coll)
    imaging = is_imaging()
    context_ids = set((ELEMENTS.get("role_ids") or {}).get("context") or [])
    for it in items:
        el = it["el"]
        obj = el["obj"]
        role = it["role"]
        spec = pick_spec(it)
        hl = highlight_of(it) if not imaging else None
        added = len(obj.material_slots) == 0
        originals = [slot.material for slot in obj.material_slots]
        remember_object(obj, added)
        obj["xray.gid"] = el["gid"] or ""
        obj["xray.class"] = el["cls"] or ""
        obj["xray.role"] = role_name(it, context_ids)
        obj["xray.group"] = ""
        obj["xray.alpha"] = float(it["alpha"])
        obj.color = (float(it["color"][0]), float(it["color"][1]), float(it["color"][2]), float(it["alpha"]))
        shared = None
        if len(originals) > 1 and not imaging:
            for slot, orig in zip(obj.material_slots, originals):
                slot.link = "OBJECT"
                if orig is None:
                    shared = shared or shared_material(cache, spec, role, it["density"], clip, hl)
                    slot.material = shared
                else:
                    slot.material = variant_material(cache, orig, spec, role, it["density"], clip, hl)
                    variants += 1
        else:
            shared = shared_material(cache, spec, role, it["density"], clip, hl)
            if obj.data is not None:
                if len(obj.material_slots) == 0:
                    obj.data.materials.append(shared)
                else:
                    for slot in obj.material_slots:
                        slot.link = "OBJECT"
                        slot.material = shared
        if hasattr(obj, "visible_shadow"):
            obj.visible_shadow = bool(spec["shadows"])
        if it["hide"]:
            obj.hide_render = True
            obj.hide_viewport = True
            hidden += 1
        if spec["shader"] == "ghost":
            ghosted += 1
        counts[role] = counts.get(role, 0) + 1
        try:
            colls[role].objects.link(obj)
        except Exception:
            pass
    RUN_STATS["by_role"] = counts
    RUN_STATS["hidden"] = hidden
    RUN_STATS["ghosted"] = ghosted
    RUN_STATS["materials"] = len([m for m in bpy.data.materials if m.name.startswith(PREFIX)])
    RUN_STATS["variants"] = variants
    return colls


# ---------------------------------------------------------------------------------------------------------------
# 5b. settings groups: GROUPS (above) is edited by hand; each group is a collection, and one that changes the material has one shared node group
# ---------------------------------------------------------------------------------------------------------------
GROUP_MATERIAL_KEYS = ("colour", "opacity", "desaturate", "emission_colour", "emission_strength", "roughness", "metallic")


def hex_rgb(text, fallback=(0.8, 0.8, 0.8)):
    """'#rrggbb' to sRGB numbers 0..1."""
    try:
        t = str(text).lstrip("#")
        return [int(t[i:i + 2], 16) / 255.0 for i in (0, 2, 4)]
    except Exception:
        return list(fallback)


def group_node_group(name, st):
    """Node group XRAY_GROUP_<name>. Inputs: Base Color (sRGB, the element's colour), Object Alpha, Colour (override) and Colour mix, Opacity and Own opacity
    (1 keeps each element's own opacity), Desaturate, Emission strength, Emission colour and Emission colour mix, Roughness, Metallic. Output: Shader."""
    ng = bpy.data.node_groups.new(PREFIX + "GROUP_" + name, "ShaderNodeTree")
    iface = ng.interface
    for label, kind in (("Base Color", "Color"), ("Object Alpha", "Float"), ("Colour", "Color"), ("Colour mix", "Float"), ("Opacity", "Float"), ("Own opacity", "Float"),
                        ("Desaturate", "Float"), ("Emission strength", "Float"), ("Emission colour", "Color"), ("Emission colour mix", "Float"), ("Roughness", "Float"), ("Metallic", "Float")):
        item = iface.new_socket(name=label, in_out="INPUT", socket_type="NodeSocket" + kind)
        if kind == "Float" and label not in ("Emission strength",):
            for attr, val in (("min_value", 0.0), ("max_value", 1.0)):
                try:
                    setattr(item, attr, val)
                except Exception:
                    pass
    iface.new_socket(name="Shader", in_out="OUTPUT", socket_type="NodeSocketShader")
    gi = nd(ng, "NodeGroupInput", -1400, 0)
    go = nd(ng, "NodeGroupOutput", 900, 0)
    col1 = mix_rgb(ng, gi.outputs["Colour mix"], gi.outputs["Base Color"], gi.outputs["Colour"], -1150, 200)
    lum = nd(ng, "ShaderNodeVectorMath", -1150, -100)
    lum.operation = "DOT_PRODUCT"
    link(ng, col1, lum.inputs[0])
    lum.inputs[1].default_value = (0.299, 0.587, 0.114)
    grey = nd(ng, "ShaderNodeCombineColor", -950, -100)
    for ch in ("Red", "Green", "Blue"):
        link(ng, lum.outputs["Value"], grey.inputs[ch])
    col2 = mix_rgb(ng, gi.outputs["Desaturate"], col1, grey.outputs[0], -750, 100)
    lin_c = to_linear(ng, col2, -550, 100)
    e_lin = to_linear(ng, gi.outputs["Emission colour"], -550, -250)
    emis = mix_rgb(ng, gi.outputs["Emission colour mix"], lin_c, e_lin, -350, -150)
    # alpha = Opacity + (Object Alpha - Opacity) * Own opacity
    d = math_node(ng, "SUBTRACT", gi.outputs["Object Alpha"], gi.outputs["Opacity"], -1150, -450)
    m = math_node(ng, "MULTIPLY", d.outputs[0], gi.outputs["Own opacity"], -950, -450)
    a = math_node(ng, "ADD", gi.outputs["Opacity"], m.outputs[0], -750, -450, clamp=True)
    bsdf = principled_node(ng, lin_c, 0.55, 0.0, alpha=a.outputs[0], emission=emis, emission_strength=0.0, x=-100)
    link(ng, gi.outputs["Roughness"], sock(bsdf, "Roughness"))
    link(ng, gi.outputs["Metallic"], sock(bsdf, "Metallic"))
    link(ng, gi.outputs["Emission strength"], sock(bsdf, "Emission Strength"))
    link(ng, bsdf.outputs[0], go.inputs["Shader"])
    return ng


def group_material(name, st, translucent, clip):
    """One material per group: the element colour and opacity come from the object (Object Info), the settings from the group's node group."""
    ng = group_node_group(name, st)
    mat, nt = new_tree_material((PREFIX + "Group_" + name)[:60])
    oi = nd(nt, "ShaderNodeObjectInfo", -700, 0)
    grp = nd(nt, "ShaderNodeGroup", -300, 0)
    grp.node_tree = ng
    link(nt, oi.outputs["Color"], grp.inputs["Base Color"])
    link(nt, oi.outputs["Alpha"], grp.inputs["Object Alpha"])
    col = st.get("colour")
    grp.inputs["Colour"].default_value = tuple(hex_rgb(col or "#ffffff")) + (1.0,)
    grp.inputs["Colour mix"].default_value = 1.0 if col else 0.0
    op = st.get("opacity")
    grp.inputs["Opacity"].default_value = float(op) if op is not None else 1.0
    grp.inputs["Own opacity"].default_value = 0.0 if op is not None else 1.0
    grp.inputs["Desaturate"].default_value = float(st.get("desaturate") or 0.0)
    grp.inputs["Emission strength"].default_value = float(st.get("emission_strength") or 0.0)
    ec = st.get("emission_colour")
    grp.inputs["Emission colour"].default_value = tuple(hex_rgb(ec or "#ffffff")) + (1.0,)
    grp.inputs["Emission colour mix"].default_value = 1.0 if ec else 0.0
    grp.inputs["Roughness"].default_value = float(st["roughness"]) if st.get("roughness") is not None else 0.55
    grp.inputs["Metallic"].default_value = float(st.get("metallic") or 0.0)
    finish_material(mat, nt, grp.outputs["Shader"], translucent, clip, (0.8, 0.8, 0.8))
    return mat


def apply_groups(scene, items):
    """Apply GROUPS after the look is applied. The first group that lists an element takes it. Returns {collection key: Blender collection}."""
    out = {}
    stats = []
    taken = set()
    by_gid = {}
    for it in items:
        if it["el"]["gid"]:
            by_gid.setdefault(it["el"]["gid"], []).append(it)
    clip = _GROUPS.get("clip")
    pass_index_used = False
    for g in GROUPS:
        if not g.get("enabled", True):
            continue
        st = g.get("settings") or {}
        mine = []
        for gid in g.get("ids", []):
            if gid in taken:
                continue
            if gid in by_gid:
                taken.add(gid)
                mine.extend(by_gid[gid])
                for it in by_gid[gid]:
                    it["el"]["obj"]["xray.group"] = str(g.get("name") or "Group")
        name = str(g.get("name") or "Group")
        stats.append({"name": name, "objects": len(mine), "listed": len(g.get("ids", []))})
        cname = g.get("collection") or (PREFIX + name)
        coll = bpy.data.collections.new(cname)
        coll["xray_group"] = 1
        scene.collection.children.link(coll)
        out["group:" + name] = coll
        mat = None
        if mine and any(st.get(k) is not None for k in GROUP_MATERIAL_KEYS):
            translucent = (st.get("opacity") is not None and float(st["opacity"]) < 0.999) or (st.get("opacity") is None and any(it["alpha"] < 0.999 for it in mine))
            try:
                mat = group_material(name, st, translucent, clip)
            except Exception as exc:
                note("group %s: material not made: %s" % (name, exc))
        for it in mine:
            obj = it["el"]["obj"]
            try:
                coll.objects.link(obj)
            except Exception:
                pass
            if mat is not None and obj.data is not None:
                if len(obj.material_slots) == 0:
                    obj.data.materials.append(mat)
                else:
                    for slot in obj.material_slots:
                        slot.link = "OBJECT"
                        slot.material = mat
            if st.get("cast_shadows") is not None and hasattr(obj, "visible_shadow"):
                obj.visible_shadow = bool(st["cast_shadows"])
            if st.get("visible_in_render") is not None:
                obj.hide_render = not st["visible_in_render"]
            if st.get("visible_in_viewport") is not None:
                obj.hide_viewport = not st["visible_in_viewport"]
            if st.get("show_in_front") is not None:
                set_attr(obj, "show_in_front", bool(st["show_in_front"]), "show in front")
            if st.get("holdout") is not None:
                set_attr(obj, "is_holdout", bool(st["holdout"]), "holdout")
            if st.get("pass_index") is not None:
                obj.pass_index = int(st["pass_index"])
                pass_index_used = True
            if st.get("wireframe") is not None:
                set_attr(obj, "display_type", "WIRE" if st["wireframe"] else "TEXTURED", "wireframe display")
                set_attr(obj, "show_wire", bool(st["wireframe"]))
    if pass_index_used:
        for vl in scene.view_layers:
            set_attr(vl, "use_pass_object_index", True, "object index pass")
    RUN_STATS["groups"] = stats
    return out


def group_lines():
    """Freestyle line sets for the groups that ask for a wireframe (an outline in the render)."""
    lines = []
    for g in GROUPS:
        if g.get("enabled", True) and (g.get("settings") or {}).get("wireframe"):
            lines.append({"name": "Outline_" + str(g.get("name")), "scope": "group:" + str(g.get("name")), "color": [0.07, 0.09, 0.12], "alpha": 1.0, "thickness": 1.5, "crease": False})
    return lines


# ---------------------------------------------------------------------------------------------------------------
# 6. world, light, camera, render settings
# ---------------------------------------------------------------------------------------------------------------
def setup_world(scene):
    w = STYLE["world"]
    world = bpy.data.worlds.new(PREFIX + "World")
    quiet(setattr, world, "use_nodes", True)
    nt = world.node_tree
    nt.nodes.clear()
    out = nd(nt, "ShaderNodeOutputWorld", 600, 0)
    bg = nd(nt, "ShaderNodeBackground", 400, 0)
    bg.inputs["Strength"].default_value = w["strength"]
    if w["mode"] == "gradient":
        tc = nd(nt, "ShaderNodeTexCoord", -600, 0)
        sep = nd(nt, "ShaderNodeSeparateXYZ", -400, 0)
        link(nt, tc.outputs["Generated"], sep.inputs[0])
        rng = nd(nt, "ShaderNodeMapRange", -200, 0)
        rng.inputs["From Min"].default_value = 0.0
        rng.inputs["From Max"].default_value = 1.0
        link(nt, sep.outputs["Z"], rng.inputs["Value"])
        mix = nd(nt, "ShaderNodeMix", 100, 0)
        mix.data_type = "RGBA"
        link(nt, rng.outputs["Result"], mix.inputs["Factor"])
        mix.inputs[6].default_value = rgba(w["bottom"])
        mix.inputs[7].default_value = rgba(w["top"])
        link(nt, mix.outputs[2], bg.inputs["Color"])
    else:
        bg.inputs["Color"].default_value = rgba(w["bottom"])
    ls = w.get("light_strength")
    if ls is not None and abs(float(ls) - float(w["strength"])) > 1e-6:
        # What the camera sees of the sky is its colour at full strength; what the sky lights is as strong as the viewer's hemisphere light
        # (a surface lit by the sky shows base * strength, the viewer shows base * hemisphere intensity).
        dim = nd(nt, "ShaderNodeBackground", 400, -200)
        dim.inputs["Strength"].default_value = float(ls)
        if w["mode"] == "gradient":
            link(nt, mix.outputs[2], dim.inputs["Color"])
        else:
            dim.inputs["Color"].default_value = rgba(w["bottom"])
        lp = nd(nt, "ShaderNodeLightPath", 200, -350)
        mx = nd(nt, "ShaderNodeMixShader", 600, -100)
        link(nt, lp.outputs["Is Camera Ray"], mx.inputs[0])
        link(nt, dim.outputs[0], mx.inputs[1])
        link(nt, bg.outputs[0], mx.inputs[2])
        out.location = (800, 0)
        link(nt, mx.outputs[0], out.inputs["Surface"])
    else:
        link(nt, bg.outputs[0], out.inputs["Surface"])
    scene.world = world


def setup_light(scene):
    spec = STYLE["light"]
    if not spec["sun"]:
        return
    data = bpy.data.lights.new(PREFIX + "Sun", "SUN")
    data.energy = spec["sun"]
    data.color = lin(spec["color"])
    set_attr(data, "angle", math.radians(spec.get("angle_deg", 8.0)))
    obj = bpy.data.objects.new(PREFIX + "Sun", data)
    scene.collection.objects.link(obj)
    d = Vector(spec["direction"])  # direction the light travels
    obj.rotation_euler = d.to_track_quat("-Z", "Y").to_euler()


def fix_origin_shift(loc, tgt, elements, U):
    """A Bonsai script run on a GLB (or the other way round) puts the camera one origin shift away from the model. The script knows where the model should be
    (SCENE["model_bounds"], in the frame it was made for); when the matched elements are not there but are once moved by the shift, move the camera and say so."""
    pts = []
    for e in elements:
        try:
            pts.extend(e["obj"].matrix_world @ Vector(c) for c in e["obj"].bound_box)
        except Exception:
            continue
    shift = SCENE.get("origin_shift_ifc")
    mb = SCENE.get("model_bounds")
    if not pts or not shift or not any(shift) or not mb:
        return loc, tgt
    lo = Vector([min(p[i] for p in pts) for i in range(3)])
    hi = Vector([max(p[i] for p in pts) for i in range(3)])
    centre = (lo + hi) * 0.5
    diag = (hi - lo).length
    want = Vector([(mb[i] + mb[i + 3]) * 0.5 * U for i in range(3)])
    if (want - centre).length <= diag * 0.1:
        return loc, tgt
    off = Vector([c * U for c in shift])
    for sign, name in ((-1.0, "glTF"), (1.0, "Bonsai")):
        if (want + off * sign - centre).length <= diag * 0.1:
            note("the model was not where the script expected it; moved the camera by the model origin shift (the script was made for the %s side, this scene looks like %s). "
                 "Pick the matching 'Blender side' in the export dialog to avoid this." % ("Bonsai" if sign < 0 else "glTF", name))
            return loc + off * sign, tgt + off * sign
    return loc, tgt


def setup_camera(scene, elements=()):
    cam_spec = SCENE.get("camera")
    if not cam_spec:
        return None
    U = unit_scale()
    if SCENE.get("keep_camera") and scene.camera is not None:
        note("the scene camera %s was kept (SCENE[\"keep_camera\"]); the exported camera was not made" % scene.camera.name)
        return scene.camera
    data = bpy.data.cameras.new(PREFIX + "Camera")
    obj = bpy.data.objects.new(PREFIX + "Camera", data)
    scene.collection.objects.link(obj)
    loc = Vector([c * U for c in cam_spec["location"]])
    tgt = Vector([c * U for c in cam_spec["target"]])
    loc, tgt = fix_origin_shift(loc, tgt, elements, U)
    obj.location = loc
    obj.rotation_euler = (tgt - loc).to_track_quat("-Z", "Y").to_euler()
    data.sensor_fit = "VERTICAL"
    if cam_spec.get("ortho_height"):
        data.type = "ORTHO"
        data.ortho_scale = cam_spec["ortho_height"] * U
    else:
        data.angle = math.radians(cam_spec["fov_y_deg"])  # sensor_fit VERTICAL: the angle is the vertical field of view
    dist = (tgt - loc).length
    data.clip_start = max(0.01 * U, dist * 0.002)
    data.clip_end = max(1000.0 * U, dist * 20)
    dof = STYLE["post"]["dof"]
    if dof:
        data.dof.use_dof = True
        data.dof.focus_distance = dist
        data.dof.aperture_fstop = dof["fstop"]
    scene.camera = obj
    return obj


def setup_render(scene):
    r = STYLE["render"]
    r = dict(r, samples=int(r["samples"]), resolution=[int(r["resolution"][0]), int(r["resolution"][1])])
    ids = [e.identifier for e in bpy.types.RenderSettings.bl_rna.properties["engine"].enum_items]
    if r["engine"] == "CYCLES":
        engine = "CYCLES" if "CYCLES" in ids else None
    else:
        engine = next((e for e in ("BLENDER_EEVEE_NEXT", "BLENDER_EEVEE") if e in ids), None)
    if engine is None:
        note("render engine %s is not available in this Blender; the engine was left as it is" % r["engine"])
    else:
        scene.render.engine = engine
    if scene.render.engine == "CYCLES":
        scene.cycles.samples = r["samples"]
        set_attr(scene.cycles, "device", "CPU")
        set_attr(scene.cycles, "use_denoising", False)
        set_attr(scene.cycles, "max_bounces", 8)
        set_attr(scene.cycles, "transparent_max_bounces", 64, "Cycles transparent bounces")
    else:
        set_attr(scene.eevee, "taa_render_samples", r["samples"])
        set_attr(scene.eevee, "taa_samples", min(r["samples"], 32))
    if SCENE.get("camera"):
        scene.render.resolution_x, scene.render.resolution_y = r["resolution"]
        scene.render.resolution_percentage = 100
    scene.render.film_transparent = False
    vs = scene.view_settings
    try:
        vs.view_transform = STYLE["view_transform"]
    except Exception as exc:
        note("view transform %s not available (%s)" % (STYLE["view_transform"], exc))
    try:
        vs.look = "None"
    except Exception:
        pass
    vs.exposure = STYLE["exposure"]
    vs.gamma = 1.0
    if STYLE["post"]["ao"] and scene.render.engine != "CYCLES":
        if not set_attr(scene.eevee, "use_gtao", True):
            # EEVEE Next: ambient occlusion comes from the horizon scan (fast GI)
            set_attr(scene.eevee, "use_raytracing", True)
            set_attr(scene.eevee, "fast_gi_distance", STYLE["post"]["ao"]["radius"] * unit_scale())
    if scene.render.engine != "CYCLES" and STYLE["render"].get("soft_shadows", True):
        set_attr(scene.eevee, "use_shadows", True)


# ---------------------------------------------------------------------------------------------------------------
# 7. Freestyle: edges, glow outline, occluder edges, hidden outline
# ---------------------------------------------------------------------------------------------------------------
def setup_edges(scene, colls, lines=None):
    ed = STYLE["edges"]
    lines = ed["lines"] if lines is None else lines
    if not lines:
        return
    try:
        scene.render.use_freestyle = True
        for vl in scene.view_layers:
            vl.use_freestyle = True
            fs = vl.freestyle_settings
            fs.as_render_pass = False
            for other in fs.linesets:  # a default "LineSet" (black, 3 px, every crease and contour) would black the model out: only XRAY_ line sets render
                if other.linestyle is None:  # a view layer can carry one with no line style (4.2); Freestyle fails on it even when it is off
                    other.linestyle = bpy.data.linestyles.new("LineStyle")
                if not other.name.startswith(PREFIX) and other.show_render:
                    other.show_render = False
                    off = list(scene.get("xray_linesets_off", []))
                    off.append("%s/%s" % (vl.name, other.name))
                    scene["xray_linesets_off"] = off
            try:
                fs.crease_angle = math.radians(STYLE["edges"].get("crease_angle_deg", 100))
            except Exception:
                pass
            for spec in lines:
                lset = fs.linesets.new(PREFIX + spec["name"])
                lset.select_by_visibility = True
                lset.select_by_edge_types = True
                lset.select_silhouette = True
                lset.select_border = True
                lset.select_crease = bool(spec.get("crease", False))
                lset.select_contour = False
                lset.select_external_contour = True
                set_attr(lset, "select_by_image_border", False)
                if spec.get("hidden"):
                    lset.visibility = "RANGE"
                    lset.qi_start = 1
                    lset.qi_end = 100
                else:
                    lset.visibility = "VISIBLE"
                coll = colls.get(spec["scope"]) if spec.get("scope") in colls else None
                if coll is not None:
                    lset.select_by_collection = True
                    lset.collection = coll
                ls = bpy.data.linestyles.new(PREFIX + spec["name"])
                ls.color = lin(spec["color"])
                ls.alpha = spec["alpha"]
                ls.thickness = spec["thickness"] * (0.5 + float(scene.render.resolution_x) / 1280.0)  # about 1 px at 640 wide, 2 px at 1920
                set_attr(ls, "use_dashed_line", bool(spec.get("dashed")))
                if spec.get("dashed"):
                    ls.dash1 = 6
                    ls.gap1 = 5
                lset.linestyle = ls
        RUN_STATS["freestyle_linesets"] = RUN_STATS.get("freestyle_linesets", 0) + len(lines)
    except Exception as exc:
        note("Freestyle edges not set up: %s" % exc)


# ---------------------------------------------------------------------------------------------------------------
# 7b. focus in front: the focus rendered alone in a second scene (film transparent) and composited over the picture
# ---------------------------------------------------------------------------------------------------------------
SYNC_NAME = "xray_sync_focus_scene"   # the render_pre handler below has this name


def drop_sync_handler():
    for h in list(bpy.app.handlers.render_pre):
        if getattr(h, "__name__", "") == SYNC_NAME:
            bpy.app.handlers.render_pre.remove(h)


FOCUS_LAYER = PREFIX + "FocusLayer"


def sync_focus_scene(main=None):
    """Kept for scripts of an earlier version that made a second scene; nothing to copy now (the focus layer is in the main scene)."""
    return None


def xray_sync_focus_scene(scene, *args):
    return None


def setup_focus_front(scene, colls):
    """A second view layer XRAY_FocusLayer of the SAME scene that sees only the XRAY_Focus collection: the focus is never hidden by anything. One
    render job draws both layers, so the still is the same every time (a second scene was a second render on its own GPU context, which headless
    EEVEE of Blender 4.2 sometimes failed, and the focus then went missing). Returns the layer, or None."""
    if not STYLE.get("focus_front") or is_imaging():
        return None
    if not colls["focus"].objects:
        note("focus in front: no focus elements, nothing to draw in front")
        return None
    # Elements sitting directly in the scene collection (a GLB import) cannot be excluded per layer: they are linked in the XRAY_ collections too,
    # so take them out of the root (put back by the next run) and the layer can exclude every other collection.
    for coll in colls.values():
        for obj in list(coll.objects):
            if obj.name in scene.collection.objects:
                scene.collection.objects.unlink(obj)
                obj["xray_root"] = 1
    vl = scene.view_layers.new(FOCUS_LAYER)
    vl.use_pass_z = True

    def walk(lc):
        for child in lc.children:
            if child.collection is colls["focus"]:
                continue
            if colls["focus"].name in child.collection.children:
                walk(child)  # a parent of the focus collection stays included, its other children do not
                continue
            child.exclude = True

    walk(vl.layer_collection)
    RUN_STATS["focus_layer"] = vl.name
    return vl


# ---------------------------------------------------------------------------------------------------------------
# 8. compositor: bloom (glare), vignette
# ---------------------------------------------------------------------------------------------------------------
def scene_compositor_group(scene):
    return quiet(getattr, scene, "compositing_node_group", None)


def remove_compositor_nodes(scene):
    tree = scene_compositor_group(scene)
    if tree is None:
        tree = getattr(scene, "node_tree", None)
    if tree is None:
        return
    removed = False
    for n in list(tree.nodes):
        if n.name.startswith(PREFIX) or n.label.startswith(PREFIX):
            tree.nodes.remove(n)
            removed = True
    if removed:  # put the plain Render Layers -> output link back
        rl = next((n for n in tree.nodes if n.bl_idname == "CompositorNodeRLayers"), None)
        out = next((n for n in tree.nodes if n.bl_idname in ("CompositorNodeComposite", "NodeGroupOutput")), None)
        if rl is not None and out is not None and len(out.inputs) and not out.inputs[0].is_linked:
            tree.links.new(rl.outputs["Image"], out.inputs[0])


def comp_set(node, socket_name, prop_name, value):
    """A compositor setting: an input socket (Blender 5.0 and later) or a node property (4.x)."""
    if socket_name and socket_name in node.inputs and hasattr(node.inputs[socket_name], "default_value"):
        try:
            node.inputs[socket_name].default_value = value
            return True
        except Exception as exc:
            note("compositor %s.%s: %s" % (node.bl_idname, socket_name, exc))
            return False
    if prop_name and hasattr(node, prop_name):
        try:
            setattr(node, prop_name, value)
            return True
        except Exception as exc:
            note("compositor %s.%s: %s" % (node.bl_idname, prop_name, exc))
            return False
    return False


def setup_compositor(scene, fscene=None):
    post = STYLE["post"]
    bloom, vig = post["bloom"], post["vignette"]
    if not (bloom or vig or fscene is not None):
        return
    try:
        five = quiet(hasattr, scene, "compositing_node_group") and not hasattr(scene, "node_tree")
        if five:
            tree = scene_compositor_group(scene)
            if tree is None:
                tree = bpy.data.node_groups.new(PREFIX + "Compositor", "CompositorNodeTree")
                quiet(setattr, scene, "compositing_node_group", tree)
            out_node = next((n for n in tree.nodes if n.bl_idname == "NodeGroupOutput"), None)
            if out_node is None:
                tree.interface.new_socket(name="Image", in_out="OUTPUT", socket_type="NodeSocketColor")
                out_node = tree.nodes.new("NodeGroupOutput")
            out_in = out_node.inputs[0]
        else:
            quiet(setattr, scene, "use_nodes", True)
            tree = scene.node_tree
            out_node = next((n for n in tree.nodes if n.bl_idname == "CompositorNodeComposite"), None) or tree.nodes.new("CompositorNodeComposite")
            out_in = out_node.inputs["Image"]
        rl = next((n for n in tree.nodes if n.bl_idname == "CompositorNodeRLayers" and not n.name.startswith(PREFIX)), None) or tree.nodes.new("CompositorNodeRLayers")
        rl.location = (-400, 0)
        out_node.location = (1000, 0)
        last = rl.outputs["Image"]
        x = -100
        if fscene is not None:  # focus in front: the focus layer alone, over the picture (its mask: where the depth is finite)
            main_layer = scene.view_layers[0].name
            rl.layer = main_layer
            rl2 = tree.nodes.new("CompositorNodeRLayers")
            rl2.name = rl2.label = PREFIX + "FocusLayer"
            rl2.scene = scene
            rl2.layer = fscene.name
            rl2.location = (-400, -400)
            msk = tree.nodes.new("ShaderNodeMath" if five else "CompositorNodeMath")
            msk.name = msk.label = PREFIX + "FocusMask"
            msk.operation = "LESS_THAN"
            msk.location = (-150, -550)
            depth_out = rl2.outputs.get("Depth") or rl2.outputs.get("Z")
            tree.links.new(depth_out, msk.inputs[0])
            # the sky has the camera's far distance as its depth in 4.x and 1e10 in 5.x
            far = float(scene.camera.data.clip_end) if scene.camera is not None and scene.camera.data is not None else 1.0e3
            msk.inputs[1].default_value = min(far * 0.99, 1.0e6)
            if five:
                over = tree.nodes.new("ShaderNodeMix")
                over.data_type = "RGBA"
                over.name = over.label = PREFIX + "FocusOver"
                over.location = (x, -150)
                tree.links.new(msk.outputs[0], over.inputs[0])
                tree.links.new(last, over.inputs[6])
                tree.links.new(rl2.outputs["Image"], over.inputs[7])
                last = over.outputs[2]
            else:
                over = tree.nodes.new("CompositorNodeMixRGB")
                over.blend_type = "MIX"
                over.name = over.label = PREFIX + "FocusOver"
                over.location = (x, -150)
                tree.links.new(msk.outputs[0], over.inputs[0])
                tree.links.new(last, over.inputs[1])
                tree.links.new(rl2.outputs["Image"], over.inputs[2])
                last = over.outputs[0]
            x += 300
        if bloom:
            g = tree.nodes.new("CompositorNodeGlare")
            g.name = g.label = PREFIX + "Bloom"
            g.location = (x, 0)
            if "Type" in g.inputs:  # 5.x: menu sockets
                for want in ("Bloom", "Fog Glow"):
                    try:
                        g.inputs["Type"].default_value = want
                        break
                    except Exception:
                        continue
                comp_set(g, "Quality", None, "High")
                comp_set(g, "Size", None, min(1.0, bloom["size"] / 9.0))
                comp_set(g, "Strength", None, bloom["strength"])
            else:  # 4.x: node properties
                types = [i.identifier for i in g.bl_rna.properties["glare_type"].enum_items]
                for want in ("BLOOM", "FOG_GLOW"):
                    if want in types:
                        g.glare_type = want
                        break
                comp_set(g, None, "quality", "HIGH")
                comp_set(g, None, "size", int(bloom["size"]))
                # 4.x Glare "mix": -1 the picture only, 0 an even mix, 1 the glare only; the viewer adds a little glare (strength 0.175 -> -0.7)
                comp_set(g, None, "mix", max(-1.0, min(1.0, -1.0 + bloom["strength"] * 1.7)))
            comp_set(g, "Threshold", "threshold", bloom["threshold"])
            tree.links.new(last, g.inputs["Image"])
            last = g.outputs["Image"]
            x += 300
        if vig:
            last = vignette_nodes(tree, last, x, vig, five)
        tree.links.new(last, out_in)
        RUN_STATS["compositor"] = "group" if five else "node_tree"
    except Exception as exc:
        note("compositor effects (bloom, vignette) not set up in Blender %s: %s" % (bpy.app.version_string, exc))


def vignette_nodes(tree, last, x, vig, five):
    """Darken the corners: an ellipse mask, blurred, multiplied into the picture by the darkness. Nodes that exist in 4.2 to 5.x."""
    mask = tree.nodes.new("CompositorNodeEllipseMask")
    mask.name = mask.label = PREFIX + "VignetteMask"
    mask.location = (x, -300)
    if five:
        comp_set(mask, "Size", None, (0.95, 0.95))
    else:
        comp_set(mask, None, "width", 0.95)
        comp_set(mask, None, "height", 0.95)
    blur = tree.nodes.new("CompositorNodeBlur")
    blur.name = blur.label = PREFIX + "VignetteBlur"
    blur.location = (x + 250, -300)
    res = max(scene_res_x(), 64)
    if five:
        comp_set(blur, "Size", None, (res * 0.12, res * 0.12))
        comp_set(blur, "Type", None, "Gaussian")
    else:
        comp_set(blur, None, "filter_type", "FAST_GAUSS")
        comp_set(blur, None, "use_relative", False)
        comp_set(blur, None, "size_x", int(res * 0.2))
        comp_set(blur, None, "size_y", int(res * 0.2))
    tree.links.new(mask.outputs[0], blur.inputs[0])
    if five:
        mix = tree.nodes.new("ShaderNodeMix")
        mix.data_type = "RGBA"
        mix.blend_type = "MULTIPLY"
        mix.inputs[0].default_value = vig["darkness"]
        tree.links.new(last, mix.inputs[6])
        tree.links.new(blur.outputs[0], mix.inputs[7])
        result = mix.outputs[2]
    else:
        mix = tree.nodes.new("CompositorNodeMixRGB")
        mix.blend_type = "MULTIPLY"
        mix.inputs[0].default_value = vig["darkness"]
        tree.links.new(last, mix.inputs[1])
        tree.links.new(blur.outputs[0], mix.inputs[2])
        result = mix.outputs[0]
    mix.name = mix.label = PREFIX + "VignetteMix"
    mix.location = (x + 550, 0)
    return result


def scene_res_x():
    return bpy.context.scene.render.resolution_x


# ---------------------------------------------------------------------------------------------------------------
# 9. main
# ---------------------------------------------------------------------------------------------------------------
def main():
    scene = bpy.context.scene
    try:
        _UNIT[0] = 1.0 / scene.unit_settings.scale_length if scene.unit_settings.scale_length > 0 else 1.0
    except Exception:
        _UNIT[0] = 1.0
    print("X-ray style '%s' (%s) for Blender %s" % (STYLE["name"], STYLE["look"], bpy.app.version_string))
    clear_previous(scene)
    _GROUPS.clear()
    elements = find_elements(scene)
    if not elements:
        note("no IFC elements found in this scene; the world, camera and render settings were still applied. "
             "Open the IFC with Bonsai or import the GLB made by tools/ifc2glb.py first")
    look = read_look()
    items = build_plan(elements, look)
    cam = setup_camera(scene, elements) if SCENE.get("camera") else (scene.camera if SCENE.get("keep_camera") else None)
    RUN_STATS["occluders"] = STYLE.get("occluders", "exported")
    if STYLE.get("occluders") == "recompute" and STYLE["roles"]["context"]["shader"] == "ghost" and not is_imaging():
        RUN_STATS["recomputed"] = recompute_occluders(scene, items, look)
    colls = apply_plan(scene, items)
    gcolls = apply_groups(scene, items) if GROUPS else {}
    setup_world(scene)
    setup_light(scene)
    setup_render(scene)
    fscene = setup_focus_front(scene, colls)
    glines = group_lines()
    setup_edges(scene, dict(colls, **gcolls), (STYLE["edges"]["lines"] + glines) if glines else None)
    setup_compositor(scene, fscene)
    RUN_STATS["elements"] = len(elements)
    RUN_STATS["focus_front"] = fscene is not None
    gids = {e["gid"] for e in elements if e["gid"]}
    wanted = set(ELEMENTS["role_ids"].get("focus", [])) | set(ELEMENTS["hidden_ids"]) | set(ELEMENTS["tints"].keys())
    if look is not None:
        wanted |= {g for g, v in look["by"].items() if v[2] in ("f", "h")}
    missing = sorted(wanted - gids)
    RUN_STATS["listed_ids"] = len(wanted)
    RUN_STATS["listed_unmatched"] = len(missing)
    report(elements, missing, cam)
    if RENDER_OUTPUT:
        scene.render.filepath = RENDER_OUTPUT
        bpy.ops.render.render(write_still=True)
        print("rendered to", RENDER_OUTPUT)


def report(elements, missing, cam):
    print("-" * 72)
    print("elements matched: %d (by Bonsai API %d, by custom property %d, by name %d)" % (
        len(elements), RUN_STATS["resolved_by"]["bonsai"], RUN_STATS["resolved_by"]["property"], RUN_STATS["resolved_by"]["name"]))
    print("roles: %s; materials made: %d (variants of the objects' own: %d); ghosted: %d; hidden: %d" % (
        RUN_STATS["by_role"], RUN_STATS["materials"], RUN_STATS["variants"], RUN_STATS["ghosted"], RUN_STATS["hidden"]))
    if RUN_STATS.get("groups"):
        print("groups: %s" % ", ".join("%s %d" % (g["name"], g["objects"]) for g in RUN_STATS["groups"]))
    rays = RUN_STATS.get("rays")
    print("opacities: %s%s; focus in front: %s" % (RUN_STATS["occluders"], (" (%d rays from %d sample points)" % (rays, RUN_STATS.get("samples", 0))) if rays else "",
                                                  "yes" if RUN_STATS.get("focus_front") else "no"))
    if RUN_STATS["listed_ids"]:
        print("listed GlobalIds (focus, hidden, tinted): %d, not found in this scene: %d" % (RUN_STATS["listed_ids"], RUN_STATS["listed_unmatched"]))
        if missing:
            print("  first not found:", ", ".join(missing[:8]))
    if cam is not None:
        print("camera: %s (units per metre %.4g)" % (cam.name, unit_scale()))
    not_mapped = list(STYLE["not_mapped"]) + RUN_NOTES
    if not_mapped:
        print("not mapped here:")
        for line in not_mapped:
            print("  - " + line)
    print("-" * 72)


main()
