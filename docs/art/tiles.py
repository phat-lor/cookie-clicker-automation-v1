"""Four scenes without words for the feature tiles; type goes into their calm upper left.
blender -b --factory-startup -P docs/art/tiles.py [-- speed|golden|background|garden dark 1600 256 some/folder/]"""

import math
import os
import sys
import tempfile
import time

import bpy
import numpy as np
from mathutils import Matrix, Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import kit
from props import (
    HERE,
    air,
    bloom,
    camera,
    cast_gold,
    clear_glass,
    film,
    fresh,
    frosted,
    hide,
    lathe,
    lin,
    link,
    load,
    melt,
    mesh,
    monolith,
    nodes,
    options,
    over_white,
    save,
    shoot,
    smooth,
    softbox,
    sprout,
    thread,
    twin,
)

SIZE = (1600, 1200)
BY_THEME = True
PARTS = ("speed", "golden", "background", "garden")
GROUND = [
    (-0.42, -0.12, 0.105),
    (0.08, 0.02, 0.085),
    (0.47, -0.10, 0.095),
    (-0.15, 0.36, 0.075),
    (0.40, 0.30, 0.08),
    (-0.56, 0.3, 0.08),
    (0.66, 0.32, 0.07),
    (0.05, 0.70, 0.06),
    (-0.32, 0.65, 0.06),
    (-0.7, 0, 0.07),
    (0.77, 0.06, 0.06),
    (-0.13, -0.21, 0.05),
    (0.27, 0.16, 0.036),
    (0.55, 0.62, 0.05),
]


def ground(seed=3, detail=2000):
    """The crust as a landscape."""
    return kit.cookie(seed, 0.045, chips=GROUND, size=1.5, detail=detail)


def height(o, x, y):
    """Where the crust is above a point, and its normal (averaged a little)."""
    hits = [o.ray_cast(Vector((x + dx, y + dy, 0.05)), Vector((0, 0, -1))) for dx in (-0.0008, 0, 0.0008) for dy in (-0.0008, 0, 0.0008)]
    n = sum((h[2] for h in hits if h[0]), Vector()).normalized()
    return hits[4][1], n


def dawn(at, size, strength, flat=0.55):
    """The glow of the sun just under the horizon: a soft round light far behind the crust, seen by the eye only."""
    m, t, out, add = nodes("dawn")
    g = add("TexCoord").outputs["Object"]
    r = add("VectorMath", {0: g}, operation="LENGTH").outputs["Value"]
    fall = add("Math", {0: add("Math", {0: r, 1: -3.4}, operation="MULTIPLY").outputs[0]}, operation="EXPONENT").outputs[0]
    edge = add("MapRange", {"Value": r, "From Min": 1.0, "From Max": 0.45}, interpolation_type="SMOOTHERSTEP").outputs[0]
    k = add("Math", {0: add("Math", {0: fall, 1: edge}, operation="MULTIPLY").outputs[0], 1: strength}, operation="MULTIPLY").outputs[0]
    c = add("ValToRGB", {0: fall})
    e = c.color_ramp.elements
    e[0].color = (*lin("#E0761E"), 1)
    e[1].color = (*lin("#FFE0A6"), 1)
    e.new(0.4).color = (*lin("#FFAE4A"), 1)
    em = add("Emission", {"Color": c.outputs[0], "Strength": k})
    t.links.new(add("AddShader", {0: em.outputs[0], 1: add("BsdfTransparent").outputs[0]}).outputs[0], out.inputs["Surface"])
    a = np.linspace(0, 2 * np.pi, 96, endpoint=False)
    o = mesh("dawn", np.c_[np.cos(a), np.zeros(96), np.sin(a)], [tuple(range(96))], None, m)
    o.location = at
    o.scale = (size, 1, size * flat)
    o.visible_diffuse = o.visible_shadow = o.visible_glossy = False
    return o


# ---------------------------------------------------------------- a seedling breaks through the crust


