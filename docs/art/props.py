"""What the story pictures need on top of kit.py: polished solids, a cookie that breaks, rings of light, sugar,
sprouts, golden storms, lights, and the finish (bloom, film look, type, melting into the page)."""

import math
import os
import sys

import bpy
import numpy as np
from mathutils import Matrix, Vector

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import kit

PAGE = {"dark": (0x0D, 0x11, 0x17), "light": (0xFF, 0xFF, 0xFF)}
INK = {"dark": (0xFF, 0xFF, 0xFF), "light": (0x1D, 0x1D, 0x1F)}


# ---------------------------------------------------------------- small helpers


def lin(h):
    """'#RRGGBB' as scene-linear values."""
    c = [int(h.lstrip("#")[i : i + 2], 16) / 255 for i in (0, 2, 4)]
    return tuple(x / 12.92 if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4 for x in c)


def device(s):
    """Cycles on the graphics card, whatever make it is."""
    prefs = bpy.context.preferences.addons["cycles"].preferences
    for backend in ("OPTIX", "CUDA", "HIP", "METAL", "ONEAPI"):
        try:
            prefs.compute_device_type = backend
        except TypeError:
            continue
        prefs.get_devices()
        if any(d.type == backend for d in prefs.devices):
            break
    for d in prefs.devices:
        d.use = d.type != "CPU"
    s.render.engine = "CYCLES"
    s.cycles.device = "GPU"


def fresh(width, height):
    """An empty scene in metres, ready for Cycles."""
    bpy.ops.wm.read_factory_settings(use_empty=True)
    s = bpy.context.scene
    device(s)
    s.render.resolution_x, s.render.resolution_y, s.render.resolution_percentage = width, height, 100
    s.world = bpy.data.worlds.new("world")
    return s


def link(o, parent=None):
    bpy.context.scene.collection.objects.link(o)
    if parent:
        o.parent = parent
    return o


def mesh(name, verts, faces, normals=None, material=None, parent=None):
    """A smooth mesh from arrays; `normals` are exact per-vertex normals, so highlights glide over bevels."""
    me = bpy.data.meshes.new(name)
    me.from_pydata([tuple(v) for v in verts], [], [tuple(f) for f in faces])
    me.shade_smooth()
    if normals is not None:
        me.normals_split_custom_set_from_vertices([tuple(n) for n in normals])
    if material:
        me.materials.append(material)
    return link(bpy.data.objects.new(name, me), parent)


def nodes(name):
    """A new material with only an output node: returns (material, tree, output, helper for new nodes)."""
    m = bpy.data.materials.new(name)
    t = m.node_tree
    t.nodes.clear()
    out = t.nodes.new("ShaderNodeOutputMaterial")

    def add(kind, inputs=None, **props):
        n = t.nodes.new("ShaderNode" + kind)
        for k, v in props.items():
            setattr(n, k, v)
        for k, v in (inputs or {}).items():
            if hasattr(v, "is_output"):
                t.links.new(v, n.inputs[k])
            else:
                n.inputs[k].default_value = v
        return n

    return m, t, out, add


def noise(p, seed=0):
    """Gradient noise for an (n, 3) array, about -1 to 1."""
    p = np.asarray(p, dtype=np.float64)
    i = np.floor(p).astype(np.int64)
    f = p - i
    u = f * f * f * (f * (f * 6 - 15) + 10)
    out = np.zeros(len(p))
    for dx in (0, 1):
        for dy in (0, 1):
            for dz in (0, 1):
                h = ((i[:, 0] + dx) * 374761393 + (i[:, 1] + dy) * 668265263 + (i[:, 2] + dz) * 2147483647 + seed * 1274126177) & 0xFFFFFFFF
                h = ((h ^ (h >> 13)) * 1274126177) & 0xFFFFFFFF
                h ^= h >> 16
                a = (h & 1023) / 1023 * 2 * np.pi
                z = ((h >> 10) & 1023) / 1023 * 2 - 1
                r = np.sqrt(1 - z * z)
                g = np.cos(a) * r * (f[:, 0] - dx) + np.sin(a) * r * (f[:, 1] - dy) + z * (f[:, 2] - dz)
                out += g * (u[:, 0] if dx else 1 - u[:, 0]) * (u[:, 1] if dy else 1 - u[:, 1]) * (u[:, 2] if dz else 1 - u[:, 2])
    return out * 1.6


def fbm(p, octaves=4, seed=0):
    return sum(noise(np.asarray(p) * 2**o, seed + o) * 0.5**o for o in range(octaves))


# ---------------------------------------------------------------- polished solids


def rounded_rect(w, h, r, step=48):
    """Outline with softly starting corners (a squircle corner, not a plain quarter circle)."""
    t = np.linspace(0, np.pi / 2, step)
    e = 2 / 2.5
    cx, cy = r * np.abs(np.cos(t)) ** e, r * np.abs(np.sin(t)) ** e
    q = [np.c_[w / 2 - r + cx, h / 2 - r + cy]]
    q.append(np.c_[-(w / 2 - r) - cx[::-1], h / 2 - r + cy[::-1]])
    q.append(np.c_[-(w / 2 - r) - cx, -(h / 2 - r) - cy])
    q.append(np.c_[w / 2 - r + cx[::-1], -(h / 2 - r) - cy[::-1]])
    p = np.concatenate(q)
    keep = np.linalg.norm(p - np.roll(p, 1, 0), axis=1) > 1e-7
    return p[keep]


def solid(name, outline, depth, edge, material=None, parent=None, lit=1.4, steps=26):
    """Polished body over an outline (x, z), facing -y: flat faces, and a rim that rounds over from front to back.
    Attributes: `lit` is a fine thread along the front edge, for the edge light; `rim` is 1 where the surface curves."""
    p = np.asarray(outline, float)
    n = len(p)
    d = np.roll(p, -1, 0) - np.roll(p, 1, 0)
    d /= np.linalg.norm(d, axis=1)[:, None]
    out = np.c_[d[:, 1], -d[:, 0]]
    area = (p[:, 0] * np.roll(p[:, 1], -1) - np.roll(p[:, 0], -1) * p[:, 1]).sum()
    if area < 0:
        p, out = p[::-1], -out[::-1]  # counterclockwise, normals outwards
    t = np.linspace(0, np.pi, 2 * steps + 1)
    m = len(t)
    cs, sn = np.cos(t), np.sin(t)
    flat = p[None] - out[None] * (edge * (1 - sn))[:, None, None]
    y = np.broadcast_to((-depth / 2 * cs)[:, None], (m, n))
    v = np.stack([flat[..., 0], y, flat[..., 1]], -1).reshape(-1, 3)
    vn = np.stack(
        [out[None, :, 0] * sn[:, None] / edge, np.broadcast_to((-cs / (depth / 2))[:, None], (m, n)), out[None, :, 1] * sn[:, None] / edge],
        -1,
    ).reshape(-1, 3)
    vn /= np.linalg.norm(vn, axis=1)[:, None]
    i, j = np.meshgrid(np.arange(m - 1), np.arange(n), indexing="ij")
    k = (j + 1) % n
    f = [tuple(q) for q in np.stack([i * n + j, (i + 1) * n + j, (i + 1) * n + k, i * n + k], -1).reshape(-1, 4)] + [
        tuple(range(n)),
        tuple(range((m - 1) * n, m * n))[::-1],
    ]
    o = mesh(name, v, f, vn, material, parent)
    at = np.repeat(t, n)
    line = np.exp(-9 * ((at - 0.95) / 0.16) ** 2) * (0.25 + 0.75 * np.abs(vn[:, 0] * -0.45 + vn[:, 2] * 0.89) ** 2) ** 2
    for key, value in (("lit", lit * line), ("rim", smooth(1 - np.abs(vn[:, 1]), 0.0005, 0.05))):
        o.data.attributes.new(key, "FLOAT", "POINT").data.foreach_set("value", value.astype(np.float32))
    return o


def clear_glass(
    name="clear glass",
    tint="#F4F8FF",
    ior=1.47,
    depth_tint="#DCE9FF",
    density=2.0,
    dispersion=0.0,
    shade=0.9,
    grazing=0.35,
    line=None,
    outline=0.0,
):
    """The kit's glass for things that hold something: lamps reach what is inside (shadow and bounce rays pass straight
    through), while every ray that we see bends as in real glass. Rims carry the kit's thin bright line.
    dispersion: with many lamps, the firefly clamp in `shoot` cuts its red part first, and cookies turn olive. So it is 0."""
    m, t, out, add = nodes(name)
    g = add(
        "BsdfPrincipled",
        {
            "Base Color": (*lin(tint), 1),
            "Roughness": 0,
            "IOR": ior,
            "Transmission Weight": 1,
            "Transmission Dispersion Scale": dispersion,
            "Transmission Dispersion Abbe Number": 30,
            "Emission Color": (*lin("#F3F7FF"), 1),
            "Emission Strength": add("Attribute", attribute_name="lit").outputs["Fac"],
        },
    )
    seen = g.outputs[0]
    if line:  # on white a bright rim is invisible: draw it as a fine cool edge
        away = add(
            "Math",
            {0: add("Math", {0: add("LayerWeight", {"Blend": 0.5}).outputs["Facing"], 1: 3.2}, operation="POWER").outputs[0], 1: outline},
            operation="MULTIPLY",
        )
        seen = add(
            "MixShader",
            {
                0: add("Math", {0: add("Attribute", attribute_name="lit").outputs["Fac"], 1: away.outputs[0]}, operation="MAXIMUM").outputs[
                    0
                ],
                1: seen,
                2: add("Emission", {"Color": (*lin(line), 1)}).outputs[0],
            },
        ).outputs[0]
        g.inputs["Emission Strength"].default_value = 0
        for l in list(g.inputs["Emission Strength"].links):
            t.links.remove(l)
    path = add("LightPath")
    face = add("LayerWeight", {"Blend": 0.35})
    ramp = add("MapRange", {"Value": face.outputs["Facing"], "From Min": 0.35, "From Max": 1, "To Min": shade, "To Max": shade * grazing})
    clear = add("BsdfTransparent")
    t.links.new(ramp.outputs[0], clear.inputs["Color"])
    either = add("Math", {0: path.outputs["Is Shadow Ray"], 1: path.outputs["Is Diffuse Ray"]}, operation="MAXIMUM")
    mix = add("MixShader", {0: either.outputs[0], 1: seen, 2: clear.outputs[0]})
    t.links.new(mix.outputs[0], out.inputs["Surface"])
    if density:
        v = add("VolumeAbsorption", {"Color": (*lin(depth_tint), 1), "Density": density})
        t.links.new(v.outputs[0], out.inputs["Volume"])
    return m


