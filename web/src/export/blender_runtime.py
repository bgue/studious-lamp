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


# ---------------------------------------------------------------------------------------------------------------
# 1. clean up what an earlier run made, so running the script twice leaves one copy
# ---------------------------------------------------------------------------------------------------------------
def clear_previous(scene):
    n_obj = 0
    for obj in list(bpy.data.objects):
        if obj.name.startswith(PREFIX) and obj.type in ("CAMERA", "LIGHT"):
            bpy.data.objects.remove(obj, do_unlink=True)
    for obj in list(scene.objects):
        orig = obj.get("xray_orig")
        if orig is None:
            continue
        n_obj += 1
        try:
            restore_object(obj, orig)
        except Exception as exc:
            note("could not restore %s: %s" % (obj.name, exc))
        for key in ("xray_orig", "xray_role"):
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
        if coll.name.startswith(PREFIX):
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
def shade_ghost(color, opacity, desat):
    """The viewer's ghost colour: desaturate toward a cool grey that keeps the luminance, then a slate ink tint."""
    t = 1.0 - opacity
    lum = 0.299 * color[0] + 0.587 * color[1] + 0.114 * color[2]
    cool = [min(1, lum * 0.92), min(1, lum * 0.97 + 0.01), min(1, lum * 1.06 + 0.03)]
    base = mixc(color, cool, desat * t)
    fill = mixc(base, STYLE["ink"], t * STYLE["ghost_fill_ink"])
    rim = mixc(base, STYLE["ink"], t * (STYLE["ghost_fill_ink"] + STYLE["ghost_rim_ink"]))
    return fill, rim


def finish_material(mat, nt, surface, role_spec, clip, ao_color_socket=None):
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
    translucent = role_spec["opacity"] < 0.999 or role_spec["shader"] in ("radiograph_tissue", "radiograph_bone", "mri")
    set_render_method(mat, blended=translucent)
    set_attr(mat, "use_backface_culling", False)
    if translucent:
        set_attr(mat, "show_transparent_back", True)
    mat.diffuse_color = rgba(role_spec.get("viewport_color", (0.8, 0.8, 0.8)))


def principled(nt, color, roughness, metallic, opacity=1.0, emission=None, emission_strength=0.0, x=0, y=0, ao=None):
    bsdf = nd(nt, "ShaderNodeBsdfPrincipled", x, y)
    base = sock(bsdf, "Base Color")
    if ao:
        aon = nd(nt, "ShaderNodeAmbientOcclusion", x - 250, y + 100)
        aon.inputs["Color"].default_value = rgba(color)
        aon.inputs["Distance"].default_value = ao["radius"] * unit_scale()
        link(nt, aon.outputs["Color"], base)
    else:
        base.default_value = rgba(color)
    sock(bsdf, "Roughness").default_value = roughness
    sock(bsdf, "Metallic").default_value = metallic
    sock(bsdf, "Alpha").default_value = opacity
    if emission is not None:
        sock(bsdf, "Emission Color", "Emission").default_value = rgba(emission)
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


def build_material(role, spec, color, density, clip, tint=None):
    """One material for (role, colour). spec = STYLE["roles"][role]."""
    shader = spec["shader"]
    name = "%s%s_%s" % (PREFIX, role, hexkey(color))
    if shader.startswith("radiograph") or shader == "mri":
        name = "%s%s_%s_d%02d" % (PREFIX, role, shader.split("_")[-1], int(round(density * 20)))
    mat, nt = new_tree_material(name)
    ao = STYLE["post"]["ao"] if STYLE["post"]["ao"] and shader in ("principled", "ghost", "glow") else None
    if shader == "principled":
        surf = principled(nt, color, spec["roughness"], spec["metallic"], 1.0, ao=ao)
    elif shader == "glow":
        surf = principled(nt, color, spec["roughness"], spec["metallic"], 1.0, emission=color, emission_strength=spec["emission"], ao=ao)
    elif shader == "ghost":
        fill, rim_c = shade_ghost(color, spec["opacity"], spec["desaturate"])
        fres = nd(nt, "ShaderNodeFresnel", -450, 150)
        fres.inputs["IOR"].default_value = 1.6
        mixer = nd(nt, "ShaderNodeMix", -250, 150)
        mixer.data_type = "RGBA"
        link(nt, fres.outputs[0], mixer.inputs["Factor"])
        mixer.inputs[6].default_value = rgba(fill)
        mixer.inputs[7].default_value = rgba(rim_c)
        bsdf = principled(nt, fill, spec["roughness"], spec["metallic"], spec["opacity"], ao=None)
        link(nt, mixer.outputs[2], sock(bsdf, "Base Color"))
        surf = bsdf
    elif shader in ("radiograph_tissue", "radiograph_bone", "mri"):
        surf = imaging_surface(nt, shader, spec, density, role, clip)
    else:
        surf = principled(nt, color, 0.5, 0.0)
    if hasattr(surf, "outputs"):
        surf = surf.outputs[0]
    spec_c = dict(spec)
    spec_c["viewport_color"] = color
    finish_material(mat, nt, surf, spec_c, clip)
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
    orig = {"slots": slots, "added": added,
            "hide_render": obj.hide_render, "hide_viewport": obj.hide_viewport, "hide": obj.hide_get() if obj.name in bpy.context.view_layer.objects else False}
    if hasattr(obj, "visible_shadow"):
        orig["shadow"] = obj.visible_shadow
    obj["xray_orig"] = orig