def garden(theme):
    crust = ground()
    at, _ = height(crust, 0.006, 0.018)
    root = link(bpy.data.objects.new("plant", None))
    root.location = at - Vector((0, 0, 0.0006))
    root.rotation_euler = (math.radians(17), math.radians(5), math.radians(16))
    sprout(0.0215, 3, root, detail=130)
    rng = np.random.default_rng(8)
    for k in range(9):  # the crust it pushed up
        a = k / 9 * 6.28 + rng.uniform(-0.25, 0.25)
        r = rng.uniform(0.0021, 0.0034)
        c = kit.crumb(k + 1, rng.uniform(0.0010, 0.0019), detail=90)
        p, _ = height(crust, at.x + math.cos(a) * r, at.y + math.sin(a) * r)
        c.location = p + Vector((0, 0, 0.0005))
        c.rotation_euler = (rng.uniform(-0.7, 0.7), rng.uniform(-0.7, 0.7), rng.uniform(0, 6))
    bpy.context.view_layer.update()
    water = clear_glass("dew", density=0, ior=1.36)
    leaves = [o for o in root.children_recursive if o.name.startswith("leaf")][:2]
    for k, (which, along, side, size) in enumerate(
        (
            (0, 0.60, -0.34, 0.00125),
            (0, 0.36, -0.50, 0.0007),
            (1, 0.56, 0.30, 0.0011),
            (1, 0.34, 0.55, 0.0006),
            (0, 0.80, -0.20, 0.0005),
            (1, 0.78, 0.34, 0.00055),
            (0, 0.70, 0.30, 0.0006),
        )
    ):
        o = leaves[which]
        m = 131
        i = int(along * 129)
        j = int((side + 1) / 2 * (m - 1))
        v = o.data.vertices[min(i * m + j, len(o.data.vertices) - 1)]
        nrm = (o.matrix_world.to_3x3() @ v.normal).normalized()
        nrm = nrm if nrm.z > 0 else -nrm
        bpy.ops.mesh.primitive_uv_sphere_add(segments=64, ring_count=32, radius=size)
        d = bpy.context.object
        d.data.shade_smooth()
        d.data.materials.append(water)
        d.matrix_world = (
            Matrix.Translation(o.matrix_world @ v.co + nrm * size * 0.45)
            @ nrm.to_track_quat("Z", "Y").to_matrix().to_4x4()
            @ Matrix.Diagonal((1, 1, 0.72, 1))
        )


def garden_light(theme):
    if theme == "dark":
        air(theme, power=0.03)
        softbox("sunrise", (0.050, 0.120, 0.020), (0.006, 0.018, 0.012), (0.030, 0.014), 0.16, lin("#FFC070"))
        softbox("sun kiss", (0.045, 0.070, 0.052), (0.006, 0.018, 0.020), (0.02, 0.02), 0.035, lin("#FFD9A0"))
        softbox("sky", (-0.08, -0.05, 0.10), (0, 0.015, 0.01), (0.07, 0.07), 0.022, (0.80, 0.90, 1))
        softbox("front", (0.05, -0.10, 0.035), (0.006, 0.018, 0.014), (0.05, 0.05), 0.012, (1, 0.90, 0.78))
        dawn((0.044, 0.30, -0.017), 0.088, 1.5, 0.62)
    else:
        air(theme, ("#FFF7EC", "#EAF2FF"), 0.30)
        softbox("sun", (-0.06, 0.09, 0.12), (0.006, 0.018, 0.01), (0.05, 0.05), 0.46, (1, 0.94, 0.84))
        softbox("sky", (-0.08, -0.12, 0.10), (0, 0.015, 0.01), (0.12, 0.12), 0.07, (0.92, 0.96, 1))


def garden_view(theme):
    camera((-0.012, -0.140, 0.0315), (-0.0035, 0.018, 0.0240), lens=100, fstop=11, focus=0.1590)


# ---------------------------------------------------------------- the pointer meets the crust: crumbs lift, one ripple of glass runs out


def speed(theme):
    crust = ground()
    dark = theme == "dark"
    hit, n = height(crust, 0.010, 0.022)
    up = Matrix.Translation(hit) @ n.to_track_quat("Z", "Y").to_matrix().to_4x4()
    water = clear_glass("ripple", density=0, shade=1, grazing=1)
    for ring, tall, wide in ((0.0088, 0.00105, 0.00092), (0.0126, 0.00042, 0.00055)):  # a crest running out, and a faint one ahead of it
        a = np.linspace(-1, 1, 70)
        top = np.c_[ring + a * wide * 1.9, tall * np.cos(a * np.pi / 2) ** 2 + 0.00025]
        under = np.c_[top[::-1, 0], np.full(70, -0.0006)]
        lathe("ripple", np.concatenate([top, under, top[:1]]), water).matrix_world = up
    arrow = kit.pointer(0.030, depth=0.0072, material=clear_glass("pointer glass", density=4, line=None if dark else "#6F8BBC"))
    thread(arrow, 1.2 if dark else 0.9)
    arrow["at"] = list(hit)
    arrow.name = "pointer"
    rng = np.random.default_rng(21)
    shapes = [kit.crumb(k + 1, 0.001, detail=70) for k in range(5)]
    for o in shapes:
        hide(o)
    for k in range(64):  # thrown up and out, the smaller the higher
        a = rng.uniform(0, 6.28)
        size = 0.24 + 1.0 * rng.random() ** 3.2
        r = rng.uniform(0.0035, 0.0150)
        z = rng.random() ** 1.3 * 0.0135 / (0.6 + size * 0.7) + 0.0006
        c = twin(shapes[k % 5])
        c.location = up @ Vector((math.cos(a) * r, math.sin(a) * r, z))
        c.scale = [size] * 3
        c.rotation_euler = rng.uniform(0, 6, 3)