def lathe(name, profile, material=None, parent=None, turns=256, **attributes):
    """A turned body from a closed or axis-to-axis profile of (radius, height) points, with exact normals."""
    p = np.asarray(profile, float)
    a = np.linspace(0, 2 * np.pi, turns, endpoint=False)
    n = len(p)
    d = np.gradient(p, axis=0)
    d /= np.maximum(np.linalg.norm(d, axis=1), 1e-12)[:, None]
    nr, nz = d[:, 1], -d[:, 0]
    v = np.stack([np.outer(p[:, 0], np.cos(a)), np.outer(p[:, 0], np.sin(a)), np.outer(p[:, 1], np.ones(turns))], -1).reshape(-1, 3)
    vn = np.stack([np.outer(nr, np.cos(a)), np.outer(nr, np.sin(a)), np.outer(nz, np.ones(turns))], -1).reshape(-1, 3)
    i, j = np.meshgrid(np.arange(n - 1), np.arange(turns), indexing="ij")
    k = (j + 1) % turns
    f = np.stack([i * turns + j, i * turns + k, (i + 1) * turns + k, (i + 1) * turns + j], -1).reshape(-1, 4)
    return mesh(name, v, f, vn, material, parent)


def arc(cx, cy, r, a0, a1, n=24, ry=None):
    """Points on an arc, degrees; for profiles."""
    t = np.radians(np.linspace(a0, a1, n))
    return np.c_[cx + r * np.cos(t), cy + (ry or r) * np.sin(t)]


def dome(radius, height, wall, material, parent=None):
    """A thick, hollow glass dome with a rounded foot; its open side stands on z = 0."""
    top = radius
    body = height - top
    r, w = radius, wall
    outer = np.concatenate(
        [
            arc(r - w * 0.5, w * 0.5, w * 0.5, -90, 0, 14),
            np.c_[np.full(12, r), np.linspace(w * 0.6, body, 12)],
            arc(0, body, r, 1, 89.9999, 120),
        ]
    )
    inner = np.concatenate(
        [
            arc(0, body, r - w, 89.9999, 1, 120),
            np.c_[np.full(12, r - w), np.linspace(body, w * 0.6, 12)],
            arc(r - w * 0.5, w * 0.5, w * 0.5, 180, 270, 14),
        ]
    )
    return lathe("dome", np.concatenate([outer, inner]), material, parent, 320)


def plinth(radius, height, material, parent=None, edge=0.0016):
    """A plain turned plinth with a softly broken edge. Its top is at z = height."""
    p = np.concatenate(
        [
            [(radius - edge, 0)],
            arc(radius - edge, edge, edge, -90, 0, 10),
            arc(radius - edge, height - edge, edge, 0, 90, 14),
            np.c_[np.linspace(radius - edge * 1.02, 1e-5, 30), np.full(30, height)],
        ]
    )
    return lathe("plinth", p, material, parent)


def monolith(size, radius, edge, material, lit=1.4, parent=None):
    """A thick upright slab with soft corners."""
    return solid("monolith", rounded_rect(size[0], size[1], max(radius, edge * 1.3)), size[2], edge, material, parent, lit)


def thread(o, lit=1.0, power=9):
    """Sharpen the kit's rim light on a glass object from a band into a fine line."""
    at = o.data.attributes.get("lit")
    if at:
        v = np.empty(len(at.data), np.float32)
        at.data.foreach_get("value", v)
        at.data.foreach_set("value", lit * (np.maximum(v, 0) / max(v.max(), 1e-6)) ** power)
    return o


def cast_gold(seed, radius, parent=None, detail=900, soft=9):
    """A golden cookie for close-ups: cast and polished, its crust softened, with dark cracks and darker chips."""
    m, t, out, add = nodes(f"cast gold {seed}")
    bake = add("Attribute", attribute_name="bake").outputs["Fac"]
    crack = add("Attribute", attribute_name="crack").outputs["Fac"]
    r = add("ValToRGB", {0: bake})
    e = r.color_ramp.elements
    e[0].color = (*lin("#FFE2A0"), 1)
    e[1].color = (*lin("#E59A34"), 1)
    e.new(0.5).color = (*lin("#FFCB66"), 1)
    c = add("ValToRGB", {0: crack})
    e = c.color_ramp.elements
    e[0].position, e[1].position = 0.25, 0.85
    e[0].color = (1, 1, 1, 1)
    e[1].color = (0.20, 0.10, 0.03, 1)
    both = add("VectorMath", {0: r.outputs[0], 1: c.outputs[0]}, operation="MULTIPLY")
    ro = add("MapRange", {"Value": crack, "To Min": 0.21, "To Max": 0.5})
    b = add(
        "BsdfPrincipled",
        {"Base Color": both.outputs[0], "Metallic": 1, "Roughness": ro.outputs[0], "Coat Weight": 0.3, "Coat Roughness": 0.08},
    )
    t.links.new(b.outputs[0], out.inputs["Surface"])
    m2, t, out, add = nodes(f"cast amber {seed}")
    b = add("BsdfPrincipled", {"Base Color": (*lin("#A85A14"), 1), "Metallic": 1, "Roughness": 0.16, "Coat Weight": 0.4})
    t.links.new(b.outputs[0], out.inputs["Surface"])
    o = kit.cookie(seed, radius, chips=13, detail=detail, crumbs=0, grains=0, materials=(m, m2))
    o.parent = parent
    for k, turns in [(o, soft)] + [(k, 2) for k in o.children_recursive]:
        mod = k.modifiers.new("polish", "SMOOTH")
        mod.factor = 0.5
        mod.iterations = turns
    return o


def look_through(root, viewer, ior=1.47):
    """Tell everything in a pane (its front faces the root's -Y) from where a direct look at it arrives inside the glass."""
    bpy.context.view_layer.update()
    into = -np.array(root.matrix_world.to_3x3() @ Vector((0, -1, 0)))
    ray = np.array(root.matrix_world.translation) - np.array(viewer)
    ray /= np.linalg.norm(ray)
    along = into * (ray @ into)
    bent = (ray - along) / ior
    ray = bent + into * math.sqrt(1 - bent @ bent)
    for o in root.children_recursive:
        o["look"] = [float(-v) for v in ray]


def straight(material, limit=(3.0, 5.5)):
    """Show a material only to rays that look straight through a pane. The rounded rim of the glass would repeat it as
    a smear; this keeps the rim for the light. limit: degrees over which it fades, measured from the direction that
    `look_through` gave the object, or from the world's -Y without it."""
    t = material.node_tree
    out = next(n for n in t.nodes if n.type == "OUTPUT_MATERIAL" and n.is_active_output)
    was = out.inputs["Surface"].links[0].from_socket

    def add(kind, *a, **k):
        n = t.nodes.new("ShaderNode" + kind)
        for key, v in k.items():
            setattr(n, key, v)
        for i, v in enumerate(a):
            t.links.new(v, n.inputs[i]) if hasattr(v, "is_output") else setattr(n.inputs[i], "default_value", v)
        return n

    p = add("LightPath")
    ray = add("NewGeometry").outputs["Incoming"]
    look = add("Attribute", attribute_type="OBJECT", attribute_name="look").outputs["Vector"]
    missing = add("Math", 1.0, add("VectorMath", look, operation="LENGTH").outputs["Value"], operation="SUBTRACT").outputs[0]
    plain = add(
        "Math", add("VectorMath", ray, (0, -1, 0), operation="DOT_PRODUCT").outputs["Value"], missing, operation="MULTIPLY"
    ).outputs[0]
    d = add("Math", add("VectorMath", ray, look, operation="DOT_PRODUCT").outputs["Value"], plain, operation="ADD").outputs[0]
    bent = add(
        "MapRange", d, math.cos(math.radians(limit[0])), math.cos(math.radians(limit[1])), 0.0, 1.0, interpolation_type="SMOOTHSTEP"
    ).outputs[0]
    seen = add("Math", p.outputs["Is Transmission Ray"], p.outputs["Is Glossy Ray"], operation="MAXIMUM").outputs[0]
    f = add("Math", bent, seen, operation="MULTIPLY").outputs[0]
    mix = add("MixShader", f, was, add("BsdfTransparent").outputs[0])
    t.links.new(mix.outputs[0], out.inputs["Surface"])
    return material