def assign_material(obj, mat):
    if obj.data is None:
        return
    if len(obj.material_slots) == 0:
        obj.data.materials.append(mat)
        return
    for slot in obj.material_slots:
        slot.link = "OBJECT"
        slot.material = mat


def apply_materials(scene, elements):
    roles = STYLE["roles"]
    id_roles = {}
    for role, ids in ELEMENTS["role_ids"].items():
        for gid in ids:
            id_roles[gid] = role
    hidden_ids = set(ELEMENTS["hidden_ids"])
    tints = ELEMENTS["tints"]
    clip = clip_group()
    RUN_STATS["clip_group"] = clip.name if clip else None
    cache = {}
    counts = {"focus": 0, "context": 0, "other": 0}
    hidden = 0
    colls = {r: bpy.data.collections.new(PREFIX + r.capitalize()) for r in roles}
    for coll in colls.values():
        scene.collection.children.link(coll)
    for el in elements:
        obj = el["obj"]
        info = class_info(el["cls"]) or {}
        role = role_of(el, id_roles)
        spec = roles[role]
        gid = el["gid"]
        color = tints.get(gid) if gid in tints else info.get("color", [0.75, 0.75, 0.78])
        density = info.get("density", 0.7)
        hide = (gid in hidden_ids) or bool(info.get("hidden")) or bool(spec.get("hide"))
        added = len(obj.material_slots) == 0
        remember_object(obj, added)
        obj["xray_role"] = role
        key = (role, hexkey(color), round(density * 20)) if spec["shader"] in ("principled", "ghost", "glow") else (role, round(density * 20))
        if spec["shader"].startswith("radiograph") or spec["shader"] == "mri":
            key = (role, round(density * 20))
        mat = cache.get(key)
        if mat is None:
            mat = build_material(role, spec, color, density, clip)
            cache[key] = mat
        assign_material(obj, mat)
        if hasattr(obj, "visible_shadow"):
            obj.visible_shadow = bool(spec["shadows"])
        if hide:
            obj.hide_render = True
            obj.hide_viewport = True
            hidden += 1
        counts[role] = counts.get(role, 0) + 1
        try:
            colls[role].objects.link(obj)
        except Exception:
            pass
    RUN_STATS["by_role"] = counts
    RUN_STATS["hidden"] = hidden
    RUN_STATS["materials"] = len(cache)
    return colls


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
    """A Bonsai script run on a GLB (or the other way round) puts the camera one origin shift away from the model. When the target is outside the
    matched elements but inside them once moved by the shift, move the camera and say so."""
    pts = []
    for e in elements:
        try:
            pts.extend(e["obj"].matrix_world @ Vector(c) for c in e["obj"].bound_box)
        except Exception:
            continue
    shift = SCENE.get("origin_shift_ifc")
    if not pts or not shift or not any(shift):
        return loc, tgt
    lo = Vector([min(p[i] for p in pts) for i in range(3)])
    hi = Vector([max(p[i] for p in pts) for i in range(3)])
    centre = (lo + hi) * 0.5
    diag = (hi - lo).length
    if (tgt - centre).length <= diag * 0.1:
        return loc, tgt
    off = Vector([c * U for c in shift])
    for sign, want in ((-1.0, "glTF"), (1.0, "Bonsai")):
        if (tgt + off * sign - centre).length <= diag * 0.15:
            note("the camera target was away from the model; moved the camera by the model origin shift (the script was made for the %s side, this scene looks like %s). "
                 "Pick the matching 'Blender side' in the export dialog to avoid this." % ("Bonsai" if sign < 0 else "glTF", want))
            return loc + off * sign, tgt + off * sign
    return loc, tgt


def setup_camera(scene, elements=()):
    cam_spec = SCENE.get("camera")
    if not cam_spec:
        return None
    U = unit_scale()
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
def setup_edges(scene, colls):
    ed = STYLE["edges"]
    if not ed["lines"]:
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
            for spec in ed["lines"]:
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
        RUN_STATS["freestyle_linesets"] = len(ed["lines"])
    except Exception as exc:
        note("Freestyle edges not set up: %s" % exc)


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


def setup_compositor(scene):
    post = STYLE["post"]
    bloom, vig = post["bloom"], post["vignette"]
    if not (bloom or vig):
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
        rl = next((n for n in tree.nodes if n.bl_idname == "CompositorNodeRLayers"), None) or tree.nodes.new("CompositorNodeRLayers")
        rl.location = (-400, 0)
        out_node.location = (1000, 0)
        last = rl.outputs["Image"]
        x = -100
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
    elements = find_elements(scene)
    if not elements:
        note("no IFC elements found in this scene; the world, camera and render settings were still applied. "
             "Open the IFC with Bonsai or import the GLB made by tools/ifc2glb.py first")
    colls = apply_materials(scene, elements)
    setup_world(scene)
    setup_light(scene)
    cam = setup_camera(scene, elements) if SCENE.get("camera") else None
    setup_render(scene)
    setup_edges(scene, colls)
    setup_compositor(scene)
    RUN_STATS["elements"] = len(elements)
    gids = {e["gid"] for e in elements if e["gid"]}
    wanted = set(ELEMENTS["role_ids"].get("focus", [])) | set(ELEMENTS["hidden_ids"]) | set(ELEMENTS["tints"].keys())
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
    print("roles: %s; materials made: %d; hidden: %d" % (RUN_STATS["by_role"], RUN_STATS["materials"], RUN_STATS["hidden"]))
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