def speed_light(theme):
    if theme == "dark":
        air(theme, power=0.02)
        softbox("sunrise", (0.050, 0.110, 0.024), (0.010, 0.022, 0.008), (0.040, 0.014), 0.20, lin("#FFC070"))
        softbox("sky", (-0.10, -0.02, 0.10), (0.01, 0.02, 0.008), (0.08, 0.08), 0.035, (0.80, 0.90, 1))
        softbox("front", (0.07, -0.10, 0.05), (0.01, 0.022, 0.008), (0.05, 0.05), 0.016, (1, 0.90, 0.78))
        softbox("edge", (0.09, 0.03, 0.09), (0.02, 0.02, 0.018), (0.012, 0.10), 0.030, (0.90, 0.95, 1))
        softbox("face", (-0.06, -0.16, 0.15), (0.018, 0.022, 0.018), (0.10, 0.06), 0.06, (0.86, 0.93, 1)).visible_diffuse = False
        dawn((0.040, 0.30, -0.080), 0.085, 2.0, 0.50)
    else:
        air(theme, ("#FFF7EC", "#DDE8FA"), 0.30)
        softbox("sun", (-0.07, 0.08, 0.13), (0.01, 0.022, 0.008), (0.05, 0.05), 0.52, (1, 0.94, 0.84))
        softbox("sky", (0.10, -0.10, 0.10), (0.01, 0.02, 0.008), (0.12, 0.12), 0.05, (0.92, 0.96, 1))


def speed_view(theme):
    o = bpy.data.objects["pointer"]
    hit = Vector(o["at"])
    el = math.radians(19)
    d = 0.200
    way = Vector((0.10, math.cos(el), -math.sin(el))).normalized()
    c = camera(hit - way * d, hit, lens=100, fstop=11, focus=d - 0.001)
    c.data.shift_x, c.data.shift_y = -0.165, 0.272  # the contact point: right of the middle, low
    bpy.context.view_layer.update()
    turn = (
        c.matrix_world.to_3x3()
        @ Matrix.Rotation(math.radians(121), 3, "Z")
        @ Matrix.Rotation(math.radians(-24), 3, "X")
        @ Matrix.Rotation(math.radians(-16), 3, "Y")
    )
    o.matrix_world = Matrix.Translation(hit + Vector((0, 0, 0.0004))) @ turn.to_4x4()


# ---------------------------------------------------------------- three golden cookies, one of them sharp


def golden(theme):
    for k, (seed, x, y, z, tilt, lean, spin) in enumerate(
        ((4, 0.0255, 0, -0.0165, 70, 14, 0.3), (5, -0.0400, -0.105, -0.040, 60, -24, 2.1), (6, 0.066, 0.19, 0.036, 80, 24, 4.0))
    ):
        hub = link(bpy.data.objects.new("golden", None))
        hub.location = (x, y, z)
        o = cast_gold(seed, 0.021, hub, 1000 if k == 0 else 420, 12 if k == 0 else 5)
        o.location.z = -0.0032
        hub.rotation_euler = (
            Matrix.Rotation(math.radians(tilt), 3, "X") @ Matrix.Rotation(math.radians(lean), 3, "Y") @ Matrix.Rotation(spin, 3, "Z")
        ).to_euler()