def frosted(name="frosted", rough=0.30, tint="#F4F8FF", density=3.0, line=None):
    """Frosted glass with a clear, polished rim (the attribute `rim` is 1 there)."""
    m, t, out, add = nodes(name)
    rim = add("Attribute", attribute_name="rim").outputs["Fac"]
    lit = add("Attribute", attribute_name="lit").outputs["Fac"]
    r = add("MapRange", {"Value": rim, "To Min": rough, "To Max": 0.0})
    g = add(
        "BsdfPrincipled",
        {
            "Base Color": (*lin(tint), 1),
            "Roughness": r.outputs[0],
            "IOR": 1.47,
            "Transmission Weight": 1,
            "Emission Color": (*lin("#F3F7FF"), 1),
            "Emission Strength": 0.0 if line else lit,
        },
    )
    seen = add("MixShader", {0: lit, 1: g.outputs[0], 2: add("Emission", {"Color": (*lin(line), 1)}).outputs[0]}) if line else g
    path = add("LightPath")
    either = add("Math", {0: path.outputs["Is Shadow Ray"], 1: path.outputs["Is Diffuse Ray"]}, operation="MAXIMUM")
    mix = add(
        "MixShader", {0: either.outputs[0], 1: seen.outputs[0], 2: add("BsdfTransparent", {"Color": (0.8, 0.82, 0.86, 1)}).outputs[0]}
    )
    t.links.new(mix.outputs[0], out.inputs["Surface"])
    t.links.new(add("VolumeAbsorption", {"Color": (*lin("#DCE9FF"), 1), "Density": density}).outputs[0], out.inputs["Volume"])
    return m


def twin(o, parent=None):
    """A copy of an object and its children that shares their meshes, so ten cookies cost as much memory as one."""
    c = o.copy()
    link(c, parent)
    c.hide_render = False
    for kid in o.children:
        twin(kid, c).matrix_local = kid.matrix_local
    return c


def hide(o):
    for k in [o, *o.children_recursive]:
        k.hide_render = True


# ---------------------------------------------------------------- the breaking cookie


def flatten(root):
    """All meshes of an object and its children, evaluated, in the coordinates of `root`: [(mesh, matrix, name)]."""
    bpy.context.view_layer.update()
    dg = bpy.context.evaluated_depsgraph_get()
    back = root.matrix_world.inverted()
    out = []
    for o in [root, *root.children_recursive]:
        if o.type != "MESH" or o.hide_render:
            continue
        me = bpy.data.meshes.new_from_object(o.evaluated_get(dg), preserve_all_data_layers=True, depsgraph=dg)
        me.transform(back @ o.matrix_world)
        out.append((me, o.name))
    return out


def _islands(me):
    """Which loose piece each vertex belongs to, and the middle of every piece (pieces are stored one after the other)."""
    n = len(me.vertices)
    e = np.empty(len(me.edges) * 2, np.int32)
    me.edges.foreach_get("vertices", e)
    e = np.sort(e.reshape(-1, 2), 1)
    far = np.arange(n)
    np.maximum.at(far, e[:, 0], e[:, 1])
    far = np.maximum.accumulate(far)
    part = np.concatenate([[0], np.cumsum(far[:-1] == np.arange(n - 1))])
    co = np.empty(n * 3)
    me.vertices.foreach_get("co", co)
    co = co.reshape(-1, 3)
    size = np.bincount(part)
    return part, np.stack([np.bincount(part, co[:, k]) / size for k in range(3)], 1), co


def _pick(me, co, keep):
    """A new mesh of only the kept pieces, with the kit's attributes."""
    start = np.empty(len(me.polygons), np.int32)
    me.polygons.foreach_get("loop_start", start)
    total = np.empty_like(start)
    me.polygons.foreach_get("loop_total", total)
    corner = np.empty(len(me.loops), np.int32)
    me.loops.foreach_get("vertex_index", corner)
    mine = keep[corner[start]]
    new = np.cumsum(keep) - 1
    out = bpy.data.meshes.new(me.name)
    out.vertices.add(int(keep.sum()))
    out.vertices.foreach_set("co", co[keep].astype(np.float32).ravel())
    loops = np.repeat(mine, total)
    out.loops.add(int(loops.sum()))
    out.loops.foreach_set("vertex_index", new[corner[loops]].astype(np.int32))
    out.polygons.add(int(mine.sum()))
    out.polygons.foreach_set("loop_start", np.concatenate([[0], np.cumsum(total[mine])[:-1]]).astype(np.int32))
    out.update(calc_edges=True)
    out.shade_smooth()
    for a in me.attributes:
        if a.domain == "POINT" and a.name in ("bake", "crack", "spot"):
            many = 3 if a.data_type == "FLOAT_VECTOR" else 1
            v = np.empty(len(me.vertices) * many, np.float32)
            field = "vector" if many == 3 else "value"
            a.data.foreach_get(field, v)
            out.attributes.new(a.name, a.data_type, "POINT").data.foreach_set(field, v.reshape(-1, many)[keep].ravel())
    for m in me.materials:
        out.materials.append(m)
    return out