def golden_light(theme):
    """Metal is what it mirrors: one large warm card in front, a dark room, the sunrise along the rim."""
    if theme == "dark":
        air(theme, ("#5A2C0A", "#4A2A10"), 0.22)
        softbox("card", (0.030, -0.215, 0.150), (0.025, 0, -0.016), (0.34, 0.22), 3.4, (1, 0.87, 0.64))
        softbox("sunrise", (0.20, 0.12, 0.02), (0.02, 0, -0.015), (0.05, 0.24), 0.85, lin("#FFB45A"))
        softbox("low sun", (0.05, 0.05, -0.16), (0.02, 0, -0.015), (0.20, 0.05), 0.20, lin("#FF9A40"))
        softbox("cool", (-0.24, 0.12, 0.04), (0.02, 0, -0.015), (0.03, 0.30), 0.16, (0.75, 0.87, 1))
    else:
        air(theme, ("#7A4A16", "#F2DDB4"), 0.55)
        softbox("card", (0.005, -0.215, 0.150), (0.025, 0, -0.016), (0.24, 0.16), 1.5, (1, 0.92, 0.76))
        softbox("low", (0.16, 0.10, -0.06), (0.02, 0, -0.015), (0.10, 0.10), 0.4, lin("#FFB860"))


def golden_view(theme):
    camera((0, -0.345, 0), lens=100, fstop=8, focus=0.3425)


# ---------------------------------------------------------------- it goes on behind the window: the cookie glows through frosted glass


def background(theme):
    dark = theme == "dark"
    hub = link(bpy.data.objects.new("hub", None))
    hub.location = (0.0360, 0.004, -0.0200)
    hub.rotation_euler = (math.radians(82), 0, math.radians(0))
    c = kit.cookie(1, 0.043, detail=1200)
    c.parent = hub
    c.location.z = -0.0065
    pane = monolith((0.36, 0.30, 0.0075), 0.021, 0.0034, frosted(rough=0.27, line=None if dark else "#8AA2CC"), lit=0.9 if dark else 0.8)
    pane.location = (0.0600 - 0.18, -0.030, 0.0128 - 0.15)


def background_light(theme):
    if theme == "dark":
        air(theme, power=0.05)
        dawn((0.040, 0.050, -0.018), 0.084, 4.2, 1.0)
        for name, at, size, watts, tone in (
            ("halo left", (-0.03, 0.070, 0.035), (0.06, 0.06), 0.32, "#FFB65C"),
            ("halo right", (0.14, 0.050, 0.03), (0.05, 0.09), 0.34, "#FFC070"),
            ("face", (0.10, -0.16, 0.12), (0.08, 0.08), 0.42, "#FFF1DC"),
            ("inner glow", (-0.10, -0.17, 0.05), (0.10, 0.10), 0.85, "#FFD39A"),
        ):
            o = softbox(name, at, (0.036, 0.004, -0.02), size, watts, lin(tone))
            o.visible_transmission = o.visible_glossy = False
        softbox("pane sheen", (-0.20, -0.22, 0.20), (0, -0.03, 0), (0.10, 0.10), 0.05, (0.80, 0.90, 1))
    else:
        air(theme, ("#FFF7EC", "#EAF2FF"), 0.55)
        softbox("sun", (0.12, -0.16, 0.19), (0.036, 0, -0.02), (0.07, 0.07), 1.9, (1, 0.95, 0.87))


def background_view(theme):
    camera((0, -0.42, 0), lens=85, fstop=16, focus=0.415)


# ----------------------------------------------------------------


def contents(part, theme, w, h):
    fresh(w, h)
    globals()[part](theme)


def light(part, theme):
    globals()[part + "_light"](theme)


def view(part, theme):
    globals()[part + "_view"](theme)


def develop(part, exr, theme):
    a = load(exr)[..., :3]
    h, w = a.shape[:2]
    rgb = film(bloom(a, amount=0.12)) if theme == "dark" else over_white(film(a))
    x, y = np.meshgrid((np.arange(w) + 0.5) / w, (np.arange(h) + 0.5) / h)
    calm = smooth(x * 0.55 + y, 0.30, 0.62)  # plain page towards the upper left
    return melt(rgb, theme, calm)


if __name__ == "__main__":
    themes, w, h, samples, folder = options(1600, 1200, 384)
    if folder.endswith("readme"):
        folder = os.path.join(HERE, "scenes")
    for part in [p for p in PARTS if p in sys.argv] or PARTS:
        for theme in themes:
            t0 = time.time()
            contents(part, theme, w, h)
            light(part, theme)
            view(part, theme)
            exr = shoot(os.path.join(tempfile.gettempdir(), f"tile-{part}-{theme}.exr"), samples)
            save(os.path.join(folder, f"tile-{part}-{theme}.webp"), develop(part, exr, theme))
            print("done", part, theme, round(time.time() - t0, 1), "s")