def _cells(points, bound):
    """Voronoi cells of 2D points inside a square, as polygons."""
    cells = []
    for i, p in enumerate(points):
        poly = [np.array(c, float) * bound for c in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
        for j, q in enumerate(points):
            if i == j:
                continue
            n = q - p
            mid = (p + q) / 2
            out = []
            for a, b in zip(poly, poly[1:] + poly[:1]):
                da, db = (a - mid) @ n, (b - mid) @ n
                if da <= 0:
                    out.append(a)
                if (da < 0) != (db < 0):
                    out.append(a + (b - a) * da / (da - db))
            poly = out
            if len(poly) < 3:
                break
        cells.append(poly)
    return cells


def shatter(cookie, points, inside, rough=0.0011, step=0.0008, glow=0.52):
    """Break a cookie along Voronoi cells with crumbly walls. The shards fit together like the real thing: chips stay
    whole and stick out of one side. `points` are 2D, in units of the radius. Returns [(shard, centre)], unmoved."""
    parts = flatten(cookie)
    body, rest = parts[0][0], [p for p, _ in parts[1:]]
    co = np.empty(len(body.vertices) * 3)
    body.vertices.foreach_get("co", co)
    co = co.reshape(-1, 3)
    import bmesh

    bm = bmesh.new()
    bm.from_mesh(body)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(body)
    bm.free()  # one winding, for the fast solver
    radius = np.abs(co[:, :2]).max()
    low, high = co[:, 2].min() - 0.002, co[:, 2].max() + 0.002
    pts = np.asarray(points) * radius
    shards = []
    whole = link(bpy.data.objects.new("whole", body))

    def warp(p):  # the same crumbly offset for both sides of a crack
        a = rough * np.c_[fbm(p / (rough * 7), 4, 11), fbm(p / (rough * 7), 4, 23), np.zeros(len(p))] * 1.6
        return p + a

    for k, poly in enumerate(_cells(pts, radius * 1.3)):
        ring = []
        for a, b in zip(poly, poly[1:] + poly[:1]):
            n = max(1, int(np.linalg.norm(b - a) / step))
            ring += [a + (b - a) * t / n for t in range(n)]
        ring = np.array(ring)
        n = len(ring)
        levels = np.linspace(low, high, max(3, int((high - low) / step)))
        v = warp(np.concatenate([np.c_[ring, np.full(n, z)] for z in levels]))
        m = len(levels)
        faces = [(r * n + i, r * n + (i + 1) % n, (r + 1) * n + (i + 1) % n, (r + 1) * n + i) for r in range(m - 1) for i in range(n)]
        faces += [tuple(range(n))[::-1], tuple(range((m - 1) * n, m * n))]
        cutter = mesh("cutter", v, faces)
        cutter.data.materials.append(inside)
        cutter.data.update()
        o = link(bpy.data.objects.new("shard", body.copy()))
        o.data.materials.append(inside)
        mod = o.modifiers.new("cut", "BOOLEAN")
        mod.operation = "INTERSECT"
        mod.object = cutter
        mod.solver = "MANIFOLD"
        mod.material_mode = "TRANSFER"
        dg = bpy.context.evaluated_depsgraph_get()
        me = bpy.data.meshes.new_from_object(o.evaluated_get(dg), preserve_all_data_layers=True, depsgraph=dg)
        if not len(me.polygons):
            mod.solver = "EXACT"
            dg = bpy.context.evaluated_depsgraph_get()
            me = bpy.data.meshes.new_from_object(o.evaluated_get(dg), preserve_all_data_layers=True, depsgraph=dg)
        o.modifiers.clear()
        o.data = me
        bpy.data.objects.remove(cutter)
        me.shade_smooth_by_angle(angle=math.radians(40)) if hasattr(me, "shade_smooth_by_angle") else None
        q = np.empty(len(me.vertices) * 3)
        me.vertices.foreach_get("co", q)
        q = q.reshape(-1, 3)
        c = q.mean(0) if len(q) else np.zeros(3)
        deep = smooth(high - 0.002 - q[:, 2], 0.0005, (high - low) * 0.62)  # 0 at the crust, 1 further down
        heat = (0.35 + 0.65 * deep) * np.exp(-((np.hypot(q[:, 0], q[:, 1]) / (radius * glow)) ** 3))
        me.attributes.new("heat", "FLOAT", "POINT").data.foreach_set("value", heat.astype(np.float32))
        me.transform(Matrix.Translation(-Vector(c)))
        shards.append((o, c))
    bpy.data.objects.remove(whole)
    for me in rest:  # chips, crumbs and sugar stay whole, each with the shard it sits on
        part, middle, at = _islands(me)
        owner = np.argmin(np.linalg.norm(pts[None] - middle[:, None, :2], axis=2), axis=1)[part]
        for k, (o, centre) in enumerate(shards):
            if (owner == k).any():
                own = _pick(me, at, owner == k)
                own.transform(Matrix.Translation(-Vector(centre)))
                link(bpy.data.objects.new(me.name, own), o)
    return shards


def ember(name="ember", strength=4.0, dough="#C98A4B"):
    """The inside of a cookie that burns: crumbly dough, glowing towards the middle."""
    m, t, out, add = nodes(name)
    heat = add("Attribute", attribute_name="heat").outputs["Fac"]
    c = add("TexCoord")
    n = add("TexNoise", {"Scale": 420, "Detail": 5})
    t.links.new(c.outputs["Object"], n.inputs["Vector"])
    bump = add("Bump", {"Height": n.outputs[0], "Distance": 0.0012, "Strength": 0.9})
    r = add("ValToRGB", {0: heat})
    e = r.color_ramp.elements
    e[0].color = (*lin("#F2560C"), 1)
    e[1].color = (*lin("#FFB858"), 1)
    e.new(0.6).color = (*lin("#FF7A2F"), 1)
    k = add("Math", {0: heat, 1: 1.25}, operation="POWER")
    w = add("MapRange", {"Value": n.outputs[0], "From Min": 0.3, "From Max": 0.7, "To Min": 0.55, "To Max": 1.25})
    k = add("Math", {0: k.outputs[0], 1: w.outputs[0]}, operation="MULTIPLY")
    k = add("Math", {0: k.outputs[0], 1: strength}, operation="MULTIPLY")
    b = add(
        "BsdfPrincipled",
        {
            "Base Color": (*lin(dough), 1),
            "Roughness": 0.85,
            "Normal": bump.outputs[0],
            "Emission Color": r.outputs[0],
            "Emission Strength": k.outputs[0],
        },
    )
    t.links.new(b.outputs[0], out.inputs["Surface"])
    return m


def shiny(strength=0.16):
    """A little golden cookie for small sizes: the kit's gold, warmer, with dark amber chips so that it reads as a cookie."""

    def metal(name, colours, rough, light):
        m, t, out, add = nodes(name)
        r = add("ValToRGB", {0: add("Attribute", attribute_name="bake").outputs["Fac"]})
        e = r.color_ramp.elements
        e[0].color, e[1].color = [(*lin(c), 1) for c in (colours[0], colours[2])]
        e.new(0.45).color = (*lin(colours[1]), 1)
        b = add(
            "BsdfPrincipled",
            {
                "Base Color": r.outputs[0],
                "Metallic": 1,
                "Roughness": rough,
                "Emission Color": (*lin("#FF9F1C"), 1),
                "Emission Strength": light,
            },
        )
        t.links.new(b.outputs[0], out.inputs["Surface"])
        return m

    body = bpy.data.materials.get("small gold") or metal("small gold", ("#FFDC8C", "#FFBE48", "#D8841F"), 0.26, strength)
    chip = bpy.data.materials.get("small amber")
    if not chip:
        chip, t, out, add = nodes("small amber")
        b = add("BsdfPrincipled", {"Base Color": (*lin("#7A3C10"), 1), "Roughness": 0.22, "Coat Weight": 0.5})
        t.links.new(b.outputs[0], out.inputs["Surface"])
    chips = [
        (0.10, 0.12, 0.20),
        (0.52, 0.40, 0.12),
        (-0.44, 0.36, 0.17),
        (-0.34, -0.38, 0.13),
        (0.34, -0.46, 0.19),
        (-0.02, 0.70, 0.10),
        (0.68, -0.10, 0.11),
    ]
    o = kit.cookie(3, 0.01, chips=chips, detail=240, crumbs=0, grains=0, materials=(body, chip))
    for k in [o, *o.children_recursive]:  # small and polished: soften the finest crust
        mod = k.modifiers.new("polish", "SMOOTH")
        mod.factor = 0.5
        mod.iterations = 3
    return o


def core(size, material_strength=5.0, seed=4, parent=None, colours=("#D8480A", "#FF7A2F", "#FFC870"), lumpy=0.32):
    """The burning middle: a small lump of light, hottest at its heart, dark crust drifting over it."""
    import bmesh

    m, t, out, add = nodes("core")
    n = add("TexNoise", {"Scale": 160, "Detail": 5, "Distortion": 0.6})
    t.links.new(add("TexCoord").outputs["Object"], n.inputs["Vector"])
    face = add("LayerWeight", {"Blend": 0.5}).outputs["Facing"]
    heat = add("Math", {0: n.outputs[0], 1: add("Math", {0: face, 1: -0.35}, operation="MULTIPLY").outputs[0]}, operation="ADD")
    r = add("ValToRGB", {0: heat.outputs[0]})
    e = r.color_ramp.elements
    e[0].position = 0.22
    e[0].color = (*lin(colours[0]), 1)
    e[1].position = 0.62
    e[1].color = (*lin(colours[2]), 1)
    e.new(0.42).color = (*lin(colours[1]), 1)
    k = add("MapRange", {"Value": heat.outputs[0], "From Min": 0.2, "From Max": 0.62, "To Min": 0.7, "To Max": material_strength})
    em = add("Emission", {"Color": r.outputs[0], "Strength": k.outputs[0]})
    t.links.new(em.outputs[0], out.inputs["Surface"])
    bm = bmesh.new()
    bmesh.ops.create_icosphere(bm, subdivisions=5, radius=1)
    v = np.array([x.co for x in bm.verts])
    v = v * (1 + lumpy * fbm(v * 1.4, 4, seed))[:, None] * size
    for x, c in zip(bm.verts, v):
        x.co = c
    me = bpy.data.meshes.new("core")
    bm.to_mesh(me)
    bm.free()
    me.shade_smooth()
    me.materials.append(m)
    return link(bpy.data.objects.new("core", me), parent)


def aim(rng, tilt=80, loose=0.35):
    """Turn a cookie's top to the viewer, a little off, and spin it around its own middle."""
    return (
        Matrix.Rotation(math.radians(tilt) + rng.normal() * loose, 3, "X")
        @ Matrix.Rotation(rng.normal() * loose, 3, "Y")
        @ Matrix.Rotation(rng.uniform(0, 6.28), 3, "Z")
    ).to_euler()


def crumbs(count, place, size=(0.0004, 0.0022), seed=1, material=None, parent=None, shapes=6):
    """Loose crumbs: `place(rng)` gives each one its position. Few shapes, many linked copies."""
    rng = np.random.default_rng(seed)
    kinds = []
    import bmesh

    for k in range(shapes):
        bm = bmesh.new()
        bmesh.ops.create_icosphere(bm, subdivisions=4, radius=1)
        v = np.array([x.co for x in bm.verts])
        d = 1 + 0.38 * fbm(v * 1.3 + k * 9, 4, seed + k)
        v = v * d[:, None] * rng.uniform(0.65, 1.15, 3)
        for x, c in zip(bm.verts, v):
            x.co = c
        me = bpy.data.meshes.new("crumb")
        bm.to_mesh(me)
        bm.free()
        me.shade_smooth()
        me.materials.append(material)
        kinds.append(me)
    out = []
    for k in range(count):
        o = link(bpy.data.objects.new("crumb", kinds[k % shapes]), parent)
        o.location = place(rng)
        o.scale = [size[0] + (size[1] - size[0]) * rng.random() ** 2.6] * 3
        o.rotation_euler = rng.uniform(0, 6.28, 3)
        out.append(o)
    return out


# ---------------------------------------------------------------- rings of light, sugar, sprout


def light_ring(a, b, material, thickness=0.0009, n=360, head=0.0, parent=None):
    """A thin ring of light through centre + a cos t + b sin t. The attribute `trail` runs from 1 at the angle `head`
    down to 0 behind it, so the light can look as if it travels."""
    t = np.linspace(0, 2 * np.pi, n, endpoint=False)
    a, b = np.array(a, float), np.array(b, float)
    p = np.outer(np.cos(t), a) + np.outer(np.sin(t), b)
    d = np.outer(-np.sin(t), a) + np.outer(np.cos(t), b)
    d /= np.linalg.norm(d, axis=1)[:, None]
    up = np.cross(a, b)
    up /= np.linalg.norm(up)
    side = np.cross(d, up)
    k = 12
    rows = []
    for j in range(k):
        w = 2 * np.pi * j / k
        rows.append(p + (side * math.cos(w) + up * math.sin(w)) * thickness / 2)
    v = np.stack(rows, 1).reshape(-1, 3)
    f = [(i * k + j, i * k + (j + 1) % k, ((i + 1) % n) * k + (j + 1) % k, ((i + 1) % n) * k + j) for i in range(n) for j in range(k)]
    o = mesh("ring of light", v, f, None, material, parent)
    at = o.data.attributes.new("trail", "FLOAT", "POINT")
    at.data.foreach_set("value", np.repeat(1 - ((head - t) % (2 * np.pi)) / (2 * np.pi), k).astype(np.float32))
    return o


def ribbon(points, material, thickness=0.0009, parent=None, k=10):
    """A thread of light along a path. `trail` runs from 0 at its tail to 1 at its head, and both ends taper."""
    p = np.asarray(points, float)
    n = len(p)
    d = np.gradient(p, axis=0)
    d /= np.linalg.norm(d, axis=1)[:, None]
    ref = np.array([0.13, 0.21, 1.0])
    side = np.cross(d, ref)
    side /= np.linalg.norm(side, axis=1)[:, None]
    up = np.cross(side, d)
    t = np.linspace(0, 1, n)
    r = thickness / 2 * (np.minimum(1, t * 3) ** 0.7 * np.minimum(1, (1 - t) * 30) ** 0.5 + 0.02)
    v = np.stack(
        [p + (side * math.cos(w) + up * math.sin(w)) * r[:, None] for w in np.linspace(0, 2 * np.pi, k, endpoint=False)], 1
    ).reshape(-1, 3)
    f = [(i * k + j, i * k + (j + 1) % k, (i + 1) * k + (j + 1) % k, (i + 1) * k + j) for i in range(n - 1) for j in range(k)]
    o = mesh("ribbon", v, f, None, material, parent)
    o.data.attributes.new("trail", "FLOAT", "POINT").data.foreach_set("value", np.repeat(t, k).astype(np.float32))
    return o


def ring_point(a, b, t):
    return np.array(a, float) * math.cos(t) + np.array(b, float) * math.sin(t)


def trail_light(name="trail light", color="#FFC36A", low=0.6, high=9.0, vanish=False):
    """Light for the rings, brightest at the head and fading behind it. vanish: turns clear instead of dim, for white pages."""
    m, t, out, add = nodes(name)
    f = add("Attribute", attribute_name="trail").outputs["Fac"]
    p = add("Math", {0: f, 1: 2.2}, operation="POWER")
    r = add("MapRange", {"Value": p.outputs[0], "To Min": low, "To Max": high})
    e = add("Emission", {"Color": (*lin(color), 1), "Strength": high if vanish else r.outputs[0]})
    if vanish:
        e = add(
            "MixShader",
            {0: add("Math", {0: f, 1: low}, operation="POWER").outputs[0], 1: add("BsdfTransparent").outputs[0], 2: e.outputs[0]},
        )
    t.links.new(e.outputs[0], out.inputs["Surface"])
    return m


def sugar(size=0.007, seed=2, parent=None, glow=0.16, tone=(0.92, 0.94, 0.98)):
    """A rough white sugar crystal: a cluster of sharp, slightly worn blocks."""
    import bmesh

    m, t, out, add = nodes("sugar")
    n = add("TexNoise", {"Scale": 900, "Detail": 3})
    c = add("TexCoord")
    t.links.new(c.outputs["Object"], n.inputs["Vector"])
    bump = add("Bump", {"Height": n.outputs[0], "Distance": 0.00012, "Strength": 0.5})
    b = add(
        "BsdfPrincipled",
        {
            "Base Color": (*tone, 1),
            "Roughness": 0.08,
            "IOR": 1.54,
            "Subsurface Weight": 0.15,
            "Subsurface Scale": size * 0.3,
            "Subsurface Radius": (1, 0.95, 0.9),
            "Coat Weight": 0.4,
            "Normal": bump.outputs[0],
            "Emission Color": (0.9, 0.95, 1, 1),
            "Emission Strength": glow,
        },
    )
    t.links.new(b.outputs[0], out.inputs["Surface"])
    rng = np.random.default_rng(seed)
    bm = bmesh.new()
    for k in range(11):
        d = rng.normal(size=3)
        d /= np.linalg.norm(d)
        s = size * rng.uniform(0.34, 0.62) if k else size * 0.8
        rot = Matrix.Rotation(rng.uniform(0, 6.28), 4, Vector(rng.normal(size=3)).normalized())
        r = bmesh.ops.create_cube(
            bm,
            size=1,
            matrix=Matrix.Translation(Vector(d * size * 0.55 if k else (0, 0, 0)))
            @ rot
            @ Matrix.Diagonal((s, s * rng.uniform(0.8, 1.1), s * rng.uniform(0.9, 1.5), 1)),
        )
        bmesh.ops.bevel(
            bm, geom=list({e for v in r["verts"] for e in v.link_edges}), offset=s * 0.07, segments=2, profile=0.6, affect="EDGES"
        )
    me = bpy.data.meshes.new("sugar")
    bm.to_mesh(me)
    bm.free()
    me.materials.append(m)
    return link(bpy.data.objects.new("sugar", me), parent)


def leaf(length, width, bend, fold, material, detail=60, twist=0.0, seed=0):
    """One leaf along +x: pointed, folded at the midrib, bending down towards the tip, with fine side veins."""
    u, v = np.meshgrid(np.linspace(0, 1, detail), np.linspace(-1, 1, detail // 2 * 2 + 1), indexing="ij")
    shape = np.sin(np.pi * u**0.72) ** 0.8 * (1 - 0.25 * u)
    shape[0] = 0.04
    shape[-1] = 0.0
    y = v * width / 2 * shape
    z = fold * np.abs(v) ** 1.25 * shape * width / 2
    z += -0.035 * width * (1 - np.abs(v)) ** 14 * np.sin(np.pi * u) ** 0.5  # midrib
    vein = np.abs(((u * 7.5 - np.abs(v) * 1.35) % 1) - 0.5) * 2
    z -= 0.02 * width * np.exp(-(((1 - vein) / 0.16) ** 2)) * shape * (1 - np.abs(v) ** 4) * (np.abs(v) > 0.02)
    z += 0.05 * width * np.sin(u * 9 + seed) * np.abs(v) ** 2 * shape
    ang = -bend * u
    x = np.where(abs(bend) < 1e-4, u, np.sin(bend * u) / max(abs(bend), 1e-4)) * length
    drop = -(1 - np.cos(bend * u)) / max(abs(bend), 1e-4) * length
    p = np.stack([x + z * np.sin(-ang) * 1.0, y, drop + z * np.cos(ang)], -1)
    a = twist * u
    p[..., 1], p[..., 2] = p[..., 1] * np.cos(a) - p[..., 2] * np.sin(a), p[..., 1] * np.sin(a) + p[..., 2] * np.cos(a)
    n, m = u.shape
    f = [(i * m + j, (i + 1) * m + j, (i + 1) * m + j + 1, i * m + j + 1) for i in range(n - 1) for j in range(m - 1)]
    o = mesh("leaf", p.reshape(-1, 3), f, None, material)
    o.data.validate()
    o.data.attributes.new("across", "FLOAT", "POINT").data.foreach_set("value", np.abs(v).ravel().astype(np.float32))
    o.data.attributes.new("vein", "FLOAT", "POINT").data.foreach_set(
        "value",
        (np.exp(-(((1 - vein) / 0.16) ** 2)) * (1 - np.abs(v) ** 4) + np.exp(-((np.abs(v) / 0.05) ** 2)))
        .clip(0, 1)
        .ravel()
        .astype(np.float32),
    )
    return o


def leaf_green(name="leaf green", young="#8FD04A", deep="#2F7D1E"):
    m, t, out, add = nodes(name)
    vein = add("Attribute", attribute_name="vein").outputs["Fac"]
    n = add("TexNoise", {"Scale": 400, "Detail": 3})
    c = add("Mix", {"A": (*lin(deep), 1), "B": (*lin(young), 1)}, data_type="RGBA")
    k = add("Math", {0: vein, 1: 0.75}, operation="MULTIPLY")
    k = add("Math", {0: k.outputs[0], 1: n.outputs[0], 2: 0.22}, operation="MULTIPLY_ADD")
    k = add("MapRange", {"Value": add("Math", {0: vein, 1: n.outputs[0]}, operation="ADD").outputs[0], "From Min": 0.3, "From Max": 1.7})
    t.links.new(k.outputs[0], c.inputs["Factor"])
    col = next(o for o in c.outputs if o.type == "RGBA")
    b = add("BsdfPrincipled", {"Base Color": col, "Roughness": 0.36, "Specular IOR Level": 0.5, "Coat Weight": 0.25, "Coat Roughness": 0.2})
    tr = add("BsdfTranslucent", {"Color": (*lin("#B6E34E"), 1)})
    mx = add("MixShader", {0: 0.38, 1: b.outputs[0], 2: tr.outputs[0]})
    t.links.new(mx.outputs[0], out.inputs["Surface"])
    return m


def stem(points, r0, r1, material, parent=None, n=60):
    """A tapering stem through a few points (smooth curve)."""
    P = np.array(points, float)
    t = np.linspace(0, 1, n)
    k = len(P) - 1
    p = sum(math.comb(k, i) * (t**i * (1 - t) ** (k - i))[:, None] * P[i] for i in range(k + 1))
    d = np.gradient(p, axis=0)
    d /= np.linalg.norm(d, axis=1)[:, None]
    ref = np.array([0, 1, 0.01])
    s = np.cross(d, ref)
    s /= np.linalg.norm(s, axis=1)[:, None]
    q = np.cross(s, d)
    m = 20
    r = (r0 + (r1 - r0) * t) * (1 + 0.35 * np.exp(-t * 14))
    v = np.concatenate(
        [[p[i] + (s[i] * math.cos(a) + q[i] * math.sin(a)) * r[i] for a in np.linspace(0, 2 * np.pi, m, endpoint=False)] for i in range(n)]
    )
    f = [(i * m + j, i * m + (j + 1) % m, (i + 1) * m + (j + 1) % m, (i + 1) * m + j) for i in range(n - 1) for j in range(m)] + [
        tuple(range((n - 1) * m, n * m))
    ]
    return mesh("stem", v, f, None, material, parent)


def sprout(height=0.02, seed=1, parent=None, detail=60):
    """A seedling: a curved stem with two open leaves and a tiny one between them. Stands on z = 0."""
    root = link(bpy.data.objects.new("sprout", None), parent)
    h = height
    green = leaf_green()
    sm, t, out, add = nodes("stem green")
    b = add(
        "BsdfPrincipled",
        {
            "Base Color": (*lin("#9CCB57"), 1),
            "Roughness": 0.35,
            "Subsurface Weight": 0.6,
            "Subsurface Scale": h * 0.04,
            "Subsurface Radius": (0.6, 1, 0.3),
        },
    )
    t.links.new(b.outputs[0], out.inputs["Surface"])
    stem([(0, 0, -0.06 * h), (0.05 * h, 0, 0.2 * h), (-0.05 * h, 0, 0.42 * h), (0.0, 0, 0.62 * h)], 0.036 * h, 0.022 * h, sm, root)
    for angle, length, width, tilt, bend, fold, tw in (
        (0.25, 0.66, 0.40, 0.62, 0.95, 0.42, 0.15),
        (math.pi + 0.1, 0.56, 0.36, 0.8, 0.85, 0.45, -0.2),
        (1.9, 0.2, 0.1, 1.35, 0.3, 0.9, 0),
    ):
        o = leaf(length * h, width * h, bend, fold, green, detail, tw, seed)
        o.parent = root
        o.location = (0, 0, 0.605 * h)
        o.rotation_euler = (Matrix.Rotation(angle, 3, "Z") @ Matrix.Rotation(-tilt, 3, "Y")).to_euler()
    return root


# ---------------------------------------------------------------- light


def softbox(name, at, to, size, watts, color=(1, 1, 1), camera=False, spread=180):
    """A rectangular studio light at `at`, aimed at `to`. It shows in reflections, but not to the camera."""
    d = bpy.data.lights.new(name, "AREA")
    d.shape = "RECTANGLE"
    d.size, d.size_y = size
    d.energy = watts
    d.color = color
    d.spread = math.radians(spread)
    o = link(bpy.data.objects.new(name, d))
    o.location = at
    o.rotation_euler = (Vector(to) - Vector(at)).to_track_quat("-Z", "Y").to_euler()
    o.visible_camera = camera
    return o


def only(light, *names):
    """Let a light touch only the objects with these names."""
    c = bpy.data.collections.new("lit by " + light.name)
    for n in names:
        c.objects.link(bpy.data.objects[n])
    light.light_linking.receiver_collection = c


def sheet(name, at, to, size, color, strength, fade=(0, 1)):
    """A glowing card that only shows in glass and polish, fading out towards its lower edge: the sheen on a pane."""
    m, t, out, add = nodes(name)
    c = add("TexCoord")
    y = add("SeparateXYZ", {"Vector": c.outputs["Generated"]}).outputs["Y"]
    r = add("MapRange", {"Value": y, "From Min": fade[0], "From Max": fade[1], "To Max": strength}, interpolation_type="SMOOTHERSTEP")
    e = add("Emission", {"Color": (*color, 1), "Strength": r.outputs[0]})
    t.links.new(e.outputs[0], out.inputs["Surface"])
    w, h = size[0] / 2, size[1] / 2
    o = mesh(name, [(-w, -h, 0), (w, -h, 0), (w, h, 0), (-w, h, 0)], [(0, 1, 2, 3)], None, m)
    o.location = at
    o.rotation_euler = (Vector(to) - Vector(at)).to_track_quat("-Z", "Y").to_euler()
    o.visible_camera = o.visible_diffuse = o.visible_shadow = o.visible_volume_scatter = False
    return o


def camera(at, to=None, lens=85, shift=(0, 0), fstop=None, focus=None):
    c = bpy.data.cameras.new("camera")
    c.lens = lens
    c.shift_x, c.shift_y = shift
    c.clip_start, c.clip_end = 0.01, 50
    o = link(bpy.data.objects.new("camera", c))
    o.location = at
    o.rotation_euler = ((Vector(to) - Vector(at)) if to is not None else Vector((0, 1, 0))).to_track_quat("-Z", "Y").to_euler()
    if fstop:
        c.dof.use_dof = True
        c.dof.aperture_fstop = fstop
        c.dof.focus_distance = focus
    bpy.context.scene.camera = o
    return o


def page_light(theme):
    """Scene-linear light that the finished picture shows as exactly the page colour (the film look run backwards)."""
    want = np.array(PAGE[theme]) / 255
    x = np.array([0.007, 0.0087, 0.013])
    for _ in range(60):
        x = x * (want / np.maximum(film(x[None, None])[0, 0], 1e-3)) ** 0.6
    return tuple(x)


def air(theme, ambient=("#1A1009", "#0B1220"), power=0.05):
    """No set at all: the eye (also through glass) sees the plain page, everything else a soft sky (bottom, top)."""
    w = bpy.context.scene.world
    t = w.node_tree
    t.nodes.clear()
    out = t.nodes.new("ShaderNodeOutputWorld")

    def add(kind, inputs=None, **props):
        n = t.nodes.new("ShaderNode" + kind)
        for k, v in props.items():
            setattr(n, k, v)
        for k, v in (inputs or {}).items():
            t.links.new(v, n.inputs[k]) if hasattr(v, "is_output") else setattr(n.inputs[k], "default_value", v)
        return n

    p = add("LightPath")
    seen = add("Math", {0: p.outputs["Is Camera Ray"], 1: p.outputs["Is Transmission Ray"]}, operation="MAXIMUM")
    page = add("Background", {"Color": (*(page_light("dark") if theme == "dark" else (0.95,) * 3), 1)})
    up = add(
        "MapRange",
        {"Value": add("SeparateXYZ", {"Vector": add("TexCoord").outputs["Generated"]}).outputs["Z"], "From Min": -0.4, "From Max": 0.6},
    )
    r = add("ValToRGB", {0: up.outputs[0]})
    r.color_ramp.elements[0].color, r.color_ramp.elements[1].color = [(*lin(c), 1) for c in ambient]
    sky = add("Background", {"Color": r.outputs[0], "Strength": power})
    behind = page
    if theme == "light":  # clear glass on white needs something darker at its sides, or it has no edges
        y = add("SeparateXYZ", {"Vector": add("TexCoord").outputs["Generated"]}).outputs["Y"]
        q = add("ValToRGB", {0: y})
        e = q.color_ramp.elements
        e[0].position, e[0].color = 0.25, (0.10, 0.15, 0.26, 1)
        e[1].position, e[1].color = 0.93, (0.95, 0.95, 0.95, 1)
        e.new(0.62).color = (0.24, 0.33, 0.50, 1)
        e.new(0.80).color = (0.62, 0.72, 0.86, 1)
        behind = add(
            "MixShader", {0: p.outputs["Is Camera Ray"], 1: add("Background", {"Color": q.outputs[0]}).outputs[0], 2: page.outputs[0]}
        )
    t.links.new(add("MixShader", {0: seen.outputs[0], 1: sky.outputs[0], 2: behind.outputs[0]}).outputs[0], out.inputs["Surface"])


def over_white(rgb):
    """Display values with the plain white of `air` brought to the white of the page."""
    return np.clip(rgb / film(np.full((1, 1, 3), 0.95))[0, 0] * 1.004, 0, 1)


def night_set(glow=1.0, sun=(0.15, 0.55), haze=(0.95, 0.11), depth=5.0, gloss=0.13, bounce=0.035, height=0.0, shine=1.0):
    """Night side: a softly reflecting floor and, far behind it, a sunrise about to break over the horizon.
    Both are the colour of the page wherever no light falls. sun: middle and half width of the bright line."""
    page = (*page_light("dark"), 1)
    w = bpy.context.scene.world
    tree = w.node_tree
    bg = next(n for n in tree.nodes if n.type == "BACKGROUND")
    bg.inputs[0].default_value = page
    bg.inputs[1].default_value = 1
    m, t, out, add = nodes("night floor")
    times = lambda a, b: add("Math", {0: a, 1: b}, operation="MULTIPLY").outputs[0]
    base = add(
        "AddShader",
        {
            0: add("Emission", {"Color": page}).outputs[0],
            1: add("BsdfDiffuse", {"Color": (bounce, bounce * 1.02, bounce * 1.08, 1)}).outputs[0],
        },
    )
    f = times(add("Fresnel", {"IOR": 1.5}).outputs[0], shine)
    mix = add("MixShader", {0: f, 1: base.outputs[0], 2: add("BsdfAnisotropic", {"Color": (1, 1, 1, 1), "Roughness": gloss}).outputs[0]})
    t.links.new(mix.outputs[0], out.inputs["Surface"])
    mesh("floor", [(-9, -4, height), (9, -4, height), (9, depth, height), (-9, depth, height)], [(0, 1, 2, 3)], None, m)
    m, t, out, add = nodes("horizon")
    xyz = add("SeparateXYZ", {"Vector": add("NewGeometry").outputs["Position"]})

    def fall(socket, at, scale, power):
        k = add("Math", {0: socket, 1: at}, operation="SUBTRACT")
        k = add("Math", {0: k.outputs[0], 1: scale}, operation="DIVIDE")
        k = add("Math", {0: k.outputs[0]}, operation="ABSOLUTE")
        k = add("Math", {0: k.outputs[0], 1: power}, operation="POWER")
        return add("Math", {0: add("Math", {0: k.outputs[0], 1: -1}, operation="MULTIPLY").outputs[0]}, operation="EXPONENT").outputs[0]

    times = lambda a, b: add("Math", {0: a, 1: b}, operation="MULTIPLY").outputs[0]
    air = times(times(fall(xyz.outputs["Z"], height, haze[1], 0.8), fall(xyz.outputs["X"], sun[0], haze[0], 2)), 0.20 * glow)
    line = times(times(fall(xyz.outputs["Z"], height, 0.011, 1), fall(xyz.outputs["X"], sun[0], sun[1], 2)), 4.2 * glow)
    parts = [
        add("Emission", {"Color": page}),
        add("Emission", {"Color": (*lin("#FF8E2E"), 1), "Strength": air}),
        add("Emission", {"Color": (*lin("#FFC673"), 1), "Strength": line}),
    ]
    two = add("AddShader", {0: parts[0].outputs[0], 1: parts[1].outputs[0]})
    t.links.new(add("AddShader", {0: two.outputs[0], 1: parts[2].outputs[0]}).outputs[0], out.inputs["Surface"])
    mesh("horizon", [(-9, depth, height), (9, depth, height), (9, depth, 6), (-9, depth, 6)], [(0, 1, 2, 3)], None, m)


# Where a look bent by glass goes, and what it finds there: straight on, a little off, further off, far away
CARDS = (
    (0.990, (0.95, 0.95, 0.95, 1)),
    (0.950, (0.62, 0.69, 0.80, 1)),
    (0.800, (0.24, 0.31, 0.44, 1)),
    (0.400, (0.04, 0.06, 0.10, 1)),
)


def card_stops(ramp):
    stops = ramp.color_ramp.elements
    stops[0].position, stops[0].color = CARDS[-1]
    stops[1].position, stops[1].color = CARDS[0]
    for at, colour in CARDS[1:-1]:
        stops.new(at).color = colour


def day_set(
    key=(-1.7, -0.95, 2.0),
    watts=175,
    size=(0.7, 0.7),
    fill=0.34,
    gloss=0.16,
    height=0.0,
    cool=1.0,
    look=(0, 0, 0.06),
    sweep=(0.5, 3.0),
    mirrored=True,
    cards=False,
):
    """Bright side: an endless white sweep in soft morning light. Glass sees grey-blue at the sides, which draws its edges.
    cards: pale blue-grey all around, closer in, and also where a rim looks down onto the white floor. For firm edges."""
    w = bpy.context.scene.world
    t = w.node_tree
    t.nodes.clear()
    out = t.nodes.new("ShaderNodeOutputWorld")

    def add(kind, inputs=None, **props):
        n = t.nodes.new("ShaderNode" + kind)
        for k, v in props.items():
            setattr(n, k, v)
        for k, v in (inputs or {}).items():
            t.links.new(v, n.inputs[k]) if hasattr(v, "is_output") else setattr(n.inputs[k], "default_value", v)
        return n

    c = add("SeparateXYZ", {"Vector": add("TexCoord").outputs["Generated"]})
    path = add("LightPath")
    back = add("ValToRGB", {0: add("MapRange", {"Value": c.outputs["Y"], "From Min": -1, "From Max": 1}).outputs[0]})
    e = back.color_ramp.elements
    e[0].position, e[0].color = 0.0, (0.62, 0.68, 0.78, 1)
    e[1].position, e[1].color = 0.93, (0.95, 0.95, 0.95, 1)
    e.new(0.40).color = (0.02 * cool, 0.035 * cool, 0.07 * cool, 1)
    e.new(0.66).color = (0.07 * cool, 0.11 * cool, 0.20 * cool, 1)
    e.new(0.82).color = (0.42, 0.52, 0.70, 1)
    around = back.outputs[0]
    if cards:  # only for a look through glass, not for what gold mirrors
        ramp = add("ValToRGB", {0: back.inputs[0].links[0].from_socket})
        card_stops(ramp)
        through = add("Math", {0: 1.0, 1: path.outputs["Glossy Depth"]}, operation="SUBTRACT")
        through = add("Math", {0: through.outputs[0], 1: path.outputs["Is Transmission Ray"]}, operation="MULTIPLY", use_clamp=True)
        around = add("MixRGB", {0: through.outputs[0], 1: around, 2: ramp.outputs[0]}).outputs[0]
    glass = add(
        "MixShader",
        {
            0: path.outputs["Is Diffuse Ray"],
            1: add("Background", {"Color": around, "Strength": 1.0}).outputs[0],
            2: add("Background", {"Color": (0.93, 0.96, 1, 1), "Strength": fill}).outputs[0],
        },
    )
    eye = add(
        "MixShader",
        {
            0: path.outputs["Is Camera Ray"],
            1: glass.outputs[0],
            2: add("Background", {"Color": (0.95, 0.95, 0.95, 1), "Strength": 1}).outputs[0],
        },
    )
    t.links.new(eye.outputs[0], out.inputs["Surface"])
    m, t2, o2, add2 = nodes("day floor")
    b = add2("BsdfPrincipled", {"Base Color": (0.86, 0.86, 0.865, 1), "Roughness": gloss, "IOR": 1.4})
    y = add2("SeparateXYZ", {"Vector": add2("NewGeometry").outputs["Position"]}).outputs["Y"]
    far = add2("MapRange", {"Value": y, "From Min": sweep[0], "From Max": sweep[1]}, interpolation_type="SMOOTHERSTEP")
    mix = add2("MixShader", {0: far.outputs[0], 1: b.outputs[0], 2: add2("Emission", {"Color": (0.95, 0.95, 0.95, 1)}).outputs[0]})
    if cards:  # what a bent look finds instead of the floor
        away = add2("VectorMath", {0: add2("NewGeometry").outputs["Incoming"], 1: (0, -0.5, 0)}, operation="DOT_PRODUCT").outputs["Value"]
        turn = add2("Math", {0: away, 1: 0.5}, operation="ADD").outputs[0]
        ramp = add2("ValToRGB", {0: turn})
        card_stops(ramp)
        bent = add2("MapRange", {"Value": turn, "From Min": 0.996, "From Max": 0.985}, interpolation_type="SMOOTHSTEP").outputs[0]
        path2 = add2("LightPath").outputs
        first = add2("Math", {0: 1.0, 1: path2["Glossy Depth"]}, operation="SUBTRACT", use_clamp=True).outputs[0]
        first = add2("Math", {0: first, 1: path2["Is Transmission Ray"]}, operation="MULTIPLY").outputs[0]
        bent = add2("Math", {0: bent, 1: first}, operation="MULTIPLY")
        mix = add2("MixShader", {0: bent.outputs[0], 1: mix.outputs[0], 2: add2("Emission", {"Color": ramp.outputs[0]}).outputs[0]})
    t2.links.new(mix.outputs[0], o2.inputs["Surface"])  # no horizon
    mesh("floor", [(-14, -6, height), (14, -6, height), (14, 16, height), (-14, 16, height)], [(0, 1, 2, 3)], None, m)
    o = softbox("morning", key, look, size, watts, (1, 0.94, 0.86))
    o.visible_glossy = o.visible_transmission = mirrored
    return o


def tint(at, radius, color, amount=1.0, full=0.30, fringe=None):
    """A coloured glow on a white floor. More light can't show on white, so this pane takes away what the glow lacks.
    With a grey it is a soft contact shadow. full: part of the radius with the whole effect.
    fringe: the colour halfway out, so that orange fades through amber and not through pink."""
    m, t, out, add = nodes("tint")
    r = add("VectorMath", {0: add("TexCoord").outputs["Object"]}, operation="LENGTH").outputs["Value"]
    f = add("MapRange", {"Value": r, "From Min": 1.0, "From Max": full}, interpolation_type="SMOOTHERSTEP").outputs[0]
    f = add("Math", {0: add("Math", {0: f, 1: 1.4}, operation="POWER").outputs[0], 1: amount}, operation="MULTIPLY").outputs[0]
    c = add("ValToRGB", {0: f})
    e = c.color_ramp.elements
    e[0].color, e[1].color = (1, 1, 1, 1), (*lin(color), 1)
    if fringe:
        e.new(0.5).color = (*lin(fringe), 1)
    t.links.new(add("BsdfTransparent", {"Color": c.outputs[0]}).outputs[0], out.inputs["Surface"])
    a = np.linspace(0, 2 * np.pi, 128, endpoint=False)
    o = mesh("tint", np.c_[np.cos(a), np.sin(a), np.zeros(128)], [tuple(range(128))], None, m)
    o.location = at
    o.scale = [radius] * 3
    o.visible_shadow = False
    return o


def empty_set(path):
    """The bare set, small and quick. Dividing by it turns the sweep into the exact white of the page and leaves shadows."""
    s = bpy.context.scene
    r = s.render.resolution_percentage
    away = [o for o in s.objects if o.type in ("MESH", "CURVE", "FONT") and o.name not in ("floor", "horizon") and not o.hide_render]
    lamps = [o for o in s.objects if o.type == "LIGHT" and (o.parent or o.light_linking.receiver_collection) and not o.hide_render]
    for o in away + lamps:
        o.hide_render = True
    s.render.resolution_percentage = 50
    shoot(path, 96, 0.01)
    s.render.resolution_percentage = r
    for o in away + lamps:
        o.hide_render = False
    return path


def on_white(rgb, bare):
    """Display values over the bare set, also in display values, which is smoothed and scaled up first."""
    from PIL import Image

    h, w = rgb.shape[:2]
    bare = blur(bare, 3)
    big = np.stack([np.asarray(Image.fromarray(bare[..., c].astype(np.float32)).resize((w, h), Image.BICUBIC)) for c in range(3)], -1)
    return np.clip(rgb / np.maximum(big * 0.995, 0.05), 0, 1)


# ---------------------------------------------------------------- picture


def shoot(path, samples=64, noise_threshold=0.02, transparent=False):
    """Render the scene to a linear EXR."""
    s = bpy.context.scene
    c = s.cycles
    c.samples = samples
    c.use_adaptive_sampling = True
    c.adaptive_threshold = noise_threshold
    c.adaptive_min_samples = 16
    c.use_denoising = True
    c.denoiser = "OPENIMAGEDENOISE"
    c.denoising_use_gpu = True
    c.denoising_input_passes = "RGB_ALBEDO_NORMAL"
    c.denoising_prefilter = "ACCURATE"
    c.max_bounces, c.transmission_bounces, c.glossy_bounces, c.diffuse_bounces, c.transparent_max_bounces = 28, 24, 10, 4, 32
    c.caustics_reflective = c.caustics_refractive = True
    c.sample_clamp_indirect = 12
    c.blur_glossy = 0.1
    s.render.film_transparent = transparent
    s.render.use_persistent_data = False
    i = s.render.image_settings
    i.media_type = "IMAGE"
    i.file_format = "OPEN_EXR"
    i.color_depth = "32"
    i.color_mode = "RGBA"
    i.exr_codec = "ZIP"
    s.render.filepath = path
    bpy.ops.render.render(write_still=True)
    return path


def load(path):
    """An EXR as a float array, top row first."""
    import OpenImageIO as oiio

    return oiio.ImageBuf(path).get_pixels(oiio.FLOAT)


def film(rgb, look=None, hue=0.9, chroma=1.08, fire=0.75):
    """Scene-linear light through Blender's own AgX, as display values 0 to 1. AgX lets bright orange drift to salmon;
    `hue` leads it back to the colour it had in the scene (measured in Oklab), `chroma` makes up for what AgX washes out,
    and `fire` does so once more for strong colours only, so embers glow orange and dough stays dough."""
    import PyOpenColorIO as ocio

    for kind in ("LOCAL", "SYSTEM"):
        root = os.path.join(bpy.utils.resource_path(kind), "datafiles", "colormanagement", "config.ocio")
        if os.path.exists(root):
            break
    cfg = ocio.Config.CreateFromFile(root)
    pipe = ocio.LegacyViewingPipeline()
    pipe.setDisplayViewTransform(ocio.DisplayViewTransform(src="Linear Rec.709", display="sRGB", view="AgX"))
    if look:
        pipe.setLooksOverrideEnabled(True)
        pipe.setLooksOverride(look)
    cpu = pipe.getProcessor(cfg, cfg.getCurrentContext()).getDefaultCPUProcessor()
    a = np.ascontiguousarray(rgb, dtype=np.float32).copy()
    h, w, _ = a.shape
    cpu.apply(ocio.PackedImageDesc(a, w, h, 3))
    a = np.clip(a, 0, 1)
    if not hue and chroma == 1:
        return a
    A = np.array(
        [[0.4122214708, 0.5363325363, 0.0514459929], [0.2119034982, 0.6806995451, 0.1073969566], [0.0883024619, 0.2817188376, 0.6299787005]]
    )
    B = np.array(
        [
            [0.2104542553, 0.7936177850, -0.0040720468],
            [1.9779984951, -2.4285922050, 0.4505937099],
            [0.0259040371, 0.7827717662, -0.8086757660],
        ]
    )
    lab = lambda x: np.cbrt(np.maximum(x, 0) @ A.T) @ B.T
    rgb_of = lambda x: ((x @ np.linalg.inv(B).T) ** 3) @ np.linalg.inv(A).T
    shown = lab(np.where(a <= 0.04045, a / 12.92, ((a + 0.055) / 1.055) ** 2.4))
    scene = lab(np.maximum(rgb, 0).astype(np.float64))
    c = np.hypot(shown[..., 1], shown[..., 2])
    u = shown[..., 1:] / np.maximum(c, 1e-6)[..., None]
    cs = np.hypot(scene[..., 1], scene[..., 2])
    us = scene[..., 1:] / np.maximum(cs, 1e-6)[..., None]
    v = u + (us - u) * (hue * smooth(cs / np.maximum(scene[..., 0], 1e-6), 0.01, 0.06))[..., None]
    v /= np.maximum(np.linalg.norm(v, axis=-1), 1e-6)[..., None]
    lo, hi = np.zeros(c.shape), np.ones(c.shape)
    c = c * (chroma + fire * smooth(cs / np.maximum(scene[..., 0], 1e-6), 0.17, 0.27) * smooth(shown[..., 0], 0.45, 0.75))
    for _ in range(12):  # as much colour as the screen can show
        mid = (lo + hi) / 2
        t = rgb_of(np.dstack([shown[..., 0], v * (c * mid)[..., None]]))
        ok = (t.min(-1) >= -0.0005) & (t.max(-1) <= 1.0005)
        lo, hi = np.where(ok, mid, lo), np.where(ok, hi, mid)
    full = rgb_of(np.dstack([shown[..., 0], v * c[..., None]]))
    fits = (full.min(-1) >= -0.0005) & (full.max(-1) <= 1.0005)
    t = np.clip(np.where(fits[..., None], full, rgb_of(np.dstack([shown[..., 0], v * (c * lo)[..., None]]))), 0, 1)
    return np.where(t <= 0.0031308, t * 12.92, 1.055 * t ** (1 / 2.4) - 0.055)


def blur(a, sigma):
    """Gaussian blur through the FFT, for wide, clean glows."""
    pad = int(min(sigma * 3, 700))
    b = np.pad(a, ((pad, pad), (pad, pad), (0, 0)), mode="edge")
    h, w = b.shape[:2]
    fy, fx = np.fft.fftfreq(h)[:, None], np.fft.rfftfreq(w)[None]
    k = np.exp(-2 * (np.pi * sigma) ** 2 * (fx**2 + fy**2))
    out = np.stack([np.fft.irfft2(np.fft.rfft2(b[..., c]) * k, s=(h, w)) for c in range(b.shape[2])], -1)
    return out[pad : h - pad, pad : w - pad]


def bloom(rgb, threshold=1.0, amount=0.12, sizes=(6, 22, 70)):
    """Light spilling over in the lens: only what is brighter than white glows."""
    s = rgb.shape[1] / 2560
    hot = np.minimum(np.maximum(rgb - threshold, 0), 40)
    return rgb + sum(blur(hot, k * s) for k in sizes) * amount / len(sizes)


def smooth(x, a, b):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def edge_mask(w, h, left=0.09, right=0.09, top=0.12, bottom=0.12):
    """1 in the picture, 0 at its border, with a long soft slope."""
    x, y = (np.arange(w) + 0.5) / w, (np.arange(h) + 0.5) / h
    return (smooth(x, 0, left) * smooth(1 - x, 0, right))[None] * (smooth(y, 0, top) * smooth(1 - y, 0, bottom))[:, None]


def type_mask(w, h, lines, supersample=2):
    """Crisp type as a mask. `lines`: (text, x, baseline, size, weight, tracking, anchor) in pixels of the final picture."""
    from PIL import Image, ImageDraw, ImageFont

    k = supersample
    im = Image.new("L", (w * k, h * k), 0)
    d = ImageDraw.Draw(im)
    for text, x, y, size, weight, tracking, anchor in lines:
        f = ImageFont.truetype("/usr/share/fonts/Adwaita/AdwaitaSans-Regular.ttf", round(size * k))
        names = [a["name"] for a in f.get_variation_axes()]
        names = [n.decode() if isinstance(n, bytes) else n for n in names]
        f.set_variation_by_axes([weight if "eight" in n else 32 for n in names])
        at = [f.getlength(text[: i + 1]) - f.getlength(text[i]) + tracking * size * k * i for i in range(len(text))]
        total = at[-1] + f.getlength(text[-1])
        x0 = x * k - total * {"l": 0, "m": 0.5, "r": 1}[anchor]
        for ch, dx in zip(text, at):
            d.text((x0 + dx, y * k), ch, font=f, fill=255, anchor="ls")
    return np.asarray(im.resize((w, h), Image.LANCZOS), dtype=np.float64) / 255


def melt(rgb, theme, mask):
    """Blend into the page colour, exactly, where the mask is 0."""
    return np.array(PAGE[theme]) / 255 * (1 - mask[..., None]) + rgb * mask[..., None]


def write(rgb, mask, color, amount=1.0):
    return rgb + (np.array(color) / 255 - rgb) * (mask * amount)[..., None]


def save(path, rgb, quality=88):
    """Display values 0 to 1 (3 or 4 channels) to WebP or PNG."""
    from PIL import Image

    rng = np.random.default_rng(1)
    a = rgb * 255
    inner = (a[..., :3] > 0.5) & (a[..., :3] < 254.5)  # a trace of grain against banding, never on the page
    a[..., :3] += np.where(inner, rng.uniform(-0.5, 0.5, a.shape[:2])[..., None], 0) if a.shape[2] == 3 else 0
    im = Image.fromarray(np.clip(np.round(a), 0, 255).astype(np.uint8))
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    im.save(path, **({"quality": quality, "method": 6} if path.endswith("webp") else {}))
    return path


def options(width, height, samples):
    """Command line after `--`: [dark|light] [width] [samples] [folder]. Without any, both versions in full size."""
    a = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
    themes = [x for x in a if x in PAGE] or list(PAGE)
    numbers = [int(x) for x in a if x.isdigit()]
    folder = next((x for x in a if "/" in x), os.path.join(HERE, "..", "readme"))
    w = numbers[0] if numbers else width
    return themes, w, round(height * w / width), numbers[1] if len(numbers) > 1 else samples, folder
